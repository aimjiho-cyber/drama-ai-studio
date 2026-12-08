from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    http_proxy: str = ""
    https_proxy: str = ""

    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    max_render_workers: int = 2

    host: str = "0.0.0.0"
    port: int = 8000

    @property
    def data_dir(self) -> Path:
        return BASE_DIR / "data"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def proxies_dir(self) -> Path:
        return self.data_dir / "proxies"

    @property
    def outputs_dir(self) -> Path:
        return self.data_dir / "outputs"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "drama_studio.db"


settings = Settings()

for _dir in (
    settings.data_dir,
    settings.uploads_dir,
    settings.proxies_dir,
    settings.outputs_dir,
    settings.tmp_dir,
):
    _dir.mkdir(parents=True, exist_ok=True)
