"""Adapt the authors' pinned SimpsonEF models to the studio's video API."""

import math
from pathlib import Path
import sys

import cv2
import numpy as np
import torch

from video_export import encode_mp4

REVISION = "b78e18dc0371458f59a6b3df7089c60c7e797cbf"
DEFAULT_SOURCE = Path(__file__).resolve().parents[1] / ".runtime" / f"simpsonef-{REVISION}"
SIZE = 112
MAX_FRAMES = 600
EXPORT_SCALE = 3


def decode_clip(path):
    capture = cv2.VideoCapture(str(path))
    frames = []
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        while len(frames) <= MAX_FRAMES:
            ok, frame = capture.read()
            if not ok:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            height, width = gray.shape
            if (height, width) != (SIZE, SIZE):
                side = max(height, width)
                square = np.zeros((side, side), dtype=np.uint8)
                y, x = (side - height) // 2, (side - width) // 2
                square[y:y + height, x:x + width] = gray
                gray = cv2.resize(square, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
            frames.append(gray)
    finally:
        capture.release()
    if len(frames) < 2 or not math.isfinite(fps) or fps <= 0:
        raise ValueError("Choose a readable echo clip with at least two frames and a valid frame rate.")
    if len(frames) > MAX_FRAMES:
        raise ValueError("Choose an echo clip with 600 frames or fewer.")
    return np.stack(frames), fps


def load_runner(source=DEFAULT_SOURCE):
    source = Path(source).resolve()
    required = ("src/pipeline.py", "src/overlay.py", "checkpoints/frametracer.pt",
                "checkpoints/beatfinder.pt", "checkpoints/beattracer.pt", "checkpoints/conformal.json")
    for filename in required:
        if not (source / filename).is_file():
            raise FileNotFoundError(f"Missing SimpsonEF file: {source / filename}. See README.md for setup.")
    sys.path.insert(0, str(source / "src"))
    from overlay import GREEN, ORANGE, draw_tracing
    from pipeline import SimpsonEF

    torch.set_num_threads(min(torch.get_num_threads(), 4))
    model = SimpsonEF(device="cpu", copies=True)

    def run(video, destination):
        frames, fps = decode_clip(video)
        result = model.analyse(frames)
        destination.mkdir(parents=True, exist_ok=True)
        end_diastole = {int(ed): points[0] for (ed, _), points in zip(result["beats"], result["beat_points"])}
        end_systole = {int(es): points[1] for (_, es), points in zip(result["beats"], result["beat_points"])}

        def source_frames():
            for frame in frames:
                gray = cv2.resize(frame, (SIZE * EXPORT_SCALE,) * 2, interpolation=cv2.INTER_CUBIC)
                yield cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

        def traced_frames():
            for index, frame in enumerate(source_frames()):
                if index in end_diastole:
                    draw_tracing(frame, end_diastole[index], EXPORT_SCALE, GREEN)
                elif index in end_systole:
                    draw_tracing(frame, end_systole[index], EXPORT_SCALE, ORANGE)
                else:
                    draw_tracing(frame, result["frame_points"][index], EXPORT_SCALE)
                yield frame

        encode_mp4(destination / "original.mp4", source_frames(), fps)
        encode_mp4(destination / "segmented.mp4", traced_frames(), fps)
        encode_mp4(destination / "comparison.mp4",
                   (np.hstack((original, traced)) for original, traced in zip(source_frames(), traced_frames())), fps)
        return {
            "predicted_ef": result["ef"],
            "fps": fps,
            "volume_pixels": result["volume"].tolist(),
            "beats": [[int(ed), int(es)] for ed, es in result["beats"]],
            "ef_interval": [result["lo90"], result["hi90"]],
        }

    return run
