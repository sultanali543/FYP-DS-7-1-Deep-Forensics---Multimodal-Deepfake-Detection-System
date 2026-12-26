"""Draw the spectrogram of the exact 16 kHz audio that the model scored.

It is a picture of the sound (time, frequency, loudness), not a model output:
it does not show why a score was given.
"""
import base64

import cv2
import numpy as np
from scipy.fft import rfft

from .features import FFT_SIZE, FRAME_SIZE, HOP_SIZE, SAMPLE_RATE

RANGE_DB = 80  # quieter than this below the loudest point is drawn black
LEFT, TOP, WIDTH, HEIGHT = 74, 14, 640, 320
IMAGE_SIZE = (TOP + HEIGHT + 58, LEFT + WIDTH + 26)


def spectrogram_db(samples):
    """Return dB below the loudest point, shaped (frequency bins, time frames)."""
    signal = np.pad(samples.astype(np.float32, copy=False), FRAME_SIZE // 2)
    frames = np.lib.stride_tricks.sliding_window_view(signal, FRAME_SIZE)[::HOP_SIZE]
    power = np.square(np.abs(rfft(frames * np.hanning(FRAME_SIZE).astype(np.float32), n=FFT_SIZE, axis=1))).T
    peak = float(power.max())
    if not np.isfinite(peak) or peak <= 0:
        raise ValueError("Silent audio has no spectrogram.")
    # Average power, not dB, when several time frames share one pixel column.
    power = cv2.resize(power.astype(np.float32) / peak, (min(WIDTH, power.shape[1]), power.shape[0]),
                       interpolation=cv2.INTER_AREA)
    return 10 * np.log10(np.maximum(power, 10 ** (-RANGE_DB / 10)))


def draw_spectrogram(samples):
    levels = np.clip(1 + spectrogram_db(samples) / RANGE_DB, 0, 1)
    plot = cv2.resize((levels[::-1] * 255).astype(np.uint8), (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR)
    image = np.full((*IMAGE_SIZE, 3), (37, 21, 9), np.uint8)
    image[TOP:TOP + HEIGHT, LEFT:LEFT + WIDTH] = cv2.applyColorMap(plot, cv2.COLORMAP_INFERNO)

    def text(value, x, y):
        cv2.putText(image, value, (int(x), int(y)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (225, 225, 225), 1, cv2.LINE_AA)

    for kilohertz in range(0, SAMPLE_RATE // 2000 + 1, 2):
        y = TOP + HEIGHT - round(kilohertz * 2000 / SAMPLE_RATE * HEIGHT)
        cv2.line(image, (LEFT - 6, y), (LEFT - 1, y), (225, 225, 225), 1)
        text(f"{kilohertz} kHz", 8, y + 6)
    duration = len(samples) / SAMPLE_RATE
    step = next(value for value in (0.1, 0.2, 0.5, 1, 2, 5, 10) if duration / value <= 7)
    for tick in np.arange(0, duration + 1e-6, step):
        x = LEFT + round(tick / duration * WIDTH)
        cv2.line(image, (x, TOP + HEIGHT), (x, TOP + HEIGHT + 5), (225, 225, 225), 1)
        text(f"{tick:g}s", x - 8, TOP + HEIGHT + 24)
    text("Time (seconds)", LEFT + WIDTH / 2 - 62, TOP + HEIGHT + 48)
    return image


def spectrogram_url(samples):
    ok, encoded = cv2.imencode(".jpg", draw_spectrogram(samples), [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not ok:
        raise ValueError("The spectrogram image could not be encoded.")
    return "data:image/jpeg;base64," + base64.b64encode(encoded).decode("ascii")
