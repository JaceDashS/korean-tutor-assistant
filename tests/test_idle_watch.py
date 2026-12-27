from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src.korean_tutor_assistant.inference import idle_watch
from src.korean_tutor_assistant.inference.client import InferenceClient, InferenceError
from src.korean_tutor_assistant.inference.idle_watch import IdleWatch, log_paths, run
from src.korean_tutor_assistant.inference.lifecycle import PROCESS_TOOLS
from src.korean_tutor_assistant.inference.server import create_server

MINUTE = 60.0


class IdleWatchTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.runtime = Path(folder.name)
        self.tools: dict = {}
        exec(PROCESS_TOOLS, self.tools)
        self.processes: dict[int, tuple[int, str]] = {}
        self.stops: list[bool] = []
        self.tools["processes"] = lambda: dict(self.processes)
        self.tools["stop"] = self._stop
        self.judge_used: float | None = None
        self.watch = IdleWatch(self.runtime, 60 * MINUTE, tools=self.tools,
                               judge_time=lambda _pid: self.judge_used)
        self.start = time.time()

    def _stop(self) -> dict:
        self.stops.append(True)
        self.processes.clear()
        return {"ok": True, "remaining": [], "listening": []}

    def _api(self, pid: int = 10) -> None:
        self.processes[pid] = (1, self.tools["runtime"]
                               + "/venv/bin/python -m korean_tutor_assistant.inference.server --port 8765")

    def _judge(self, pid: int = 20) -> None:
        self.processes[pid] = (1, self.tools["judge"]
                               + "/kev-src-abc/.venv/bin/python -u -m kev.serve --port 18765")

    def _used_at(self, moment: float) -> None:
        path = self.runtime / idle_watch.USE_FILE
        path.touch()
        os.utime(path, (moment, moment))

    def test_stops_only_after_the_full_idle_period(self) -> None:
        self._api()
        self.assertEqual(self.watch.check(self.start), "busy")
        self._used_at(self.start + 10 * MINUTE)
        self.assertEqual(self.watch.check(self.start + 69 * MINUTE), "busy")
        self.assertEqual(self.stops, [])
        self.assertEqual(self.watch.check(self.start + 70 * MINUTE), "stopped")
        self.assertEqual(self.stops, [True])

    def test_old_use_record_does_not_stop_a_new_server(self) -> None:
        self._used_at(self.start - 600 * MINUTE)
        self._api()
        self.assertEqual(self.watch.check(self.start), "busy")
        self.assertEqual(self.watch.check(self.start + 61 * MINUTE), "stopped")

    def test_judge_use_keeps_every_server_on_the_mac(self) -> None:
        self._api()
        self._judge()
        self.judge_used = self.start
        self.watch.check(self.start)
        self.judge_used = self.start + 25 * MINUTE
        self.assertEqual(self.watch.check(self.start + 75 * MINUTE), "busy")
        self.assertEqual(self.watch.check(self.start + 85 * MINUTE), "stopped")

    def test_judge_without_a_log_is_never_stopped(self) -> None:
        self._judge()
        self.watch.check(self.start)
        with self.assertLogs(idle_watch.logger, "WARNING") as logs:
            self.watch.warned.clear()
            self.assertEqual(self.watch.check(self.start + 300 * MINUTE), "busy")
            self.assertEqual(self.watch.check(self.start + 301 * MINUTE), "busy")
        self.assertEqual(len(logs.output), 1)

    def test_model_load_and_download_count_as_use(self) -> None:
        self._api()
        self.watch.check(self.start)
        self.processes[30] = (11, self.tools["runtime"] + "/ollama/ollama runner --model x")
        self.assertEqual(self.watch.check(self.start + 59 * MINUTE), "busy")
        self.assertEqual(self.watch.check(self.start + 118 * MINUTE), "busy")
        self.processes[40] = (1, self.tools["runtime"] + "/ollama/ollama pull qwen3.5:9b")
        self.assertEqual(self.watch.check(self.start + 180 * MINUTE), "busy")

    def test_unrelated_processes_are_not_watched(self) -> None:
        self.processes[50] = (1, "/Users/remote/venv/bin/python -m mlx_lm.server --port 8889")
        self.assertEqual(self.watch.check(self.start + 600 * MINUTE), "empty")
        self.assertEqual(self.stops, [])

    def test_run_ends_only_after_servers_stay_away(self) -> None:
        states = iter(["empty", "empty", "busy", "stopped", "empty", "empty", "empty"])
        self.watch.check = lambda _now: next(states)
        run(self.watch, 0, sleep=lambda _seconds: None)
        self.assertEqual(list(states), [])

    def test_run_survives_a_failed_check(self) -> None:
        results = iter([OSError("ps"), "empty", "empty", "empty"])

        def check(_now: float) -> str:
            value = next(results)
            if isinstance(value, Exception):
                raise value
            return value

        self.watch.check = check
        with self.assertLogs(idle_watch.logger, "WARNING"):
            run(self.watch, 0, sleep=lambda _seconds: None)
        self.assertEqual(list(results), [])

    def test_only_regular_files_are_request_logs(self) -> None:
        output = "p20\nf1\ntREG\nn/Users/llm/logs/judge.log\nf2\ntCHR\nn/dev/null\np21\nf1\ntPIPE\nn\n"
        self.assertEqual(log_paths(output), {20: {"/Users/llm/logs/judge.log"}, 21: set()})

    def test_idle_limit_is_validated(self) -> None:
        with patch.dict(os.environ):
            os.environ.pop("KTA_IDLE_MINUTES", None)
            self.assertEqual(idle_watch.idle_minutes(), 60.0)
        for value, expected in (("0", 0.0), ("45", 45.0)):
            with patch.dict(os.environ, {"KTA_IDLE_MINUTES": value}):
                self.assertEqual(idle_watch.idle_minutes(), expected)
        for value in ("-1", "nan", "soon"):
            with patch.dict(os.environ, {"KTA_IDLE_MINUTES": value}), self.assertRaises(ValueError):
                idle_watch.idle_minutes()

    @unittest.skipIf(os.name == "nt", "needs POSIX process tools")
    def test_real_server_process_is_stopped_when_idle(self) -> None:
        with patch.dict(os.environ, {"HOME": str(self.runtime)}):
            watch = IdleWatch(self.runtime, 60 * MINUTE)
            (self.runtime / "serve").write_text("while :; do sleep 1; done\n")
            server = subprocess.Popen([watch.tools["runtime"] + "/ollama/ollama", "serve"],
                                      executable="/bin/sh", cwd=self.runtime)
            self.addCleanup(lambda: server.poll() is None and server.kill())
            time.sleep(0.5)
            self.assertEqual(watch.check(self.start), "busy")
            self.assertIsNone(server.poll())
            self.assertEqual(watch.check(self.start + 61 * MINUTE), "stopped")
            self.assertIsNotNone(server.wait(5))

    @unittest.skipUnless(Path("/usr/sbin/lsof").exists(), "needs macOS lsof")
    def test_real_request_log_time(self) -> None:
        log = self.runtime / "judge.log"
        with log.open("w") as output:
            process = subprocess.Popen(["/bin/sleep", "20"], stdout=output, stderr=output)
        self.addCleanup(process.kill)
        os.utime(log, (1_000, 1_000))
        self.assertEqual(idle_watch.request_log_time(process.pid), 1_000)


class UseRecordTests(unittest.TestCase):
    def test_only_authorized_work_counts_as_use(self) -> None:
        class Service:
            ready: dict = {}

            def public_settings(self) -> dict:
                return {}

            def catalog(self) -> dict:
                return {}

            def generate(self, _data: dict) -> dict:
                return {"result": "답변"}

        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"KTA_RUNTIME": folder}):
            record = Path(folder) / idle_watch.USE_FILE
            server = create_server(port=0, token="t" * 16, service=Service())
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            url = f"http://127.0.0.1:{server.server_port}"
            client = InferenceClient(url, "t" * 16)
            client.health()
            client.models()
            with self.assertRaises(InferenceError):
                InferenceClient(url, "x" * 16).report_use()
            self.assertFalse(record.exists())
            client.report_use()
            self.assertTrue(record.exists())
            record.unlink()
            client.request("/v1/llm", {"operation": "answer"})
            self.assertTrue(record.exists())


if __name__ == "__main__":
    unittest.main()
