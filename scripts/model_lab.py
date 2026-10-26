"""Serve a loopback model testing UI and run repeatable cross-host benchmarks."""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from korean_tutor_assistant.inference.benchmark import CASES, summarize
from korean_tutor_assistant.inference.client import InferenceClient


def _save(path, result):
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    partial.replace(path)


class Lab:
    """Keep credentials server-side and serialize each host's benchmark operations."""

    def __init__(self, config, output):
        self.hosts = json.loads(Path(config).read_text(encoding="utf-8"))["servers"]
        self.output = Path(output)
        self.locks = {name: threading.Lock() for name in self.hosts}
        self.review_lock = threading.Lock()

    def call(self, data):
        """Configure an allowlisted host and execute one test or a 20-case suite."""
        if data.get("action") == "review":
            if not re.fullmatch(r"[0-9]+", str(data.get("id", ""))):
                raise ValueError("invalid result id")
            if data.get("rating") not in {"correct", "partial", "incorrect", "unreviewed"}:
                raise ValueError("invalid review rating")
            with self.review_lock:
                path = self.output / (data["id"] + ".json")
                result = json.loads(path.read_text(encoding="utf-8"))
                index = data["index"]
                if type(index) is not int or not 0 <= index < len(result["rows"]):
                    raise ValueError("invalid sample index")
                if not result.get("complete", True):
                    raise ValueError("benchmark is still running")
                result["rows"][index]["quality"] = data["rating"]
                _save(path, result)
            return {"saved": True}
        name = data["server"]
        host = self.hosts[name]
        client = InferenceClient(host["url"], host["token"], timeout=240)
        with self.locks[name]:
            if data.get("action") == "models":
                return client.models()
            model = data["model"]
            client.configure(model, "small")
            client.request("/v1/prepare", {"engine": "stt"})
            # Warmup is recorded separately, never mixed into warm latency samples.
            started = time.perf_counter()
            client.request("/v1/prepare", {"engine": "llm"})
            warmup = time.perf_counter() - started
            texts = CASES if data.get("action") == "suite" else [data["text"]]
            rows = []
            self.output.mkdir(parents=True, exist_ok=True)
            path = self.output / (str(time.time_ns()) + ".json")
            for text in texts:
                try:
                    row = client.request("/v1/benchmark", {"text": text, "expected_model": model})
                except Exception as exc:
                    row = {"input": text, "error": str(exc)}
                rows.append(row)
                result = dict(id=path.stem, complete=len(rows) == len(texts),
                              server=name, model=model, warmup_s=warmup, label=data.get("label", "interactive"),
                              summary=summarize(rows), rows=rows)
                _save(path, result)
            return result


def main():
    """Start the local browser UI or run one model suite from the CLI."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--server")
    parser.add_argument("--model")
    parser.add_argument("--label", default="commandline")
    args = parser.parse_args()
    lab = Lab(args.config, args.output)
    if args.server:
        print(json.dumps(lab.call(dict(server=args.server, model=args.model, action="suite", label=args.label)), ensure_ascii=False))
        return

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(300)

        def log_message(self, *args):
            pass

        def send(self, status, body, mime="application/json; charset=utf-8"):
            raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def valid_host(self):
            return self.headers.get("Host") in {f"127.0.0.1:{args.port}", f"localhost:{args.port}"}

        def do_GET(self):
            if not self.valid_host():
                return self.send(403, {"error": "invalid host"})
            if self.path == "/api/servers":
                return self.send(200, {"servers": list(lab.hosts)})
            if self.path == "/api/results":
                results = [dict(json.loads(p.read_text(encoding="utf-8")), id=p.stem)
                           for p in sorted(lab.output.glob("*.json"), reverse=True)
                           if re.fullmatch(r"[0-9]+", p.stem)]
                return self.send(200, {"results": [r for r in results if r.get("complete", True)]})
            if self.path != "/":
                return self.send(404, {"error": "not found"})
            self.send(200, Path(__file__).with_name("model_lab.html").read_bytes(), "text/html; charset=utf-8")

        def do_POST(self):
            origin = self.headers.get("Origin")
            if not self.valid_host() or origin not in {None, "http://" + self.headers.get("Host", "")}:
                return self.send(403, {"error": "invalid origin"})
            if self.path != "/api/test" or self.headers.get_content_type() != "application/json":
                return self.send(400, {"error": "JSON request required"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 64000:
                    raise ValueError("invalid request size")
                self.send(200, lab.call(json.loads(self.rfile.read(size))))
            except Exception as exc:
                self.send(400, {"error": str(exc)})

    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Model Lab http://127.0.0.1:{args.port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
