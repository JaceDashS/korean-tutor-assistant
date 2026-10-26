"""OS별 실행·모델 전환·메모리 가이드 검증. 실제 모델은 적재하지 않는다."""
from __future__ import annotations
import os
import sys
from pathlib import Path
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from dataclasses import asdict
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from korean_tutor_assistant.inference.settings import ServerSettings, LLM_OPTIONS, STT_OPTIONS, resolve_stt_runtime
from korean_tutor_assistant.inference.ollama_admin import OllamaAdmin
from korean_tutor_assistant.inference.server import InferenceService, create_server
from korean_tutor_assistant.inference.client import InferenceClient, InferenceError
from korean_tutor_assistant.audio.devices import microphone, counterpart


class FakeAdmin:
    def __init__(self):
        self.unloaded = []
        self.models = {item.id: 2_000_000_000 for item in LLM_OPTIONS}

    def installed(self):
        return self.models

    def options(self, installed):
        return OllamaAdmin().options(installed)

    def unload(self, model):
        self.unloaded.append(model)


class SettingsTests(unittest.TestCase):
    def test_default_budget_and_larger_context(self):
        settings = ServerSettings()
        settings.validate()
        self.assertEqual(settings.estimated_memory(), 9.5)
        with self.assertRaises(ValueError):
            ServerSettings(llm_model="qwen3:8b", stt_model="large-v3-turbo", context=4096).validate()

    def test_unified_memory_keeps_one_gb_safety_margin(self):
        with self.assertRaises(ValueError):
            ServerSettings(llm_model="qwen3:8b", stt_model="large-v3-turbo").validate()
        ServerSettings(llm_model="qwen3:8b", stt_model="small").validate()
        with patch("platform.system", return_value="Darwin"):
            public = ServerSettings().public()
        self.assertEqual(public["memory_kind"], "unified")
        self.assertEqual(public["memory_limit_gb"], 15)

    def test_invalid_settings(self):
        for values in [{"memory_gb": float("nan")}, {"memory_gb": 2}, {"context": 8192},
                       {"stt_model": "unknown"}, {"llm_model": "unknown"}]:
            with self.assertRaises(ValueError):
                ServerSettings(**values).validate()

    def test_new_candidates_respect_host_memory(self):
        ServerSettings(llm_model="qwen3.5:9b").validate()
        ServerSettings(llm_model="qwen3.6:35b", memory_gb=32).validate()
        with self.assertRaisesRegex(ValueError, "memory"):
            ServerSettings(llm_model="qwen3.6:35b", memory_gb=16).validate()

    def test_environment_overrides(self):
        with patch.dict(os.environ, {"KTA_LLM_MODEL": "qwen3:4b", "KTA_STT_MODEL": "base", "KTA_MEMORY_GB": "16"}, clear=True):
            settings = ServerSettings.from_environment()
        self.assertEqual(settings.llm_model, "qwen3:4b")
        self.assertEqual(settings.stt_model, "base")

    def test_mac_uses_cpu_and_rejects_cuda(self):
        with patch("platform.system", return_value="Darwin"):
            self.assertEqual(resolve_stt_runtime(), ("cpu", "int8"))
            with self.assertRaises(ValueError):
                resolve_stt_runtime("cuda")
            with self.assertRaises(ValueError):
                ServerSettings(stt_device="cuda").validate()

    def test_windows_gpu_detection_and_cpu_fallback(self):
        with patch("platform.system", return_value="Windows"), patch("korean_tutor_assistant.cuda_dll.ensure_cuda_dlls"):
            with patch.dict(sys.modules, {"ctranslate2": SimpleNamespace(get_cuda_device_count=lambda: 1)}):
                self.assertEqual(resolve_stt_runtime(), ("cuda", "float16"))
            with patch.dict(sys.modules, {"ctranslate2": SimpleNamespace(get_cuda_device_count=lambda: 0)}):
                self.assertEqual(resolve_stt_runtime(), ("cpu", "int8"))
        with self.assertRaises(ValueError):
            resolve_stt_runtime("cpu", "float16")

    def test_installed_custom_model_has_estimate(self):
        options = OllamaAdmin().options({"custom:latest": 2 * 1024**3})
        settings = ServerSettings(llm_model="custom:latest")
        settings.validate(options)
        self.assertGreater(settings.estimated_memory(options), 4)


