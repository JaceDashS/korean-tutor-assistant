from __future__ import annotations

import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from src.korean_tutor_assistant.inference.client import InferenceClient, load_server_profiles
from src.korean_tutor_assistant.inference.client import InferenceError
from src.korean_tutor_assistant.inference.judge import JudgeClient


class ServerProfileTests(unittest.TestCase):
    def test_shutdown_uses_verified_ssh_and_rejects_incomplete_stop(self):
        from src.korean_tutor_assistant.inference.lifecycle import shutdown_host
        from types import SimpleNamespace
        completed = SimpleNamespace(returncode=0, stdout='{"ok":true,"remaining":[],"listening":[]}', stderr='')
        with patch('pathlib.Path.is_file', return_value=True), patch('subprocess.run', return_value=completed) as run:
            self.assertTrue(shutdown_host('192.168.0.217')['ok'])
            command = run.call_args.args[0]
            self.assertIn('StrictHostKeyChecking=yes', command)
            self.assertIn('BatchMode=yes', command)
            self.assertIn('llm@192.168.0.217', command)
            # 새 주소도 처음 검증한 호스트 키로 대조한다.
            self.assertIn('HostKeyAlias=192.168.0.221', command)
            completed.stdout = '{"ok":false,"remaining":[123],"listening":[8765]}'
            completed.returncode = 1
            with self.assertRaises(RuntimeError):
                shutdown_host('192.168.0.217')
        with self.assertRaises(ValueError):
            shutdown_host('192.168.0.42')
        # 예전 Mac 주소는 이제 다른 컴퓨터이므로 접속하지 않는다.
        with self.assertRaises(ValueError):
            shutdown_host('192.168.0.221')

    def test_remote_shutdown_filters_project_processes(self):
        from src.korean_tutor_assistant.inference.lifecycle import REMOTE_PROGRAM
        namespace = {}
        exec(REMOTE_PROGRAM.split('result = stop()')[0], namespace)
        managed, runtime, judge = namespace['managed'], namespace['runtime'], namespace['judge']
        self.assertTrue(managed(runtime + '/ollama/ollama serve'))
        self.assertTrue(managed(runtime + '/venv/bin/python -m korean_tutor_assistant.inference.server --host 0.0.0.0'))
        self.assertTrue(managed(judge + '/kev-src-abc/.venv/bin/python -u -m kev.serve --port 18765'))
        for command in ('/usr/bin/python -m other.server', '/Applications/Ollama.app/ollama serve',
                        '/bin/zsh -c echo " -m kev.serve "', runtime + '/venv/bin/python unrelated.py'):
            self.assertFalse(managed(command), command)

    def test_judge_four_outcomes_and_malformed_scores(self) -> None:
        client = JudgeClient("http://localhost:18765", "test")
        for a, s, expected in [(0.9, 0.9, (True, True)), (0.9, 0.1, (True, False)),
                               (0.1, 0.9, (False, True)), (0.1, 0.1, (False, False))]:
            with patch.object(client, "_request", return_value={"answers": {"answer": {"noul": a}, "suggest": {"noul": s}}}):
                self.assertEqual(client.classify("발화"), expected)
        with patch.object(client, "_request", return_value={"answers": {"answer": {"noul": float("nan")}, "suggest": {"noul": .8}}}):
            with self.assertRaises(InferenceError):
                client.classify("발화")

    def test_judge_prepare_reads_kev_model_cards(self):
        client = JudgeClient("http://localhost:18765", "test")
        with patch.object(client, "_request", return_value={"models": [{"name": "kev-latest"}, {"name": "jev-latest"}]}):
            client.prepare()
        with patch.object(client, "_request", return_value={"models": [{"name": "other-model"}]}):
            with self.assertRaises(InferenceError):
                client.prepare()

    def _write(self, data: object) -> Path:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "servers.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_reads_model_lab_servers_and_default(self) -> None:
        path = self._write({"default": "LLM-Node", "servers": {
            "LLM-Main": {"url": "http://192.168.0.221:8765", "token": "a"},
            "LLM-Node": {"url": "http://192.168.0.150:8765", "token": "b"},
        }})

        profiles, default = load_server_profiles(path)

        self.assertEqual([p.name for p in profiles], ["LLM-Main", "LLM-Node"])
        self.assertEqual(default, "LLM-Node")

    def test_first_server_is_default_when_unset(self) -> None:
        path = self._write({"servers": {"LLM-Main": {"url": "http://192.168.0.221:8765", "token": "a"}}})

        self.assertEqual(load_server_profiles(path)[1], "LLM-Main")

    def test_rejects_unknown_default_and_missing_token(self) -> None:
        with self.assertRaises(ValueError):
            load_server_profiles(self._write({"default": "X", "servers": {
                "LLM-Main": {"url": "http://192.168.0.221:8765", "token": "a"}}}))
        with self.assertRaises(ValueError):
            load_server_profiles(self._write({"servers": {"LLM-Main": {"url": "http://192.168.0.221:8765"}}}))

    def test_retarget_changes_url_and_token(self) -> None:
        client = InferenceClient("http://127.0.0.1:8765", "a")

        client.retarget("http://192.168.0.150:8765/", "b")

        self.assertEqual((client.url, client.token), ("http://192.168.0.150:8765", "b"))
        with self.assertRaises(ValueError):
            client.retarget("http://192.168.0.150:8765/v1", "b")


if __name__ == "__main__":
    unittest.main()
