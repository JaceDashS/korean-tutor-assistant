"""Generate the app icon and the small arrow and check images of the desktop theme."""
from pathlib import Path
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath, QPen
from PySide6.QtSvg import QSvgGenerator

ROOT = Path(__file__).resolve().parents[1]


def write_control_images(target: Path) -> None:
    """Draw the combo box arrow for each theme and the check mark at two resolutions."""
    shapes = {"chevron-light": ("#5b6b82", [(2.5, 4.5), (6, 8), (9.5, 4.5)]),
              "chevron-dark": ("#a9b8cb", [(2.5, 4.5), (6, 8), (9.5, 4.5)]),
              "check": ("#ffffff", [(2.5, 6.2), (5, 8.7), (9.5, 3.6)])}
    for name, (color, points) in shapes.items():
        for scale, suffix in ((1, ""), (2, "@2x")):
            image = QImage(12 * scale, 12 * scale, QImage.Format_ARGB32)
            image.fill(Qt.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(scale, scale)
            painter.setPen(QPen(QColor(color), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPolyline([QPointF(*point) for point in points])
            painter.end()
            image.save(str(target / f"{name}{suffix}.png"))


def main() -> int:
    """Render font outlines once and create reproducible resolution variants."""
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    target = ROOT / "src/korean_tutor_assistant/ui/assets"
    target.mkdir(parents=True, exist_ok=True)
    write_control_images(target)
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
