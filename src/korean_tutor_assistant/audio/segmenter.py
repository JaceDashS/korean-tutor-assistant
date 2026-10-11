"""연속 음성을 발화 단위로 끊는 에너지 기반 분할기.

앱 PC에는 STT 모델이 없으므로 새 의존성 없이 numpy만으로 음성 구간을
찾는다. 헤드폰 사용을 전제하므로 채널마다 독립적으로 판정한다.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

SAMPLE_RATE = 16_000
FRAME_SAMPLES = 480                # 30ms
MIN_THRESHOLD = 0.006              # 거의 무음인 장치에서도 잡음이 발화로 잡히지 않는 하한
NOISE_RATIO = 3.0                  # 소음 바닥 대비 음성 판정 배율
START_FRAMES = 3                   # 90ms 연속 음성이면 발화 시작
END_SILENCE_SEC = 0.6              # 이만큼 조용하면 발화 종료
CALIBRATION_SEC = 0.5              # 시작 직후에는 소음 바닥만 학습한다
PRE_ROLL_SEC = 0.2                 # 시작 직전 소리도 붙여 첫 음절 손실을 막는다
MIN_UTTERANCE_SEC = 0.4            # 이보다 짧으면 버린다
MAX_UTTERANCE_SEC = 15.0           # 끝없이 이어지는 소리는 강제로 끊는다
PARTIAL_INTERVAL_SEC = 0.8
PARTIAL_WINDOW_SEC = 6.0           # 부분 전사는 최근 구간만 보낸다


@dataclass(frozen=True)
class Segment:
    """전사할 오디오 구간. ``final``이 거짓이면 진행 중인 발화의 미리보기다."""

    audio: np.ndarray
    final: bool
    utterance_id: int


class UtteranceSegmenter:
    """16kHz mono float32 블록을 받아 발화 구간을 돌려준다."""

    def __init__(self, *, sample_rate: int = SAMPLE_RATE, partials: bool = True) -> None:
        self.sample_rate = sample_rate
        self.partials = partials
        self._frame = FRAME_SAMPLES * sample_rate // SAMPLE_RATE
        self._pending = np.zeros(0, dtype=np.float32)
        self._pre_roll: deque[np.ndarray] = deque(
            maxlen=max(1, round(PRE_ROLL_SEC * sample_rate / self._frame))
        )
        self._noise_floor = MIN_THRESHOLD / NOISE_RATIO
        self._voiced_run = 0
        self._silent_run = 0
        self._speech: list[np.ndarray] | None = None
        self._speech_frames = 0
        self._since_partial = 0
        self._utterance_id = 0
        self._calibration_frames = round(CALIBRATION_SEC * sample_rate / self._frame)

    @property
    def in_speech(self) -> bool:
        return self._speech is not None

    @property
    def threshold(self) -> float:
        return max(MIN_THRESHOLD, self._noise_floor * NOISE_RATIO)

    def feed(self, samples: np.ndarray) -> list[Segment]:
        """블록을 추가하고 이번 블록으로 확정되거나 갱신된 구간을 반환한다."""
        block = np.asarray(samples, dtype=np.float32).reshape(-1)
        if block.size:
            block = np.nan_to_num(block, nan=0.0, posinf=1.0, neginf=-1.0)
        self._pending = np.concatenate((self._pending, block))
        segments: list[Segment] = []
        while self._pending.size >= self._frame:
            frame = self._pending[:self._frame]
            self._pending = self._pending[self._frame:]
            segment = self._step(frame)
            if segment is not None:
                segments.append(segment)
        return segments

    def flush(self) -> list[Segment]:
        """캡처를 멈출 때 진행 중이던 발화를 마무리한다."""
        if self._speech is None:
            return []
        if self._pending.size:
            self._speech.append(self._pending)
            self._speech_frames += 1
            self._pending = np.zeros(0, dtype=np.float32)
        segment = self._finish()
        return [segment] if segment is not None else []

    def _step(self, frame: np.ndarray) -> Segment | None:
        rms = float(np.sqrt(np.mean(np.square(frame))))
        voiced = rms >= self.threshold

        if self._calibration_frames > 0:
            self._calibration_frames -= 1
            self._noise_floor += (rms - self._noise_floor) * 0.3
            self._pre_roll.append(frame)
            return None

        if self._speech is None:
            # 발화 밖에서만 소음 바닥을 갱신한다. 내려갈 때는 빠르게, 올라갈 때는 천천히.
            rate = 0.2 if rms < self._noise_floor else 0.02
            self._noise_floor += (rms - self._noise_floor) * rate
            self._pre_roll.append(frame)
            self._voiced_run = self._voiced_run + 1 if voiced else 0
            if self._voiced_run >= START_FRAMES:
                self._utterance_id += 1
                self._speech = list(self._pre_roll)
                self._speech_frames = len(self._speech)
                self._pre_roll.clear()
                self._silent_run = 0
                self._since_partial = 0
            return None

        self._speech.append(frame)
        self._speech_frames += 1
        self._silent_run = 0 if voiced else self._silent_run + 1
        frame_sec = self._frame / self.sample_rate
        if self._silent_run * frame_sec >= END_SILENCE_SEC:
            return self._finish(trim_frames=self._silent_run)
        if self._speech_frames * frame_sec >= MAX_UTTERANCE_SEC:
            return self._finish()

        self._since_partial += 1
        if self.partials and self._since_partial * frame_sec >= PARTIAL_INTERVAL_SEC:
            self._since_partial = 0
            window = int(PARTIAL_WINDOW_SEC / frame_sec)
            return Segment(np.concatenate(self._speech[-window:]), False, self._utterance_id)
        return None

    def _finish(self, trim_frames: int = 0) -> Segment | None:
        frames = self._speech or []
        # 꼬리 무음은 대부분 잘라내되 끝소리가 잘리지 않게 조금 남긴다.
        keep_tail = max(0, trim_frames - START_FRAMES)
        if keep_tail:
            frames = frames[:-keep_tail]
        self._speech = None
        self._speech_frames = 0
        self._silent_run = 0
        self._voiced_run = 0
        if not frames:
            return None
        audio = np.concatenate(frames)
        if audio.size < MIN_UTTERANCE_SEC * self.sample_rate:
            return None
        return Segment(audio, True, self._utterance_id)