class ModelApiTests(unittest.TestCase):
    def setUp(self):
        self.admin = FakeAdmin()
        self.old_stt = SimpleNamespace(unload=lambda: setattr(self, "stt_unloaded", True))
        self.service = InferenceService(llm=object(), stt=self.old_stt, settings=ServerSettings(), admin=self.admin)
        self.service.ready = {"llm": True, "stt": True}
        self.server = create_server(port=0, token="model-tests-token-16", service=self.service)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.client = InferenceClient("http://127.0.0.1:" + str(self.server.server_port), "model-tests-token-16", 2)
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def test_catalog_and_model_switch_release_old_models(self):
        catalog = self.client.models()
        self.assertEqual({row["id"] for row in catalog["llm"]}, {row.id for row in LLM_OPTIONS})
        self.assertTrue(all(item["installed"] for item in catalog["llm"]))
        result = self.client.configure("qwen3:4b", "base")
        self.assertEqual(result["settings"]["llm_model"], "qwen3:4b")
        self.assertEqual(self.admin.unloaded, [ServerSettings().llm_model])
        self.assertTrue(self.stt_unloaded)
        self.assertIsNone(self.service.llm)
        self.assertIsNone(self.service.stt)
        self.assertFalse(self.client.health()["ready"]["llm"])

    def test_uninstalled_and_over_budget_do_not_mutate_settings(self):
        del self.admin.models["qwen3:4b"]
        with self.assertRaisesRegex(InferenceError, "not installed"):
            self.client.configure("qwen3:4b", "small")
        with self.assertRaisesRegex(InferenceError, "memory"):
            self.client.request("/v1/config", {"llm_model": "qwen3:8b", "stt_model": "large-v3-turbo", "context": 4096})
        self.assertEqual(self.service.settings, ServerSettings())
        self.assertEqual(self.admin.unloaded, [])

    def test_context_change_unloads_llm_but_keeps_stt(self):
        self.client.request("/v1/config", {"context": 1024})
        self.assertEqual(len(self.admin.unloaded), 1)
        self.assertIs(self.service.stt, self.old_stt)

    def test_remote_clients_cannot_change_memory_or_device(self):
        with self.assertRaises(InferenceError):
            self.client.request("/v1/config", {"memory_gb": 999})
        with self.assertRaises(InferenceError):
            self.client.request("/v1/config", {"stt_device": "cuda"})

    def test_model_change_waits_for_running_inference(self):
        completed = threading.Event()
        self.service.llm_lock.acquire()
        worker = threading.Thread(target=lambda: (self.service.configure({"llm_model": "qwen3:4b"}), completed.set()), daemon=True)
        worker.start()
        try:
            self.assertFalse(completed.wait(0.05))
        finally:
            self.service.llm_lock.release()
        worker.join(2)
        self.assertTrue(completed.is_set())


class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.mic = SimpleNamespace(id="mic", name="Physical microphone")
        self.virtual = SimpleNamespace(id="virtual", name="Virtual audio")
        self.sc = SimpleNamespace(default_microphone=lambda: self.mic,
                                  all_microphones=lambda **kw: [self.mic, self.virtual],
                                  default_speaker=lambda: SimpleNamespace(id="speaker"),
                                  get_microphone=lambda **kw: self.virtual)
        self.env_patch = patch.dict(os.environ, {}, clear=True)
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def test_windows_loopback_and_microphone(self):
        with patch("platform.system", return_value="Windows"):
            self.assertIs(counterpart(self.sc), self.virtual)
        self.assertIs(microphone(self.sc), self.mic)

    def test_mac_requires_explicit_virtual_input(self):
        with patch("platform.system", return_value="Darwin"):
            with self.assertRaisesRegex(RuntimeError, "KTA_LOOPBACK_DEVICE"):
                counterpart(self.sc)
            os.environ["KTA_LOOPBACK_DEVICE"] = "Virtual audio"
            self.assertIs(counterpart(self.sc), self.virtual)

    def test_ambiguous_missing_or_same_inputs_are_rejected(self):
        os.environ["KTA_LOOPBACK_DEVICE"] = "mic"
        with self.assertRaises(RuntimeError):
            counterpart(self.sc)
        os.environ["KTA_MIC_DEVICE"] = "missing"
        with self.assertRaises(RuntimeError):
            microphone(self.sc)


class OllamaPayloadTests(unittest.TestCase):
    def test_selected_context_keep_alive_and_thinking(self):
        from korean_tutor_assistant.llm.ollama_engine import OllamaEngine
        import json
        response = SimpleNamespace(read=lambda: b'{"response":"ready"}',
                                   __enter__=lambda self: self, __exit__=lambda *args: None)
        from unittest.mock import MagicMock
        managed = MagicMock()
        managed.__enter__.return_value = response
        with patch("urllib.request.urlopen", return_value=managed) as opened:
            engine = OllamaEngine("qwen3:4b", context=2048, keep_alive="2m")
            engine.warm_up()
            body = json.loads(opened.call_args.args[0].data)
        self.assertEqual(body["model"], "qwen3:4b")
        self.assertEqual(body["options"]["num_ctx"], 2048)
        self.assertEqual(body["keep_alive"], "2m")
        self.assertFalse(body["think"])


if __name__ == "__main__":
    unittest.main()
