"""Stop configured Mac model services over the user's verified SSH connections."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import subprocess
from urllib.parse import urlsplit

from ..config import LLM_MAIN_HOST, LLM_NODE_HOST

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


def shutdown_host(host: str) -> dict:
    """Stop only recognized project services and verify their processes and ports closed."""
    if host not in MANAGED_HOSTS:
        raise ValueError("종료 관리가 설정되지 않은 서버입니다: " + host)
    name, key, host_key_alias = MANAGED_HOSTS[host]
    identity = Path.home() / ".ssh" / key
    if not identity.is_file():
        raise RuntimeError(f"{name}: SSH 키를 찾을 수 없습니다.")
    python = '~/Library/Application Support/korean-tutor-assistant/venv/bin/python'
    command = '"$HOME"/' + shlex.quote(python[2:]) + " -"
    result = subprocess.run(
        ["ssh", "-T", "-i", str(identity), "-o", "IdentitiesOnly=yes",
         "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
         "-o", "HostKeyAlias=" + host_key_alias,
         "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=5",
         "-o", "ServerAliveCountMax=2", "llm@" + host, command],
        input=REMOTE_PROGRAM, capture_output=True, text=True, timeout=40,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    try:
        report = json.loads(result.stdout)
    except ValueError:
        raise RuntimeError(f"{name}: 원격 종료 확인 실패: {result.stderr.strip()[:300]}") from None
    if result.returncode or not report.get("ok"):
        raise RuntimeError(f"{name}: 종료되지 않은 프로세스 또는 포트가 있습니다: {report}")
    return {"host": host, "name": name, **report}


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
