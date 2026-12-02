import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path


def _data_dir() -> Path:
    """Directorio de datos: env var (bundle) → ./data (desarrollo)."""
    if env := os.environ.get("MUSICHUNTER_DATA_DIR"):
        return Path(env)
    return Path(__file__).parent.parent / "data"


CONFIG_FILE = _data_dir() / "config.json"

# Docker / env var overrides (used as defaults when no config.json exists)
_DEFAULT_SLSKD_URL = os.environ.get("SLSKD_URL", "http://localhost:5030")
_DEFAULT_DOWNLOAD_PATH = os.environ.get(
    "DOWNLOAD_PATH", str(Path.home() / "Music" / "musicHunter")
)


@dataclass
class AppConfig:
    download_path: str = _DEFAULT_DOWNLOAD_PATH
    format: str = "mp3"
    quality: int = 320
    quality_fallback: bool = True
    slskd_url: str = _DEFAULT_SLSKD_URL
    slsk_username: str = ""
    slsk_password: str = ""
    slsk_share: bool = True  # ofrecer la carpeta de descargas a otros usuarios de Soulseek
    acrcloud_access_key: str = ""
    acrcloud_access_secret: str = ""
    acrcloud_host: str = "identify-eu-west-1.acrcloud.com"
    tour_seen: bool = False

    @classmethod
    def load(cls) -> "AppConfig":
        if CONFIG_FILE.exists():
            try:
                data = json.loads(CONFIG_FILE.read_text())
                # slskd_url nunca se lee del disco: es infraestructura, no config de usuario
                data.pop("slskd_url", None)
                valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
                cfg = cls(**valid)
            except Exception:
                cfg = cls()
        else:
            cfg = cls()
        # Env var override (modo Docker o test)
        if env_url := os.environ.get("SLSKD_URL"):
            cfg.slskd_url = env_url
        return cfg

    def save(self):
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        data.pop("slskd_url", None)  # nunca persistir URLs de infraestructura
        CONFIG_FILE.write_text(json.dumps(data, indent=2))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["slsk_password"] = "***" if self.slsk_password else ""  # never expose password
        d["acrcloud_access_secret"] = "***" if self.acrcloud_access_secret else ""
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
