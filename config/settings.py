"""Application settings loaded from environment variables (.env supported).

Secrets are read here and never rendered in the UI. Use `Settings.public_view()`
for anything that is displayed.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env", override=False)


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:  # pragma: no cover - defensive
        raise ValueError(f"Environment variable {name} must be an integer, got {raw!r}") from exc


def _float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    return float(raw) if raw else default


def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, "").strip() or default)
    return p if p.is_absolute() else PROJECT_ROOT / p


@dataclass(frozen=True)
class Settings:
    # Groq
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_max_retries: int = 3
    groq_temperature: float = 0.2

    # Google Play
    google_play_app_id: str = "com.nextbillion.groww"
    google_play_country: str = "in"
    google_play_language: str = "en"
    review_window_weeks: int = 12
    max_reviews: int = 1000
    review_batch_size: int = 200

    # Intelligence
    embedding_backend: str = "auto"  # auto | sentence-transformers | tfidf
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    clustering_method: str = "kmeans"  # kmeans | agglomerative
    theme_ranking: str = "priority"  # priority | frequency
    min_fee_evidence: int = 3

    # Notion
    notion_api_key: str = ""
    notion_database_id: str = ""

    # Gmail
    gmail_credentials_file: Path = field(default_factory=lambda: PROJECT_ROOT / "credentials.json")
    gmail_token_file: Path = field(default_factory=lambda: PROJECT_ROOT / "token.json")
    gmail_default_recipient: str = ""

    # MCP
    mcp_transport: str = "stdio"  # stdio | inprocess

    # Storage
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'groww_feedback.db').as_posix()}"
    data_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "data")
    official_sources_file: Path | None = None

    # App
    app_env: str = "development"
    log_level: str = "INFO"
    # Public read-only showcase: a bundled run is shown; analyses, edits, approvals and writes are off
    demo_mode: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        db_url = os.getenv("DATABASE_URL", "").strip()
        if not db_url:
            db_url = f"sqlite:///{(PROJECT_ROOT / 'groww_feedback.db').as_posix()}"
        elif db_url.startswith("sqlite:///./"):
            # Resolve relative SQLite paths against the project root, not the CWD.
            db_url = f"sqlite:///{(PROJECT_ROOT / db_url[len('sqlite:///./'):]).as_posix()}"
        sources = os.getenv("OFFICIAL_SOURCES_FILE", "").strip()
        demo = os.getenv("DEMO_MODE", "").strip().lower() in {"1", "true", "yes", "on"}
        return cls(
            groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
            groq_model=os.getenv("GROQ_MODEL", "").strip() or "openai/gpt-oss-120b",
            groq_max_retries=_int("GROQ_MAX_RETRIES", 3),
            groq_temperature=_float("GROQ_TEMPERATURE", 0.2),
            google_play_app_id=os.getenv("GOOGLE_PLAY_APP_ID", "").strip() or "com.nextbillion.groww",
            google_play_country=os.getenv("GOOGLE_PLAY_COUNTRY", "").strip() or "in",
            google_play_language=os.getenv("GOOGLE_PLAY_LANGUAGE", "").strip() or "en",
            review_window_weeks=_int("REVIEW_WINDOW_WEEKS", 12),
            max_reviews=_int("MAX_REVIEWS", 1000),
            review_batch_size=_int("REVIEW_BATCH_SIZE", 200),
            embedding_backend=os.getenv("EMBEDDING_BACKEND", "").strip() or "auto",
            embedding_model=os.getenv("EMBEDDING_MODEL", "").strip()
            or "sentence-transformers/all-MiniLM-L6-v2",
            clustering_method=os.getenv("CLUSTERING_METHOD", "").strip() or "kmeans",
            theme_ranking=os.getenv("THEME_RANKING", "").strip() or "priority",
            min_fee_evidence=_int("MIN_FEE_EVIDENCE", 3),
            # the showcase never holds Notion credentials, even if they were set by mistake
            notion_api_key="" if demo else os.getenv("NOTION_API_KEY", "").strip(),
            notion_database_id="" if demo else os.getenv("NOTION_DATABASE_ID", "").strip(),
            gmail_credentials_file=_path("GMAIL_CREDENTIALS_FILE", "credentials.json"),
            gmail_token_file=_path("GMAIL_TOKEN_FILE", "token.json"),
            gmail_default_recipient=os.getenv("GMAIL_DEFAULT_RECIPIENT", "").strip(),
            mcp_transport=os.getenv("MCP_TRANSPORT", "").strip() or "stdio",
            database_url=db_url,
            data_dir=_path("DATA_DIR", "data"),
            official_sources_file=_path("OFFICIAL_SOURCES_FILE", sources) if sources else None,
            app_env=os.getenv("APP_ENV", "").strip() or "development",
            log_level=os.getenv("LOG_LEVEL", "").strip() or "INFO",
            demo_mode=demo,
        )

    # ------------------------------------------------------------------ checks
    def validate(self) -> dict[str, list[str]]:
        """Return configuration problems grouped as errors (block startup) and warnings."""
        errors: list[str] = []
        warnings: list[str] = []
        if self.review_window_weeks < 1 or self.review_window_weeks > 52:
            errors.append("REVIEW_WINDOW_WEEKS must be between 1 and 52.")
        if self.max_reviews < 1:
            errors.append("MAX_REVIEWS must be positive.")
        if self.embedding_backend not in {"auto", "sentence-transformers", "tfidf"}:
            errors.append("EMBEDDING_BACKEND must be auto, sentence-transformers or tfidf.")
        if self.clustering_method not in {"kmeans", "agglomerative"}:
            errors.append("CLUSTERING_METHOD must be kmeans or agglomerative.")
        if self.theme_ranking not in {"priority", "frequency"}:
            errors.append("THEME_RANKING must be priority or frequency.")
        if self.mcp_transport not in {"stdio", "inprocess"}:
            errors.append("MCP_TRANSPORT must be stdio or inprocess.")
        if self.min_fee_evidence < 2:
            errors.append("MIN_FEE_EVIDENCE must be at least 2 (a single review is not a recurring issue).")
        if not self.groq_api_key:
            warnings.append("GROQ_API_KEY is not set: reports use the deterministic template generator.")
        if not (self.notion_api_key and self.notion_database_id):
            warnings.append("Notion is not configured: NOTION_API_KEY and NOTION_DATABASE_ID are required for writes.")
        if not self.gmail_credentials_file.exists():
            warnings.append(f"Gmail OAuth client file not found at {self.gmail_credentials_file.name}.")
        return {"errors": errors, "warnings": warnings}

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def notion_configured(self) -> bool:
        return bool(self.notion_api_key and self.notion_database_id)

    def public_view(self) -> dict[str, str]:
        """Settings safe to display: secrets are reduced to set / not set."""
        return {
            "LLM provider": "Groq",
            "Groq model": self.groq_model,
            "Groq API key": "set" if self.groq_api_key else "not set",
            "Google Play app": self.google_play_app_id,
            "Country / language": f"{self.google_play_country} / {self.google_play_language}",
            "Review window (weeks)": str(self.review_window_weeks),
            "Max reviews": str(self.max_reviews),
            "Embedding backend": self.embedding_backend,
            "Clustering": self.clustering_method,
            "Theme ranking": self.theme_ranking,
            "Min fee evidence (reviews)": str(self.min_fee_evidence),
            "Notion API key": "set" if self.notion_api_key else "not set",
            "Notion database": "set" if self.notion_database_id else "not set",
            "Gmail OAuth client": "found" if self.gmail_credentials_file.exists() else "missing",
            "Gmail token": "found" if self.gmail_token_file.exists() else "missing",
            "MCP transport": self.mcp_transport,
            "Environment": self.app_env,
        }


_settings: Settings | None = None


def _write_gmail_token_from_env(settings: Settings) -> None:
    """On a host without a browser (e.g. Streamlit Community Cloud), the Gmail token can be given as the
    GMAIL_TOKEN_JSON secret: the contents of a token.json made locally with `--authorize`. It is written to
    the token file once, so every existing check (`gmail_token_file.exists()`, refresh) works unchanged."""
    raw = os.getenv("GMAIL_TOKEN_JSON", "").strip()
    if not raw or settings.demo_mode or settings.gmail_token_file.exists():
        return
    import json

    try:
        json.loads(raw)
    except ValueError as exc:
        raise ValueError("GMAIL_TOKEN_JSON must be the JSON contents of token.json") from exc
    settings.gmail_token_file.parent.mkdir(parents=True, exist_ok=True)
    settings.gmail_token_file.write_text(raw, encoding="utf-8")


def get_settings(refresh: bool = False) -> Settings:
    global _settings
    if _settings is None or refresh:
        _settings = Settings.from_env()
        _write_gmail_token_from_env(_settings)
    return _settings
