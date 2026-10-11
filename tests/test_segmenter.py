from __future__ import annotations

import unittest

import numpy as np

from src.korean_tutor_assistant.audio.segmenter import (
    MAX_UTTERANCE_SEC,
    PARTIAL_WINDOW_SEC,
    SAMPLE_RATE,
    UtteranceSegmenter,
)


def _noise(seconds: float, level: float = 0.001, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return (rng.standard_normal(int(seconds * SAMPLE_RATE)) * level).astype(np.float32)


def _voice(seconds: float, level: float = 0.1) -> np.ndarray:
    t = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    return (np.sin(2 * np.pi * 220 * t) * level).astype(np.float32)


def _feed(segmenter: UtteranceSegmenter, audio: np.ndarray, block: int = 2048):
    out = []
    for start in range(0, audio.size, block):
        out.extend(segmenter.feed(audio[start:start + block]))
    return out


class SegmenterTests(unittest.TestCase):
    def test_one_utterance_between_silences(self) -> None:
        segmenter = UtteranceSegmenter(partials=False)
        audio = np.concatenate((_noise(1.0), _voice(1.2), _noise(1.5, seed=1)))

        segments = _feed(segmenter, audio)

        self.assertEqual(len(segments), 1)
        self.assertTrue(segments[0].final)
        seconds = segments[0].audio.size / SAMPLE_RATE
        self.assertGreater(seconds, 1.2)
        self.assertLess(seconds, 1.7)

    def test_short_blip_is_dropped(self) -> None:
        segmenter = UtteranceSegmenter(partials=False)
        audio = np.concatenate((_noise(1.0), _voice(0.15), _noise(1.5, seed=1)))

        self.assertEqual(_feed(segmenter, audio), [])

    def test_long_sound_is_cut_at_maximum(self) -> None:
        segmenter = UtteranceSegmenter(partials=False)
        audio = np.concatenate((_noise(0.5), _voice(MAX_UTTERANCE_SEC + 3)))

        segments = _feed(segmenter, audio)

        self.assertEqual(len(segments), 1)
        self.assertLessEqual(segments[0].audio.size, MAX_UTTERANCE_SEC * SAMPLE_RATE + 2048)
        self.assertTrue(segmenter.in_speech)

    def test_partials_use_recent_window_and_share_utterance_id(self) -> None:
        segmenter = UtteranceSegmenter()
        audio = np.concatenate((_noise(0.5), _voice(8.0), _noise(1.5, seed=1)))

        segments = _feed(segmenter, audio)
        partials = [item for item in segments if not item.final]
        finals = [item for item in segments if item.final]

        self.assertGreater(len(partials), 3)
        self.assertEqual(len(finals), 1)
        self.assertTrue(all(item.audio.size <= PARTIAL_WINDOW_SEC * SAMPLE_RATE + 480
                            for item in partials))
        self.assertEqual({item.utterance_id for item in segments}, {finals[0].utterance_id})

    def test_flush_finishes_open_utterance(self) -> None:
        segmenter = UtteranceSegmenter(partials=False)
        _feed(segmenter, np.concatenate((_noise(0.5), _voice(1.0))))

        segments = segmenter.flush()

        self.assertEqual(len(segments), 1)
        self.assertTrue(segments[0].final)
        self.assertFalse(segmenter.in_speech)

    def test_steady_background_noise_raises_threshold(self) -> None:
        segmenter = UtteranceSegmenter(partials=False)
        # 배경 소음이 하한보다 커도 시간이 지나면 발화로 오인하지 않는다.
        segments = _feed(segmenter, _noise(5.0, level=0.01))

        self.assertEqual(segments, [])


if __name__ == "__main__":
    unittest.main()
