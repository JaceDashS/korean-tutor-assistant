"""AI 컴퓨터에서 실행하는 인증된 LAN 추론 API."""
from __future__ import annotations
import argparse
import hmac
import json
import logging
import os
import threading
from dataclasses import asdict, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .protocol import API_VERSION, MAX_BODY_BYTES, SAMPLE_RATE, decode_audio, decode_context, decode_utterance

from ..config import OLLAMA_HOST
from .idle_watch import mark_use
from .settings import ServerSettings, LLM_OPTIONS, STT_OPTIONS
from .ollama_admin import OllamaAdmin

logger = logging.getLogger(__name__)


class InferenceService:
    def __init__(self, llm=None, stt=None, settings=None, admin=None):
        self.settings = settings or ServerSettings.from_environment()
        self.admin = admin or OllamaAdmin()
        self.llm_options = LLM_OPTIONS
        self.llm = llm
        self.stt = stt
        self.llm_lock = threading.Lock()
        self.stt_lock = threading.Lock()
        self.ready = {"llm": False, "stt": False}

    def _llm(self):
        if self.llm is None:
            from ..llm.ollama_engine import OllamaEngine
            self.llm = OllamaEngine(model=self.settings.llm_model,
                                    host=os.environ.get("KTA_OLLAMA_URL", OLLAMA_HOST),
                                    context=self.settings.context, keep_alive=self.settings.keep_alive)
        return self.llm

    def _stt(self):
        if self.stt is None:
            from ..stt.faster_whisper_engine import FasterWhisperEngine
            self.stt = FasterWhisperEngine(model_name=self.settings.stt_model,
                                         device=self.settings.stt_device,
                                         compute_type=self.settings.stt_compute_type)
        return self.stt

    def catalog(self):
        try:
            installed = self.admin.installed()
            options = self.admin.options(installed)
            error = None
        except Exception:
            installed, options = {}, self.llm_options
            error = "Ollama 연결 실패: AI 컴퓨터에서 Ollama를 실행하세요."
        with self.llm_lock, self.stt_lock:
            self.llm_options = options
            return {"llm": [{**asdict(item), "installed": item.id in installed} for item in options],
                    "stt": [asdict(item) for item in STT_OPTIONS], "ollama_error": error,
                    "settings": self.settings.public(options)}

    def configure(self, data):
        if set(data) - {"llm_model", "stt_model", "context"}:
            raise ValueError("only llm_model, stt_model and context can be changed remotely")
        installed = self.admin.installed()
        options = self.admin.options(installed)
        with self.llm_lock, self.stt_lock:
            updated = replace(self.settings, **data)
            updated.validate(options)
            if updated.llm_model not in installed:
                raise ValueError("selected LLM is not installed; run ollama pull on the AI computer")
            if updated != self.settings:
                if updated.llm_model != self.settings.llm_model or updated.context != self.settings.context:
                    if self.llm is not None and self.ready["llm"]:
                        self.admin.unload(self.settings.llm_model)
                    self.llm = None
                    self.ready["llm"] = False
                if updated.stt_model != self.settings.stt_model:
                    if self.stt is not None and hasattr(self.stt, "unload"):
                        self.stt.unload()
                    self.stt = None
                    self.ready["stt"] = False
                self.settings = updated
            self.llm_options = options
            return {"settings": self.settings.public(options)}

    def public_settings(self):
        with self.llm_lock, self.stt_lock:
            result = self.settings.public(self.llm_options)
            if self.stt is not None:
                result["resolved_stt_device"] = getattr(self.stt, "device", None)
                result["resolved_stt_compute_type"] = getattr(self.stt, "compute_type", None)
            return result

    def prepare(self, engine):
        if engine not in self.ready:
            raise ValueError("invalid engine")
        lock = self.llm_lock if engine == "llm" else self.stt_lock
        with lock:
            if engine == "llm":
                # Ollama는 keep_alive가 지나면 모델을 내리므로 준비 요청마다 다시 적재를 확인한다.
                self._llm().warm_up()
            elif not self.ready[engine]:
                self._stt().load()
            self.ready[engine] = True
        return {"ready": engine}

    def generate(self, data):
        operation = data.get("operation")
        if operation not in {"answer", "reply", "suggestions"}:
            raise ValueError("invalid operation")
        utterance = decode_utterance(data.get("utterance"))
        context = decode_context(data.get("context", []))
        index = data.get("current_context_index")
        if index is not None:
            if type(index) is not int or not 0 <= index < len(context):
                raise ValueError("invalid current context index")
            if (context[index].source, context[index].text, context[index].lang, context[index].kind) != (utterance.source, utterance.text, utterance.lang, utterance.kind):
                raise ValueError("current context does not match utterance")
            utterance = context[index]
        options = {"conversation_context": context}
        if operation == "answer":
            if type(data.get("detailed", False)) is not bool:
                raise ValueError("detailed must be boolean")
            options["detailed"] = data.get("detailed", False)
        elif operation == "reply":
            selected = data.get("selected_text")
            if not isinstance(selected, str) or len(selected) > 16000:
                raise ValueError("invalid selected text")
            options["selected_text"] = selected
        else:
            avoid = data.get("avoid", [])
            if not isinstance(avoid, list) or len(avoid) > 100 or any(not isinstance(s, str) or len(s) > 256 for s in avoid):
                raise ValueError("invalid avoid list")
            if type(data.get("partial", False)) is not bool:
                raise ValueError("partial must be boolean")
            options.update(avoid=avoid, partial=data.get("partial", False))
        with self.llm_lock:
            engine = self._llm()
            loaded = getattr(engine, "load_seconds", 0.0)
            result = getattr(engine, operation)(utterance, **options)
            loaded = getattr(engine, "load_seconds", 0.0) - loaded
            self.ready["llm"] = True
        return {"result": [asdict(row) for row in result] if operation == "suggestions" else result,
                "load_seconds": round(loaded, 3)}

    def transcribe(self, data):
        if data.get("sample_rate") != SAMPLE_RATE or data.get("language") not in {None, "ko", "ja", "en"}:
            raise ValueError("invalid audio format or language")
        samples = decode_audio(data)
        with self.stt_lock:
            text, info = self._stt().transcribe(samples, language=data.get("language"))
            self.ready["stt"] = True
        return {"text": text, "info": {"language": getattr(info, "language", None),
                "language_probability": getattr(info, "language_probability", None)}}


class InferenceServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 8

    def __init__(self, address, handler, service, token):
        self.service = service
        self.token = token
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            request.sendall(b"HTTP/1.0 503 Service Unavailable\r\nContent-Length: 0\r\n\r\n")
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, format, *args):
        # 요청 본문과 인증 헤더는 접근 로그에 기록하지 않는다.
        logger.info("%s %s", self.client_address[0], format % args)

    def _send(self, status, body):
        raw = json.dumps({"api_version": API_VERSION, **body}, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _authorized(self):
        supplied = self.headers.get("Authorization", "").encode("utf-8")
        expected = ("Bearer " + self.server.token).encode("utf-8")
        if not hmac.compare_digest(supplied, expected):
            self._send(401, {"error": "unauthorized"})
            return False
        return True

    def do_GET(self):
        if not self._authorized():
            return
        if self.path == "/v1/models":
            self._send(200, self.server.service.catalog())
            return
        if self.path != "/health":
            self._send(404, {"error": "not found"})
            return
        self._send(200, {"status": "ok", "ready": dict(self.server.service.ready),
                         "settings": self.server.service.public_settings()})

    def do_POST(self):
        if not self._authorized():
            return
        if self.path not in {"/v1/prepare", "/v1/llm", "/v1/stt", "/v1/config", "/v1/benchmark", "/v1/activity"}:
            self._send(404, {"error": "not found"})
            return
        # 상태 조회(GET)는 사용으로 치지 않는다. 긴 요청은 끝난 시각도 남긴다.
        mark_use()
        try:
            if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
                raise ValueError("JSON content type required; transfer encoding unsupported")
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY_BYTES:
                self._send(413, {"error": "request body too large or empty"})
                return
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError("incomplete request body")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("request must be an object")
            service = self.server.service
            if self.path == "/v1/activity":
                result = {}
            elif self.path == "/v1/benchmark":
                from .benchmark import measure
                result = measure(service, data.get("text"), data.get("expected_model"))
            elif self.path == "/v1/config":
                result = service.configure(data)
            elif self.path == "/v1/prepare":
                result = service.prepare(data.get("engine"))
            elif self.path == "/v1/llm":
                result = service.generate(data)
            else:
                result = service.transcribe(data)
            self._send(200, result)
        except (ValueError, TypeError, KeyError) as exc:
            self._send(400, {"error": str(exc)})
        except Exception as exc:
            logger.error("Inference failed (%s)", type(exc).__name__)
            self._send(503, {"error": "inference unavailable"})
        finally:
            mark_use()


def create_server(host="127.0.0.1", port=8765, token=None, service=None):
    token = token if token is not None else os.environ.get("KTA_AI_TOKEN", "")
    if len(token) < 16:
        raise ValueError("KTA_AI_TOKEN must contain at least 16 characters")
    return InferenceServer((host, port), Handler, service or InferenceService(), token)


def main(argv=None):
    parser = argparse.ArgumentParser(description="LAN AI inference server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--llm-model", help="Ollama 모델 태그")
    parser.add_argument("--stt-model", choices=[m.id for m in STT_OPTIONS])
    parser.add_argument("--memory-gb", type=float, help="시스템 또는 통합 메모리 용량")
    parser.add_argument("--list-models", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    try:
        settings = ServerSettings.from_environment()
        updates = {name: getattr(args, name) for name in ("llm_model", "stt_model", "memory_gb") if getattr(args, name) is not None}
        settings = replace(settings, **updates)
        service = InferenceService(settings=settings)
        if settings.llm_model not in {item.id for item in LLM_OPTIONS}:
            service.llm_options = service.admin.options(service.admin.installed())
        settings.validate(service.llm_options)
        if args.list_models:
            print(json.dumps(service.catalog(), ensure_ascii=False, indent=2))
            return 0
        server = create_server(args.host, args.port, service=service)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    with server:
        logger.info("AI API listening on %s:%d", args.host, server.server_port)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
