"""Generate the navy and teal han speech bubble SVG and Windows PNG based ICO."""
from pathlib import Path
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath
from PySide6.QtSvg import QSvgGenerator

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    """Render font outlines once and create reproducible resolution variants."""
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    target = ROOT / "src/korean_tutor_assistant/ui/assets"
    target.mkdir(parents=True, exist_ok=True)
    glyph = QPainterPath()
    font = QFont("Malgun Gothic")
    font.setPixelSize(278)
    font.setBold(True)
    glyph.addText(0, 0, font, "한")
    bounds = glyph.boundingRect()
    glyph.translate(256 - bounds.center().x(), 236 - bounds.center().y())
    bubble = QPainterPath()
    bubble.addRoundedRect(QRectF(88, 82, 336, 300), 65, 65)
    tail = QPainterPath()
    tail.moveTo(150, 348)
    tail.lineTo(137, 432)
    tail.lineTo(239, 367)
    tail.closeSubpath()
    bubble = bubble.united(tail)

    def draw(device):
        painter = QPainter(device)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#142438"))
        painter.drawRoundedRect(QRectF(8, 8, 496, 496), 112, 112)
        painter.fillPath(bubble, QColor("#63ddc5"))
        painter.fillPath(glyph, QColor("#142438"))
        painter.end()

    svg = QSvgGenerator()
    svg.setFileName(str(target / "app.svg"))
    svg.setViewBox(QRect(0, 0, 512, 512))
    from PySide6.QtCore import QSize
    svg.setSize(QSize(512, 512))
    draw(svg)
    vector = target / "app.svg"
    vector.write_text("\n".join(line.rstrip() for line in vector.read_text(encoding="utf-8").splitlines()) + "\n", encoding="utf-8")
    image = QImage(512, 512, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    draw(image)
    image.save(str(target / "app.png"))
    entries, payloads = [], []
    sizes = (16, 24, 32, 48, 64, 128, 256)
    offset = 6 + 16 * len(sizes)
    for size in sizes:
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        image.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(buffer, "PNG")
        payload = bytes(data)
        entries.append(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(payload), offset))
        payloads.append(payload)
        offset += len(payload)
    (target / "app.ico").write_bytes(struct.pack("<HHH", 0, 1, len(sizes)) + b"".join(entries + payloads))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
