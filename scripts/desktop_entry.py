"""Windows desktop entry point with a visible startup error instead of a hidden traceback."""
from __future__ import annotations

import sys


def main() -> int:
    """Run the app and show startup failures in a dialog for windowed builds."""
    try:
        from korean_tutor_assistant.app import main as run
        return run()
    except Exception as exc:
        from PySide6.QtWidgets import QApplication, QMessageBox
        application = QApplication.instance() or QApplication(sys.argv[:1])
        QMessageBox.critical(None, "한국어 튜터 도우미", f"앱을 시작하지 못했습니다.\n{type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
