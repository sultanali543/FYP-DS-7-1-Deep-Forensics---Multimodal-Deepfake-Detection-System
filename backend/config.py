from dataclasses import dataclass, field
from pathlib import Path

from audio.active import selected_audio_run

ROOT = Path(__file__).resolve().parents[1]


def selected_ffpp_run(root):
    """Prefer the face-crop EfficientNet-B4 once it is registered; else the full-frame one."""
    runs = Path(root) / "data/runs"
    faces = runs / "ffpp_b4_faces"
    return faces if (faces / "integration.json").is_file() else runs / "ffpp_b4"


MAX_VIDEO_SECONDS = 60
MAX_VIDEO_PIXELS = 3840 * 2160
MAX_VIDEO_FRAMES = 3600


@dataclass(frozen=True)
class Settings:
    run: Path = ROOT / "data/runs/cpu_baseline"
    ffpp_run: Path = field(default_factory=lambda: selected_ffpp_run(ROOT))
    audio_run: Path = field(default_factory=lambda: selected_audio_run(ROOT))
    assets: Path = ROOT / "data/assets"
    temporary: Path = ROOT / "data/backend/temporary"
    history_db: Path | None = None
    frontend: Path = ROOT / "frontend/dist-live"
    max_bytes: int = 50 * 1024 * 1024
    max_active: int = 3
    max_history: int = 100
    timeout_seconds: float = 300
    check_voice: bool = True  # False for video calls; see backend/fusion.py
    origins: tuple[str, ...] = (
        "http://127.0.0.1:8000", "http://localhost:8000",
        "http://127.0.0.1:5173", "http://localhost:5173",
    )
