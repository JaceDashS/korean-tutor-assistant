"""Desktop color themes, independent user preference and shared application icon."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from PySide6.QtGui import QColor, QIcon, QPalette

from ..workspace import user_directory

THEMES = {"light": "라이트", "dark": "다크"}
ASSETS = Path(__file__).resolve().parent / "assets"


def load_theme() -> str:
    """Read appearance only; absent or invalid preferences fall back to light."""
    try:
        theme = json.loads((user_directory() / "appearance.private.json").read_text(encoding="utf-8"))["theme"]
        return theme if theme in THEMES else "light"
    except (OSError, ValueError, KeyError, TypeError):
        logging.getLogger(__name__).debug("Using default appearance", exc_info=True)
        return "light"


def save_theme(theme: str) -> None:
    """Atomically save appearance without touching pipeline settings or tokens."""
    if theme not in THEMES:
        raise ValueError("알 수 없는 테마입니다.")
    target = user_directory() / "appearance.private.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".partial")
    temporary.write_text(json.dumps({"theme": theme}), encoding="utf-8")
    temporary.replace(target)


def app_icon() -> QIcon:
    """Return the multiresolution icon shared by desktop windows and the EXE."""
    return QIcon(str(ASSETS / "app.ico"))


def apply_theme(app, window, theme: str) -> None:
    """Apply an explicit Fusion palette and control stylesheet without model work."""
    if theme not in THEMES:
        raise ValueError("알 수 없는 테마입니다.")
    dark = theme == "dark"
    bg, surface, text, muted, border, button, hover, selected, accent, disabled = (
        ("#111c2c", "#1b2a3e", "#e8eef6", "#a9b8cb", "#40536c", "#25384f", "#324d69", "#284f60", "#63ddc5", "#8292a6")
        if dark else
        ("#f4f7fb", "#ffffff", "#243247", "#63748b", "#cbd6e6", "#f5f8fc", "#e5eefc", "#dceaff", "#174eaa", "#69788c")
    )
    palette = QPalette()
    for role, color in ((QPalette.Window, bg), (QPalette.WindowText, text),
                        (QPalette.Base, surface), (QPalette.AlternateBase, bg),
                        (QPalette.Text, text), (QPalette.Button, button),
                        (QPalette.ButtonText, text), (QPalette.Highlight, "#245dcc"),
                        (QPalette.HighlightedText, "#ffffff"),
                        (QPalette.ToolTipBase, surface), (QPalette.ToolTipText, text),
                        (QPalette.PlaceholderText, muted)):
        palette.setColor(role, QColor(color))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(disabled))
    app.setStyle("Fusion")
    app.setPalette(palette)
    window.setStyleSheet(f"""
        QWidget {{ font-family: 'Malgun Gothic'; font-size: 13px; color: {text}; }}
        QLabel#muted {{ color: {muted}; }}
        QLabel#title {{ font-size: 25px; font-weight: 700; }}
        QTabWidget::pane {{ border: 0; background: {bg}; }}
        QTabBar::tab {{ padding: 11px 22px; background: {button}; margin-right: 4px; border-radius: 6px; }}
        QTabBar::tab:selected {{ background: {selected}; color: {accent}; font-weight: 600; }}
        QGroupBox {{ background: {surface}; border: 1px solid {border}; border-radius: 10px; margin-top: 16px; padding: 18px 14px 12px; }}
        QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 5px; font-weight: 600; }}
        QPushButton {{ padding: 9px 13px; border: 1px solid {border}; border-radius: 6px; background: {button}; }}
        QPushButton:hover {{ background: {hover}; }}
        QPushButton#primary {{ background: #245dcc; color: white; border: 0; font-weight: 600; }}
        QPushButton:disabled {{ background: {bg}; color: {disabled}; }}
        QComboBox, QLineEdit {{ min-height: 29px; border: 1px solid {border}; border-radius: 5px; padding: 3px 7px; background: {surface}; }}
        QComboBox QAbstractItemView {{ background: {surface}; color: {text}; selection-background-color: #245dcc; selection-color: white; }}
        QListWidget {{ background: {surface}; border: 1px solid {border}; }}
        QProgressBar {{ border: 1px solid {border}; border-radius: 5px; min-height: 24px; text-align: center; }}
        QProgressBar::chunk {{ background: #21866f; border-radius: 4px; }}
    """)
    window.theme = theme
