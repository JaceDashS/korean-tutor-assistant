from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, QRect, QSize

from src.korean_tutor_assistant.ui.overlay import _resized_geometry, _size_for_dpi


class OverlayGeometryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.start = QRect(100, 200, 520, 240)
        self.minimum = QSize(360, 160)

    def test_right_edge_follows_pointer(self) -> None:
        result = _resized_geometry(self.start, "right", QPoint(80, 0), self.minimum)

        self.assertEqual(result, QRect(100, 200, 600, 240))

    def test_left_edge_keeps_opposite_edge_fixed(self) -> None:
        result = _resized_geometry(self.start, "left", QPoint(80, 0), self.minimum)

        self.assertEqual(result, QRect(180, 200, 440, 240))

    def test_corner_resize_respects_minimum_size(self) -> None:
        result = _resized_geometry(self.start, "top-left", QPoint(500, 200), self.minimum)

        self.assertEqual(result, QRect(260, 280, 360, 160))

    def test_resize_respects_maximum_size(self) -> None:
        result = _resized_geometry(self.start, "bottom-right", QPoint(1000, 1000))

        self.assertEqual(result, QRect(100, 200, 760, 800))

    def test_dpi_change_preserves_physical_size(self) -> None:
        result = _size_for_dpi(QSize(520, 240), 1.25, 1.5)

        self.assertEqual(result, QSize(433, 200))


if __name__ == "__main__":
    unittest.main()
