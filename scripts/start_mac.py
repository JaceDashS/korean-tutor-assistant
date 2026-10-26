"""Start project-owned Mac processes using credentials from a private config."""
import json
import os
import socket
import subprocess
import sys
import signal
import time
from pathlib import Path


def main():
    """Initialize a private token and start the authenticated inference service."""
    project = Path(__file__).resolve().parents[1]
    runtime = Path.home() / "Library/Application Support/korean-tutor-assistant"
    config = json.loads(Path(sys.argv[1]).read_text())
    name = socket.gethostname().split(".")[0]
    token_path = runtime / "api-token"
    token_path.touch(mode=0o600, exist_ok=True)
    token_path.chmod(0o600)
    token_path.write_text(config["servers"][name]["token"])
    pid_path = runtime / "api.pid"
    if pid_path.exists():
        old_pid = int(pid_path.read_text())
        old = subprocess.run(["/bin/ps", "-p", str(old_pid), "-o", "command="],
                             capture_output=True, text=True)
        if old.returncode == 0:
            if "korean_tutor_assistant.inference.server" not in old.stdout:
                raise RuntimeError("PID belongs to a different process; refusing restart")
            os.kill(old_pid, signal.SIGTERM)
            time.sleep(1)
    with (runtime / "logs/api.log").open("ab") as log:
        process = subprocess.Popen(["/bin/bash", str(project / "scripts/run_mac.sh"), "api"],
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   start_new_session=True)
    pid_path.write_text(str(process.pid))
    print("Started project API", process.pid)


if __name__ == "__main__":
    main()
