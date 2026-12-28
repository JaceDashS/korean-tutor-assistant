"""Desktop color themes, independent user preference and shared application icon."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from PySide6.QtGui import QColor, QIcon, QPalette

from ..workspace import user_directory

THEMES = {"light": "라이트", "dark": "다크"}
ASSETS = Path(__file__).resolve().parent / "assets"
COLORS = {
    "light": {
        "bg": "#f3f6fb", "surface": "#ffffff", "raised": "#f5f8fc", "text": "#1f2d42", "muted": "#5b6b82",
        "border": "#d5deeb", "hover": "#e8effb", "selected": "#dceaff", "accent": "#174eaa",
        "primary": "#245dcc", "primary_hover": "#1d4eb0", "disabled": "#69788c",
        "good": "#1a7359", "warn": "#8a5a00", "bad": "#b3261e",
        "good_bg": "#e0f4ec", "warn_bg": "#fdf1d8", "bad_bg": "#fdeaea",
    },
    "dark": {
        "bg": "#111c2c", "surface": "#1b2a3e", "raised": "#25384f", "text": "#e8eef6", "muted": "#a9b8cb",
        "border": "#3a4d66", "hover": "#2c425c", "selected": "#284f60", "accent": "#63ddc5",
        "primary": "#2f6be0", "primary_hover": "#4079ea", "disabled": "#8292a6",
        "good": "#6fdcb8", "warn": "#f0c674", "bad": "#ff9d97",
        "good_bg": "#1d4640", "warn_bg": "#463c25", "bad_bg": "#4b2c33",
    },
}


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
    c = COLORS[theme]
    palette = QPalette()
    for role, color in ((QPalette.Window, "bg"), (QPalette.WindowText, "text"),
                        (QPalette.Base, "surface"), (QPalette.AlternateBase, "bg"),
                        (QPalette.Text, "text"), (QPalette.Button, "raised"),
                        (QPalette.ButtonText, "text"), (QPalette.Highlight, "primary"),
                        (QPalette.ToolTipBase, "surface"), (QPalette.ToolTipText, "text"),
                        (QPalette.PlaceholderText, "muted")):
        palette.setColor(role, QColor(c[color]))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(c["disabled"]))
    app.setStyle("Fusion")
    app.setPalette(palette)
    window.setStyleSheet(_stylesheet(theme))
    window.theme = theme


def _stylesheet(theme: str) -> str:
    c = COLORS[theme]
    assets = ASSETS.as_posix()
    return f"""
        QWidget {{ font-family: 'Malgun Gothic'; font-size: 13px; color: {c['text']}; }}
        QWidget:disabled {{ color: {c['disabled']}; }}
        QLabel, QCheckBox {{ background: transparent; }}
        QLabel#title {{ font-size: 19px; font-weight: 700; }}
        QLabel#cardTitle {{ font-size: 14px; font-weight: 700; }}
        QLabel#muted, QLabel#small {{ color: {c['muted']}; }}
        QLabel#small {{ font-size: 12px; }}
        QLabel#quote {{ font-size: 15px; font-weight: 600; }}
        QLabel#answer {{ font-size: 15px; }}
        QLabel#clock {{ font-size: 28px; font-weight: 700; color: {c['accent']}; }}
        QLabel#clock:disabled {{ color: {c['muted']}; }}
        QLabel#badge {{ font-weight: 700; color: {c['accent']}; }}

        QLabel#pill, QLabel#state {{ font-size: 12px; font-weight: 600; color: {c['muted']}; }}
        QLabel#pill {{ padding: 5px 12px; border-radius: 13px; background: {c['raised']}; border: 1px solid {c['border']}; }}
        QLabel#pill[tone="good"], QLabel#state[tone="good"] {{ color: {c['good']}; }}
        QLabel#pill[tone="warn"], QLabel#state[tone="warn"] {{ color: {c['warn']}; }}
        QLabel#pill[tone="bad"], QLabel#state[tone="bad"] {{ color: {c['bad']}; }}
        QLabel#pill[tone="good"] {{ background: {c['good_bg']}; border-color: {c['good_bg']}; }}
        QLabel#pill[tone="warn"] {{ background: {c['warn_bg']}; border-color: {c['warn_bg']}; }}
        QLabel#pill[tone="bad"] {{ background: {c['bad_bg']}; border-color: {c['bad_bg']}; }}
        QLabel#problem {{ padding: 10px 14px; border-radius: 8px; color: {c['bad']}; background: {c['bad_bg']}; }}
        QFrame#notice {{ border-radius: 8px; background: {c['warn_bg']}; }}

        QFrame#card {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 10px; }}
        QFrame#choice {{ background: {c['raised']}; border: 1px solid {c['border']}; border-radius: 8px; }}
        QFrame#choice:hover:enabled, QFrame#choice:focus {{ background: {c['hover']}; border-color: {c['accent']}; }}
        QFrame#choice[chosen="true"] {{ background: {c['selected']}; border-color: {c['accent']}; }}
        QFrame#choice[chosen="true"] QLabel {{ color: {c['text']}; font-weight: 600; }}
        QScrollArea, QScrollArea > QWidget > QWidget#page {{ background: transparent; border: 0; }}

        QTabWidget::pane {{ border: 0; }}
        QTabBar {{ qproperty-drawBase: 0; }}
        QTabBar::tab {{ padding: 9px 18px; margin-right: 4px; border-radius: 7px; color: {c['muted']}; }}
        QTabBar::tab:hover {{ background: {c['hover']}; }}
        QTabBar::tab:selected {{ background: {c['selected']}; color: {c['accent']}; font-weight: 600; }}

        QPushButton {{ padding: 8px 14px; border: 1px solid {c['border']}; border-radius: 7px; background: {c['raised']}; }}
        QPushButton:hover {{ background: {c['hover']}; }}
        QPushButton:focus {{ border-color: {c['accent']}; }}
        QPushButton:checked {{ background: {c['selected']}; color: {c['accent']}; }}
        QPushButton:disabled {{ background: {c['bg']}; color: {c['disabled']}; }}
        QPushButton#primary {{ background: {c['primary']}; color: white; border-color: {c['primary']}; font-weight: 600; }}
        QPushButton#primary:hover {{ background: {c['primary_hover']}; }}
        QPushButton#primary:disabled {{ background: {c['raised']}; color: {c['disabled']}; border-color: {c['border']}; }}
        QPushButton#link {{ border: 0; background: transparent; color: {c['accent']}; text-align: left; padding: 4px 0; }}
        QPushButton#link:hover {{ text-decoration: underline; }}

        QComboBox, QLineEdit {{ min-height: 20px; border: 1px solid {c['border']}; border-radius: 7px; padding: 6px 10px; background: {c['surface']}; }}
        QComboBox:focus, QLineEdit:focus {{ border-color: {c['accent']}; }}
        QComboBox:disabled, QLineEdit:disabled {{ background: {c['bg']}; }}
        QComboBox::drop-down {{ border: 0; width: 28px; }}
        QComboBox::down-arrow {{ image: url("{assets}/chevron-{theme}.png"); width: 12px; height: 12px; }}
        QComboBox QLineEdit {{ border: 0; padding: 0; min-height: 0; }}
        QComboBox QAbstractItemView {{ background: {c['surface']}; border: 1px solid {c['border']}; selection-background-color: {c['selected']}; selection-color: {c['accent']}; }}

        QCheckBox {{ spacing: 8px; }}
        QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {c['muted']}; border-radius: 4px; background: {c['surface']}; }}
        QCheckBox::indicator:checked {{ border-color: {c['primary']}; background: {c['primary']}; image: url("{assets}/check.png"); }}
        QCheckBox::indicator:disabled {{ border-color: {c['border']}; }}

        QListWidget {{ background: transparent; border: 0; outline: 0; }}
        QListWidget::item {{ padding: 7px 9px; border-radius: 6px; }}
        QListWidget#examples::item:hover, QListWidget#transcript::item:hover {{ background: {c['hover']}; }}
        QListWidget::item:selected {{ background: {c['selected']}; color: {c['accent']}; }}

        QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {c['border']}; }}
        QSlider::sub-page:horizontal {{ border-radius: 2px; background: {c['primary']}; }}
        QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; background: {c['primary']}; border: 1px solid {c['surface']}; }}
        QProgressBar {{ border: 1px solid {c['border']}; border-radius: 7px; min-height: 24px; text-align: center; background: {c['bg']}; }}
        QProgressBar::chunk {{ background: #21866f; border-radius: 6px; }}
        QSplitter::handle {{ background: transparent; }}
        QScrollBar:vertical {{ width: 10px; background: transparent; margin: 0; }}
        QScrollBar::handle:vertical {{ min-height: 32px; border-radius: 4px; margin: 1px; background: {c['border']}; }}
        QScrollBar::handle:vertical:hover {{ background: {c['muted']}; }}
        QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: transparent; }}
    """
