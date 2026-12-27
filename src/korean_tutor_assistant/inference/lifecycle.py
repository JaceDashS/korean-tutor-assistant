"""Start and stop configured Mac model services over the user's verified SSH connections."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import logging
import os
from pathlib import Path
import shlex
import subprocess
from urllib.parse import urlsplit

from ..config import JUDGE_RUN, LLM_MAIN_HOST, LLM_NODE_HOST

logger = logging.getLogger(__name__)

# 표시 이름, SSH 키 파일, known_hosts에 검증된 호스트 키가 기록된 이름.
# 주소가 바뀐 뒤에도 처음 검증한 키로 같은 컴퓨터인지 확인한다.
MANAGED_HOSTS = {
    LLM_MAIN_HOST: ("LLM-Main", "llm_main", "192.168.0.221"),
    LLM_NODE_HOST: ("LLM-Node", "llm_node", "192.168.0.150"),
}

# 원격 종료와 Mac의 유휴 감시(idle_watch)가 같은 프로세스 선별·종료 코드를 쓴다.
PROCESS_TOOLS = r'''
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import time

runtime = str(Path.home() / "Library/Application Support/korean-tutor-assistant")
judge = str(Path.home() / ".cache/kta-judge-bench")

def processes():
    raw = subprocess.check_output(
        ["/bin/ps", "-axo", "uid=,pid=,ppid=,command="], text=True)
    result = {}
    for line in raw.splitlines():
        parts = line.strip().split(None, 3)
        if len(parts) == 4 and int(parts[0]) == os.getuid():
            result[int(parts[1])] = (int(parts[2]), parts[3])
    return result

def managed(command):
    return (
        command == runtime + "/ollama/ollama serve"
        or (command.startswith(runtime + "/ollama/") and "/runner" in command)
        or (command.startswith(runtime + "/venv/bin/python ")
            and " -m korean_tutor_assistant.inference.server " in command + " ")
        or (command.startswith(judge + "/kev-src-")
            and "/.venv/bin/python " in command
            and " -m kev.serve " in command + " ")
    )

def stop():
    snapshot = processes()
    roots = {pid for pid, (_, command) in snapshot.items() if managed(command)}
    targets = set(roots)
    while True:
        children = {pid for pid, (parent, _) in snapshot.items() if parent in targets}
        if children <= targets:
            break
        targets |= children
    # Parents first, so servers cannot create replacement workers during teardown.
    for sig, duration in ((signal.SIGTERM, 8), (signal.SIGKILL, 3)):
        current = processes()
        for pid in sorted(targets, key=lambda item: item not in roots):
            if pid in current and current[pid][1] == snapshot[pid][1]:
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            current = processes()
            if not any(pid in current and current[pid][1] == snapshot[pid][1]
                       for pid in targets):
                break
            time.sleep(.1)
    remaining = [pid for pid, (_, command) in processes().items() if managed(command)]
    current = processes()
    remaining += [pid for pid in targets if pid in current
                  and current[pid][1] == snapshot[pid][1] and pid not in remaining]
    listening = []
    for port in (8765, 18765, 11434):
        with socket.socket() as connection:
            connection.settimeout(.3)
            if connection.connect_ex(("127.0.0.1", port)) == 0:
                listening.append(port)
    return {"stopped": len(targets), "remaining": remaining, "listening": listening,
            "ok": not remaining and not listening}
'''

# Sent through stdin to the existing Mac-local Python; no shared source or tokens needed.
REMOTE_PROGRAM = PROCESS_TOOLS + r'''
result = stop()
print(json.dumps(result))
raise SystemExit(0 if result["ok"] else 1)
'''


# 켜기 명령에만 쓰는 원격 코드. 소스 위치는 Mac의 편집 가능 설치에서 찾는다.
START_TOOLS = PROCESS_TOOLS + r'''
import importlib.util

SERVICES = {
    "ollama": (11434, "/ollama/ollama serve"),
    "api": (8765, " -m korean_tutor_assistant.inference.server "),
    "judge": (18765, " -m kev.serve "),
}

def listening(port):
    with socket.socket() as connection:
        connection.settimeout(.3)
        return connection.connect_ex(("127.0.0.1", port)) == 0

def running(service):
    return any(managed(command) and SERVICES[service][1] in command + " "
               for _, command in processes().values())

def last_line(path):
    try:
        lines = path.read_text(errors="replace").strip().splitlines()
    except OSError:
        return ""
    return lines[-1][-200:] if lines else ""

def start(services, judge_run, wait):
    found = importlib.util.find_spec("korean_tutor_assistant")
    source = Path(found.origin) if found and found.origin else None
    launcher = source.resolve().parents[2] / "scripts/run_mac.sh" if source else None
    if launcher is None or not launcher.is_file():
        return {"ok": False, "failed": {"source": "missing"}, "started": []}
    logs = Path(runtime) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    launched, failed = {}, {}
    for service in services:
        port = SERVICES[service][0]
        if running(service):
            continue
        if listening(port):
            failed[service] = "port %d is used by another program" % port
            continue
        arguments = ["/bin/bash", str(launcher), service] + ([judge_run] if service == "judge" else [])
        with (logs / (service + ".log")).open("ab") as log:
            launched[service] = subprocess.Popen(arguments, stdin=subprocess.DEVNULL, stdout=log,
                                                 stderr=log, start_new_session=True)
    waiting = [service for service in services if service not in failed]
    deadline = time.monotonic() + wait
    while waiting and time.monotonic() < deadline:
        for service in list(waiting):
            process = launched.get(service)
            if listening(SERVICES[service][0]):
                waiting.remove(service)
            elif process.poll() is not None if process else not running(service):
                waiting.remove(service)
                failed[service] = last_line(logs / (service + ".log")) or "stopped during startup"
        time.sleep(.3)
    failed.update({service: "not ready in %d seconds" % wait for service in waiting})
    return {"ok": not failed, "failed": failed, "started": sorted(launched)}
'''

# 판단 모델은 적재한 뒤에야 포트를 열기 때문에 넉넉히 기다린다.
START_WAIT_SECONDS = 240
# Neural Desk 세션 중에는 Mac이 모든 운영자 SSH 명령에 이 안내만 돌려준다.
SESSION_NOTICE = "Neural Desk session"


class MacInSession(RuntimeError):
    """Neural Desk 세션이 Mac을 쓰고 있어 접속할 수 없다."""


def _run_on_mac(host: str, program: str, timeout: float) -> tuple[str, dict]:
    """검증된 SSH 연결로 Mac의 로컬 Python에서 프로그램을 실행하고 JSON 결과를 읽는다."""
    if host not in MANAGED_HOSTS:
        raise ValueError("관리 대상으로 설정되지 않은 서버입니다: " + host)
    name, key, host_key_alias = MANAGED_HOSTS[host]
    identity = Path.home() / ".ssh" / key
    if not identity.is_file():
        raise RuntimeError(f"{name}: SSH 키를 찾을 수 없습니다.")
    python = '~/Library/Application Support/korean-tutor-assistant/venv/bin/python'
    command = '"$HOME"/' + shlex.quote(python[2:]) + " -"
    try:
        result = subprocess.run(
            ["ssh", "-T", "-i", str(identity), "-o", "IdentitiesOnly=yes",
             "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
             "-o", "HostKeyAlias=" + host_key_alias,
             "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=5",
             "-o", "ServerAliveCountMax=2", "llm@" + host, command],
            input=program, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{name}: Mac이 제한 시간 안에 응답하지 않았습니다.") from None
    if SESSION_NOTICE in result.stdout:
        raise MacInSession(f"{name}: Neural Desk 세션이 사용 중입니다. 세션이 끝난 뒤 다시 시도하세요.")
    try:
        return name, json.loads(result.stdout)
    except ValueError:
        raise RuntimeError(f"{name}: Mac 응답을 확인하지 못했습니다: {result.stderr.strip()[:300]}") from None


def shutdown_host(host: str) -> dict:
    """Stop only recognized project services and verify their processes and ports closed."""
    try:
        name, report = _run_on_mac(host, REMOTE_PROGRAM, 40)
    except MacInSession:
        # 세션이 시작될 때 이 프로젝트의 서버를 이미 끝냈으므로 할 일이 없다.
        return {"host": host, "name": MANAGED_HOSTS[host][0], "ok": True, "session": True}
    if not report.get("ok"):
        raise RuntimeError(f"{name}: 종료되지 않은 프로세스 또는 포트가 있습니다: {report}")
    return {"host": host, "name": name, **report}


def stop_servers(hosts) -> tuple[list[dict], list[str]]:
    """여러 Mac의 서버를 동시에 종료하고 성공 보고와 실패 이유를 나눠 돌려준다."""
    reports, errors = [], []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(shutdown_host, host): host for host in hosts}
        for future in as_completed(futures):
            try:
                reports.append(future.result())
            except Exception as exc:
                errors.append(f"{futures[future]}: {exc}")
                logger.error("Remote shutdown failed: %s", errors[-1])
    return reports, errors


def start_host(host: str, services: list[str]) -> dict:
    """꺼져 있는 프로젝트 서버만 켜고 포트가 열릴 때까지 기다린다."""
    program = START_TOOLS + "\nprint(json.dumps(start(%r, %r, %d)))\n" % (
        list(services), JUDGE_RUN, START_WAIT_SECONDS)
    name, report = _run_on_mac(host, program, START_WAIT_SECONDS + 40)
    if "source" in report["failed"]:
        raise RuntimeError(f"{name}: 공유 폴더가 연결되지 않아 서버 소스를 찾을 수 없습니다.")
    if not report["ok"]:
        labels = {"ollama": "Ollama", "api": "추론 API", "judge": "판단 서버"}
        details = ", ".join(f"{labels[key]}({value})" for key, value in report["failed"].items())
        raise RuntimeError(f"{name}: 켜지 못한 서버가 있습니다: {details}")
    return {"host": host, "name": name, **report}


def required_services(settings) -> dict[str, list[str]]:
    """현재 역할 설정에 필요한 서버를 관리 대상 Mac별로 정리한다."""
    needed: dict[str, list[str]] = {}
    for role, services in (("llm", ("ollama", "api")), ("stt", ("ollama", "api")), ("judge", ("judge",))):
        host = urlsplit(getattr(settings, role).url).hostname
        if host not in MANAGED_HOSTS or (role == "judge" and not settings.judge_enabled):
            continue
        rows = needed.setdefault(host, [])
        rows.extend(service for service in services if service not in rows)
    return needed


def start_servers(settings) -> dict[str, str]:
    """필요한 Mac 서버를 동시에 켜고, 실패한 컴퓨터의 주소와 이유를 돌려준다."""
    needed = required_services(settings)
    if not needed:
        return {}
    failures = {}
    with ThreadPoolExecutor(max_workers=len(needed)) as pool:
        futures = {host: pool.submit(start_host, host, services) for host, services in needed.items()}
        for host, future in futures.items():
            try:
                future.result()
            except Exception as exc:
                failures[host] = str(exc)
    return failures


def endpoint_hosts(settings) -> set[str]:
    """Return configured remote hosts, including the judge even when it is disabled."""
    hosts = set()
    for role in ("llm", "judge", "stt"):
        endpoint = getattr(settings, role)
        if endpoint.url != "local":
            host = urlsplit(endpoint.url).hostname
            if host:
                hosts.add(host)
    return hosts
