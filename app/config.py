import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path

CONFIG_FILE = Path(__file__).parent.parent / "data" / "config.json"

# Docker / env var overrides (used as defaults when no config.json exists)
_DEFAULT_SLSKD_URL = os.environ.get("SLSKD_URL", "http://localhost:5030")
_DEFAULT_API_KEY = os.environ.get("SLSKD_API_KEY", "SLSK-2026arcandj")
_DEFAULT_DOWNLOAD_PATH = os.environ.get(
    "DOWNLOAD_PATH", str(Path.home() / "Music" / "Tracklistify")
)


@dataclass
class AppConfig:
    download_path: str = _DEFAULT_DOWNLOAD_PATH
    format: str = "mp3"
    quality: int = 320
    quality_fallback: bool = True
    slskd_url: str = _DEFAULT_SLSKD_URL
    slskd_api_key: str = _DEFAULT_API_KEY
    slsk_username: str = ""
    slsk_password: str = ""

    @classmethod
    def load(cls) -> "AppConfig":
        if CONFIG_FILE.exists():
            try:
                data = json.loads(CONFIG_FILE.read_text())
                valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
                return cls(**valid)
            except Exception:
                pass
        return cls()

    def save(self):
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(asdict(self), indent=2))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["slsk_password"] = "***" if self.slsk_password else ""  # never expose password
        return d

    def to_dict_full(self) -> dict:
        return asdict(self)

    def is_configured(self) -> bool:
        return bool(
            CONFIG_FILE.exists()
            and self.slsk_username
            and self.slsk_password
            and self.download_path
        )
