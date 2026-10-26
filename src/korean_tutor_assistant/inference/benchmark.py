"""Repeatable measurements using the production suggestion prompt and parser."""
from __future__ import annotations

import json
import platform
import statistics
import subprocess
import threading
import time
from dataclasses import asdict
from urllib.request import Request, urlopen

from ..llm.ollama_engine import OllamaEngine, OllamaError
from ..models import Utterance

CASES = (
    "주말에 부산에 다녀왔어요.", "체크인은 몇 시에 하나요?",
    "어제 친구와 김치찌개를 먹었어요.", "다음 달에 제주도로 여행을 가요.",
    "요즘 한국어 발음이 어려워요.", "비가 와서 약속을 취소했어요.",
    "새 직장에서 일을 시작했어요.", "오늘 회의가 세 시로 바뀌었어요.",
    "주말마다 공원에서 달리기를 해요.", "강아지가 아파서 병원에 갔어요.",
    "한국 드라마를 보면서 공부해요.", "이 식당은 예약이 필요해요.",
    "부모님께 생일 선물을 보내려고 해요.", "지하철을 잘못 타서 늦었어요.",
    "커피 대신 차를 마시기 시작했어요.", "이번 시험에서 좋은 점수를 받았어요.",
    "집 근처에 새 도서관이 생겼어요.", "부산에서는 해운대만 보고 왔어요.",
    "어제는 피곤해서 운동을 못 했어요.", "여행은 가고 싶은데 아직 날짜는 못 정했어요.",
)


class MemorySampler:
    """Sample total host memory and swap on macOS without changing system limits."""

    def __init__(self):
        self.stop = threading.Event()
        self.samples = []
        self.thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self):
        while not self.stop.is_set():
            try:
                raw = subprocess.check_output(["/usr/bin/vm_stat"], text=True, timeout=2)
                page_size = int(raw.split("page size of ")[1].split(" bytes")[0])
                pages = {line.split(":")[0]: int(line.split(":")[1].strip().strip("."))
                         for line in raw.splitlines()[1:] if ":" in line}
                total = int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"], text=True))
                available = page_size * sum(pages.get(k, 0) for k in ("Pages free", "Pages inactive", "Pages speculative"))
                swap = subprocess.check_output(["/usr/sbin/sysctl", "-n", "vm.swapusage"], text=True).strip()
                self.samples.append({"used_gb": (total - available) / 1024**3, "swap": swap})
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                pass
            self.stop.wait(0.25)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join(3)

    def result(self):
        """Return observed samples; this is not an allocator-level peak measurement."""
        return {"sampled_host_peak_used_gb": max((s["used_gb"] for s in self.samples), default=None),
                "memory_samples": len(self.samples), "swap_first": self.samples[0]["swap"] if self.samples else None,
                "swap_last": self.samples[-1]["swap"] if self.samples else None,
                "memory_method": "vm_stat total minus free inactive speculative; 250ms sampling; includes all apps"}


class MeasuredEngine(OllamaEngine):
    """Run the production prompt with streaming transport to measure first output."""

    def _generate(self, system, prompt, num_predict, output_format=None):
        payload = dict(model=self.model, system=system, prompt=prompt, stream=True,
                       think=False, keep_alive=self.keep_alive,
                       options=dict(num_ctx=self.context, num_predict=num_predict, temperature=0.2))
        if output_format:
            payload["format"] = output_format
        request = Request(self.host + "/api/generate", json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
        start = time.perf_counter()
        first = None
        text = []
        final = None
        with urlopen(request, timeout=180) as response:
            for line in response:
                row = json.loads(line)
                if row.get("error"):
                    raise RuntimeError(row["error"])
                chunk = row.get("response", "")
                if chunk:
                    first = first if first is not None else time.perf_counter() - start
                    text.append(chunk)
                if row.get("done"):
                    final = row
        if final is None:
            raise RuntimeError("incomplete Ollama stream")
        self.measurement = {
            "first_output_s": first, "generation_s": time.perf_counter() - start,
            "tokens_per_s": final.get("eval_count", 0) / max(final.get("eval_duration", 0) / 1e9, 1e-9),
            "eval_count": final.get("eval_count"), "done_reason": final.get("done_reason"),
            "load_s": final.get("load_duration", 0) / 1e9,
            "raw_output": "".join(text), "prompt": prompt,
        }
        return "".join(text)


def measure(service, text, expected_model=None):
    """Measure one production suggestion operation under the server model locks."""
    if not isinstance(text, str) or not text.strip() or len(text) > 16000:
        raise ValueError("text must contain 1 to 16000 characters")
    with service.llm_lock, service.stt_lock:
        if expected_model is not None and service.settings.llm_model != expected_model:
            raise ValueError("model changed during benchmark; retry after other work finishes")
        engine = MeasuredEngine(model=service.settings.llm_model,
                                host=service.admin.host, context=service.settings.context,
                                keep_alive=service.settings.keep_alive)
        started = time.perf_counter()
        error = None
        result = []
        with MemorySampler() as memory:
            try:
                result = engine.suggestions(Utterance(source="them", text=text, lang="ko", kind="chat"))
            except (OllamaError, RuntimeError) as exc:
                error = str(exc)
        total = time.perf_counter() - started
        running = service.admin._request("/api/ps")
        raw = engine._parse_json(engine.measurement["raw_output"]) if not error else {}
        rows = raw.get("suggestions", [])
        labels = [str(r.get("label", r.get("text", ""))) for r in rows if isinstance(r, dict)]
        return {**getattr(engine, "measurement", {}), **memory.result(), "total_s": total, "input": text,
                **({"error": error} if error else {}),
                "model": engine.model, "context": engine.context, "think": False,
                "temperature": 0.2, "platform": platform.platform(),
                "settings": service.settings.public(service.llm_options),
                "resident_models": running.get("models", []),
                "raw_three_distinct": len(labels) == 3 and len(set(labels)) == 3 and all(labels),
                "within_2s": total <= 2.0, "quality": "unreviewed",
                "suggestions": [asdict(row) for row in result]}


def summarize(rows):
    """Summarize successful samples while preserving the number of failed requests."""
    times = sorted(row["total_s"] for row in rows if "error" not in row)
    return {"count": len(rows), "failures": sum("error" in row for row in rows),
            "median_s": statistics.median(times) if times else None,
            "max_s": max(times) if times else None,
            "within_2s": sum(t <= 2 for t in times)}
