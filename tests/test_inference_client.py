from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.korean_tutor_assistant.inference.client import InferenceClient, load_server_profiles


class ServerProfileTests(unittest.TestCase):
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
