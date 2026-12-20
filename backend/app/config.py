"""Application configuration loaded from environment / .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # General
    data_dir: Path = Path("./data")
    public_base_url: str = "http://localhost:8000"

    # Accounts
    # The codes a person may sign up with, separated by commas. One is needed
    # to create an account; which one was used is kept with the account, so a
    # code doubles as "who brought this person in".
    signup_codes: str = "VBCI-DOM"
    # A phone number typed without a country code is taken to be from here.
    default_country_code: str = "233"
    session_days: int = 30
    # Send the session cookie over HTTPS only. Turn on once the app is served
    # over HTTPS; left on with plain HTTP, nobody could stay signed in.
    cookie_secure: bool = False

    # Job queue
    use_celery: bool = False
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # Storage
    storage_backend: str = "local"  # "local" | "s3"
    s3_bucket: str = "choirparts"
    s3_region: str = "us-east-1"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    s3_endpoint_url: str = ""

    # OMR: Audiveris
    audiveris_cmd: str = ""
    # A successful Audiveris transcription parses to ~0.6; keep the trust
    # threshold below that so we don't fall through to the weaker Claude reading.
    omr_confidence_threshold: float = 0.5
    omr_manual_threshold: float = 0.4
    # Pages are read side by side, each by an engine of its own. This is how
    # many engines may run at once on the whole machine, whatever the number
    # of uploads in hand: each wants a core or two and up to 1.5 GB.
    omr_parallel_pages: int = 4

    # OMR: Claude, for sol-fa scores and as the fallback for staff notation
    anthropic_api_key: str = ""
    anthropic_vision_model: str = "claude-opus-5-5"
    # An OMR result with fewer notes than this per page is treated as a failed
    # read (e.g. Audiveris finding no staves on a sol-fa page) rather than
    # trusted, so the cascade moves on instead of emitting a near-empty score.
    omr_min_notes_per_page: int = 8

    # Audio synthesis
    soundfont_path: str = ""
    # A soundfont to take the piano from, when it has a better one than the
    # main soundfont. Left empty, the piano comes from the main soundfont too.
    piano_soundfont_path: str = ""
    fluidsynth_cmd: str = "fluidsynth"
    ffmpeg_cmd: str = "ffmpeg"
    # GM program used for choral parts when the score declares no instrument.
    # 53 = "Voice Oohs": a sung timbre with clearer pitch definition than the
    # more diffuse 52 ("Choir Aahs"), which matters when learning a line.
    choir_midi_program: int = 53
    # FluidSynth's default gain (0.2) renders very quietly; 0.6 gives headroom
    # for the four-voice mix without driving the soundfont into clipping.
    fluidsynth_gain: float = 0.6
    # EBU R128 integrated loudness target. Every track is brought to this so
    # part and full-mix tracks sit at the same level in the player.
    loudness_target_lufs: float = -16.0
    normalize_audio: bool = True
    # Voices render independently, so they are synthesised concurrently.
    synth_workers: int = 4

    # Pre-processing
    preprocess_workers: int = 4
    pdf_render_dpi: int = 300
    # Pages quieter than this estimated noise level skip denoising entirely.
    # Digital PDFs measure ~0; scans land well above it.
    denoise_noise_threshold: float = 1.5

    @property
    def database_path(self) -> Path:
        return self.data_dir / "choir.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def pages_dir(self) -> Path:
        return self.data_dir / "pages"

    @property
    def output_dir(self) -> Path:
        return self.data_dir / "output"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.uploads_dir, self.pages_dir, self.output_dir):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
