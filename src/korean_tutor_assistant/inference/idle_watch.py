"""한동안 쓰지 않은 이 프로젝트의 Mac 서버를 내리는 감시 프로세스.

Mac은 Neural Desk와 함께 쓰므로 모델을 오래 붙들지 않는다. `scripts/run_mac.sh`가
서버를 띄울 때마다 함께 실행하며, 같은 Mac에는 하나만 남는다. 감시할 서버가 없으면
스스로 끝난다. 감시는 PC가 아니라 Mac에서 한다. SSH로 들여다보면 그 접속만으로
Neural Desk가 Mac을 운영자 사용 중으로 표시하기 때문이다.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
import signal
import subprocess
import time

from .lifecycle import PROCESS_TOOLS

logger = logging.getLogger(__name__)

# Neural Desk의 유휴 반납과 운영자 사용 기록도 60분이라 같은 기준을 쓴다.
DEFAULT_IDLE_MINUTES = 60.0
CHECK_SECONDS = 60.0
# 서버가 뜨기 전에 감시가 먼저 시작되므로 몇 번은 빈 상태를 기다린다.
EMPTY_CHECKS = 3
USE_FILE = "last-use"


def mark_use() -> None:
    """추론 서버를 실제로 사용했음을 감시 프로세스가 읽는 파일에 남긴다."""
    runtime = os.environ.get("KTA_RUNTIME")
    if not runtime:
        return
    try:
        Path(runtime, USE_FILE).touch()
    except OSError as exc:
        logger.warning("Could not record use (%s)", type(exc).__name__)


def idle_minutes() -> float:
    """KTA_IDLE_MINUTES를 읽는다. 0이면 자동 종료를 끈다."""
    value = float(os.environ.get("KTA_IDLE_MINUTES", DEFAULT_IDLE_MINUTES))
    if not 0 <= value <= 1440:
        raise ValueError("KTA_IDLE_MINUTES must be between 0 and 1440")
    return value


def log_paths(lsof_output: str) -> dict[int, set[str]]:
    """`lsof -Fptn` 출력에서 프로세스별 표준 출력 파일 경로를 꺼낸다."""
    result: dict[int, set[str]] = {}
    pid, kind = 0, ""
    for line in lsof_output.splitlines():
        field, value = line[:1], line[1:]
        if field == "p":
            pid = int(value)
            result.setdefault(pid, set())
        elif field == "f":
            kind = ""
        elif field == "t":
            kind = value
        elif field == "n" and kind == "REG":
            result[pid].add(value)
    return result


def request_log_time(pid: int) -> float | None:
    """Kev가 요청마다 한 줄씩 쓰는 로그의 수정 시각. 로그 파일이 없으면 None."""
    output = subprocess.run(
        ["/usr/sbin/lsof", "-nP", "-w", "-a", "-p", str(pid), "-d", "1,2", "-Fptn"],
        capture_output=True, text=True, timeout=20).stdout
    times = []
    for path in log_paths(output).get(pid, ()):
        try:
            times.append(os.stat(path).st_mtime)
        except OSError:
            continue
    return max(times, default=None)


class IdleWatch:
    """한 Mac의 프로젝트 서버 전체를 묶어 마지막 사용 시각을 추적한다."""

    def __init__(self, runtime: Path, limit_seconds: float, *, tools: dict | None = None,
                 judge_time=request_log_time) -> None:
        if tools is None:
            tools = {}
            exec(PROCESS_TOOLS, tools)
        self.tools = tools
        self.use_file = runtime / USE_FILE
        self.limit = limit_seconds
        self.judge_time = judge_time
        self.seen: set[int] = set()
        self.noted = 0.0
        self.warned: set[int] = set()

    def _last_use(self, processes: dict[int, str], services: dict[int, str], now: float) -> float:
        # 새 서버나 새로 적재된 모델, 진행 중인 내려받기는 지금 사용한 것으로 본다.
        ollama = self.tools["runtime"] + "/ollama/"
        current = services.keys() | {pid for pid, command in processes.items() if command.startswith(ollama)}
        pulling = any(command.startswith(ollama + "ollama pull") for command in processes.values())
        if pulling or current - self.seen:
            self.noted = now
        self.seen = current
        times = [self.noted]
        try:
            times.append(self.use_file.stat().st_mtime)
        except OSError:
            pass
        for pid, command in services.items():
            if " -m kev.serve " not in command + " ":
                continue
            used = self.judge_time(pid)
            if used is None:
                # 사용 여부를 알 수 없으면 수업 중에 끊지 않도록 남겨 둔다.
                if pid not in self.warned:
                    logger.warning("Judge %d has no log file; idle shutdown is off while it runs", pid)
                    self.warned.add(pid)
                used = now
            times.append(used)
        return min(max(times), now)

    def check(self, now: float) -> str:
        """한 번 점검하고 `empty`, `busy`, `stopped`, `failed` 중 하나를 돌려준다."""
        processes = {pid: command for pid, (_, command) in self.tools["processes"]().items()}
        services = {pid: command for pid, command in processes.items() if self.tools["managed"](command)}
        if not services:
            self.seen = set()
            return "empty"
        idle = now - self._last_use(processes, services, now)
        if idle < self.limit:
            return "busy"
        logger.info("Idle for %.0f minutes; stopping %d project processes", idle / 60, len(services))
        report = self.tools["stop"]()
        logger.info("Shutdown report: %s", report)
        return "failed" if report["remaining"] else "stopped"


def run(watch: IdleWatch, interval: float, *, sleep=time.sleep, clock=time.time) -> None:
    """감시할 서버가 연속으로 보이지 않을 때까지 점검을 반복한다."""
    empty = 0
    while empty < EMPTY_CHECKS:
        try:
            state = watch.check(clock())
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            logger.warning("Check failed (%s); retrying", type(exc).__name__)
            state = "failed"
        # 종료 직후에도 바로 끝내지 않는다. 그 사이 다시 켠 서버를 놓치지 않기 위해서다.
        empty = empty + 1 if state == "empty" else 0
        sleep(interval)


def main() -> int:
    """이 Mac에서 감시를 하나만 실행한다."""
    import fcntl

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    minutes = idle_minutes()
    if not minutes:
        logger.info("Idle shutdown is disabled")
        return 0
    runtime = Path(os.environ["KTA_RUNTIME"])
    with (runtime / "idle-watch.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        # 서버를 띄운 터미널이나 SSH 접속이 끝나도 감시는 남는다.
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        try:
            os.setsid()
        except PermissionError:
            pass
        logger.info("Watching project servers; idle limit %g minutes", minutes)
        run(IdleWatch(runtime, minutes * 60), min(CHECK_SECONDS, minutes * 20))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
