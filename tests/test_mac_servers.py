from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.korean_tutor_assistant.config import LLM_MAIN_HOST, LLM_NODE_HOST
from src.korean_tutor_assistant.inference import lifecycle
from src.korean_tutor_assistant.workspace import PipelineSettings

SESSION = "This Mac is in a Neural Desk session. Release it in the Neural Desk admin panel first.\n"


class MacServerTests(unittest.TestCase):
    def _answer(self, stdout: str, stderr: str = ""):
        self.enterContext(patch("pathlib.Path.is_file", return_value=True))
        return self.enterContext(patch("subprocess.run", return_value=SimpleNamespace(
            returncode=0, stdout=stdout, stderr=stderr)))

    def test_only_servers_needed_by_the_roles_are_started(self) -> None:
        settings = PipelineSettings()
        self.assertEqual(lifecycle.required_services(settings),
                         {LLM_NODE_HOST: ["ollama", "api"], LLM_MAIN_HOST: ["judge"]})
        settings.judge_enabled = False
        settings.stt.url = f"http://{LLM_NODE_HOST}:8765"
        self.assertEqual(lifecycle.required_services(settings), {LLM_NODE_HOST: ["ollama", "api"]})
        settings.llm.url = settings.stt.url = "http://127.0.0.1:8765"
        self.assertEqual(lifecycle.required_services(settings), {})

    def test_one_mac_failure_does_not_hide_the_other(self) -> None:
        def start(host: str, services: list[str]) -> dict:
            if host == LLM_MAIN_HOST:
                raise RuntimeError("LLM-Main: 연결 실패")
            return {"ok": True}

        with patch.object(lifecycle, "start_host", side_effect=start) as started:
            self.assertEqual(lifecycle.start_servers(PipelineSettings()), {LLM_MAIN_HOST: "LLM-Main: 연결 실패"})
        self.assertEqual(started.call_count, 2)

    def test_neural_desk_session_blocks_start_but_not_exit(self) -> None:
        self._answer(SESSION)
        with self.assertRaisesRegex(lifecycle.MacInSession, "Neural Desk 세션이 사용 중"):
            lifecycle.start_host(LLM_MAIN_HOST, ["judge"])
        self.assertTrue(lifecycle.shutdown_host(LLM_MAIN_HOST)["session"])

    def test_start_failures_name_the_server_and_reason(self) -> None:
        run = self._answer(json.dumps({"ok": False, "started": ["judge"], "failed": {"judge": "Kev is not installed"}}))
        with self.assertRaisesRegex(RuntimeError, r"LLM-Main: .*판단 서버\(Kev is not installed\)"):
            lifecycle.start_host(LLM_MAIN_HOST, ["judge"])
        self.assertIn("StrictHostKeyChecking=yes", run.call_args.args[0])
        run.return_value.stdout = json.dumps({"ok": False, "started": [], "failed": {"source": "missing"}})
        with self.assertRaisesRegex(RuntimeError, "공유 폴더"):
            lifecycle.start_host(LLM_MAIN_HOST, ["judge"])
        with self.assertRaises(ValueError):
            lifecycle.start_host("192.168.0.42", ["api"])


@unittest.skipIf(os.name == "nt", "needs POSIX process tools")
class RemoteProgramTests(unittest.TestCase):
    """SSH로 보내는 프로그램을 가짜 Mac 홈에서 같은 방식(python -)으로 실행한다."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.runtime = self.home / "Library/Application Support/korean-tutor-assistant"
        (self.runtime / "ollama").mkdir(parents=True)
        self.project = self.home / "project"
        (self.project / "src/korean_tutor_assistant").mkdir(parents=True)
        (self.project / "src/korean_tutor_assistant/__init__.py").touch()
        (self.project / "scripts").mkdir()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        # 실제 서버처럼 보이는 이름의 셸이 포트를 여는 자식을 띄운다. python.org판 macOS Python은
        # 시작하면서 자기 프로세스 이름을 바꾸므로 Python에 직접 이름을 붙이지 않는다.
        (self.home / "serve.py").write_text(
            "import socket, sys, time\ns = socket.socket()\n"
            "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
            f"s.bind(('127.0.0.1', {self.port}))\ns.listen()\ntime.sleep(60)\n")
        (self.home / "serve.sh").write_text(f'"{sys.executable}" serve.py &\nwait\n')
        self._launcher(f'cd "$HOME"\nexec -a "$HOME/Library/Application Support/korean-tutor-assistant'
                       '/venv/bin/python" /bin/sh serve.sh -m korean_tutor_assistant.inference.server --port 1')
        self.addCleanup(self._run, lifecycle.REMOTE_PROGRAM)

    def _launcher(self, body: str) -> None:
        (self.project / "scripts/run_mac.sh").write_text("#!/bin/bash\n" + body + "\n")

    def _run(self, program: str) -> dict:
        ports = program.replace("18765", "1").replace("11434", "2").replace("8765", str(self.port))
        result = subprocess.run([sys.executable, "-"], input=ports, capture_output=True, text=True, timeout=40,
                                cwd=self.home, env={**os.environ, "HOME": str(self.home),
                                                    "PYTHONPATH": str(self.project / "src")})
        self.assertTrue(result.stdout, result.stderr)
        return json.loads(result.stdout)

    def _start(self, wait: int = 10) -> dict:
        return self._run(lifecycle.START_TOOLS + f'\nprint(json.dumps(start(["api"], "model", {wait})))\n')

    def test_start_is_repeatable_and_stop_ends_it(self) -> None:
        # 출력이 닫혀야 _run이 돌아온다. SSH 접속도 같은 조건에서 끝나므로 서버가 접속을 붙들지 않는다.
        self.assertEqual(self._start(), {"ok": True, "failed": {}, "started": ["api"]})
        with socket.create_connection(("127.0.0.1", self.port), timeout=2):
            pass
        self.assertEqual(self._start(), {"ok": True, "failed": {}, "started": []})
        stopped = self._run(lifecycle.REMOTE_PROGRAM)
        self.assertEqual((stopped["ok"], stopped["stopped"]), (True, 2))

    def test_early_exit_reports_the_last_log_line(self) -> None:
        self._launcher("echo first >&2\necho 'api-token: No such file' >&2\nexit 1")
        self.assertEqual(self._start()["failed"], {"api": "api-token: No such file"})

    def test_another_program_on_the_port_is_left_alone(self) -> None:
        with socket.socket() as other:
            other.bind(("127.0.0.1", self.port))
            other.listen()
            report = self._start()
        self.assertFalse(report["ok"])
        self.assertEqual(report["started"], [])
        self.assertIn("used by another program", report["failed"]["api"])

    def test_missing_shared_source_is_reported(self) -> None:
        (self.project / "scripts/run_mac.sh").unlink()
        self.assertEqual(self._start()["failed"], {"source": "missing"})


if __name__ == "__main__":
    unittest.main()
