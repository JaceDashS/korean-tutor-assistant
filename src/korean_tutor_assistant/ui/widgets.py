"""여러 화면이 함께 쓰는 작은 부품."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


def label(text: str = "", name: str = "") -> QLabel:
    """줄바꿈되는 글. ``name``은 테마가 정한 글자 모양의 이름이다."""
    result = QLabel(text)
    result.setWordWrap(True)
    result.setObjectName(name)
    return result


def card(title: str = "") -> tuple[QFrame, QVBoxLayout, QHBoxLayout]:
    """제목이 안에 있는 상자. 상자, 내용 배치, 제목 줄 배치를 돌려준다."""
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)
    header = QHBoxLayout()
    if title:
        heading = QLabel(title)
        heading.setObjectName("cardTitle")
        header.addWidget(heading)
        header.addStretch(1)
        layout.addLayout(header)
    return frame, layout, header


def set_mark(widget: QWidget, name: str, value: object) -> None:
    """테마가 읽는 표시를 바꾸고 바로 다시 그린다."""
    widget.setProperty(name, value)
    for target in (widget, *widget.findChildren(QWidget)):
        target.style().unpolish(target)
        target.style().polish(target)
