"""Load a manually uploaded review CSV and map common column names to the schema."""
from __future__ import annotations

import io
from pathlib import Path
from typing import IO, Any

import pandas as pd

REQUIRED_COLUMNS = ("review_text", "review_date", "rating")
OPTIONAL_COLUMNS = ("review_id", "source", "app_version", "country", "language", "thumbs_up")

# Accept exports from google-play-scraper and common spreadsheet headings.
COLUMN_ALIASES = {
    "reviewid": "review_id",
    "id": "review_id",
    "review_id": "review_id",
    "content": "review_text",
    "text": "review_text",
    "review": "review_text",
    "review_text": "review_text",
    "body": "review_text",
    "score": "rating",
    "stars": "rating",
    "rating": "rating",
    "at": "review_date",
    "date": "review_date",
    "review_date": "review_date",
    "created_at": "review_date",
    "source": "source",
    "app_version": "app_version",
    "reviewcreatedversion": "app_version",
    "appversion": "app_version",
    "thumbsupcount": "thumbs_up",
    "thumbs_up": "thumbs_up",
    "country": "country",
    "language": "language",
}

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class CSVValidationError(ValueError):
    """Raised when an uploaded file cannot be analysed at all."""


def _canon(col: str) -> str:
    return str(col).strip().lower().replace(" ", "_").replace("-", "_")


def load_reviews_csv(source: str | Path | IO[bytes] | IO[str] | bytes) -> pd.DataFrame:
    """Read a CSV into a DataFrame with canonical column names. Raises CSVValidationError."""
    try:
        if isinstance(source, bytes):
            if len(source) > MAX_UPLOAD_BYTES:
                raise CSVValidationError("File is larger than 25 MB.")
            if not source.strip():
                raise CSVValidationError("The uploaded file is empty.")
            df = pd.read_csv(io.BytesIO(source), dtype=str, keep_default_na=False)
        elif isinstance(source, (str, Path)):
            path = Path(source)
            if not path.exists():
                raise CSVValidationError(f"File not found: {path.name}")
            if path.stat().st_size == 0:
                raise CSVValidationError("The uploaded file is empty.")
            df = pd.read_csv(path, dtype=str, keep_default_na=False)
        else:
            df = pd.read_csv(source, dtype=str, keep_default_na=False)
    except CSVValidationError:
        raise
    except pd.errors.EmptyDataError as exc:
        raise CSVValidationError("The uploaded file is empty.") from exc
    except (pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise CSVValidationError(f"The file is not a readable CSV: {exc}") from exc

    rename: dict[str, str] = {}
    for col in df.columns:
        target = COLUMN_ALIASES.get(_canon(col).replace("_", "")) or COLUMN_ALIASES.get(_canon(col))
        if target and target not in rename.values():
            rename[col] = target
    df = df.rename(columns=rename)
    keep = [c for c in (*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS) if c in df.columns]

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise CSVValidationError(
            "Missing required column(s): " + ", ".join(missing)
            + ". Expected review_text, review_date and rating (review_id recommended)."
        )
    if df.empty:
        raise CSVValidationError("The CSV has a header but no review rows.")
    return df[keep].copy()


def dataframe_to_records(df: pd.DataFrame, default_source: str = "csv_upload") -> list[dict[str, Any]]:
    records = []
    for row in df.to_dict(orient="records"):
        row = {k: (None if (isinstance(v, str) and v.strip() == "") else v) for k, v in row.items()}
        row.setdefault("source", default_source)
        if not row.get("source"):
            row["source"] = default_source
        records.append(row)
    return records
