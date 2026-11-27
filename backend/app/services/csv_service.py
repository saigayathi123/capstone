"""CSV ingestion, parsing, and staging helpers using Pandas."""

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import SAMPLES_DIR, UPLOADS_DIR
from app.models import SourceData


EXPECTED_CUSTOMER_COLUMNS = {
    "customer_id",
    "full_name",
    "email",
    "phone",
    "country",
    "segment",
    "total_spend",
    "status",
    "updated_at",
}


def _clean_cell(val: Any) -> Optional[str]:
    if val is None or (isinstance(val, float) and pd.isna(val)) or pd.isna(val):
        return None
    text = str(val)
    return text if text != "" else None


def _parse_iso_timestamp(raw_ts: Optional[str]) -> Optional[datetime]:
    if not raw_ts:
        return None
    try:
        parsed = pd.to_datetime(raw_ts, utc=True, errors="raise")
        if pd.isna(parsed):
            return None
        dt = parsed.to_pydatetime()
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def parse_csv_bytes(raw_bytes: bytes, filename: str) -> pd.DataFrame:
    """Parse raw CSV bytes into a DataFrame and validate non-empty structure."""
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded file '{filename}' is empty.",
        )

    try:
        df = pd.read_csv(BytesIO(raw_bytes), dtype=str, keep_default_na=True)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to parse CSV '{filename}': {exc}",
        ) from exc

    df.columns = [str(col).strip() for col in df.columns]
    if df.empty or len(df.columns) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"CSV file '{filename}' contains no data rows.",
        )

    matched_cols = EXPECTED_CUSTOMER_COLUMNS.intersection(set(df.columns))
    if "customer_id" not in df.columns or len(matched_cols) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "CSV must contain 'customer_id' and core customer columns "
                f"(found columns: {list(df.columns)})."
            ),
        )
    return df


def stage_dataframe_to_source(
    db: Session,
    df: pd.DataFrame,
    source_file: str,
    dataset_name: str,
) -> list[SourceData]:
    """Persist parsed CSV rows into the source_data staging table."""
    staged_rows: list[SourceData] = []
    for idx, row in df.iterrows():
        raw_payload = {col: _clean_cell(row.get(col)) for col in df.columns}
        updated_raw = _clean_cell(row.get("updated_at"))
        record = SourceData(
            source_file=source_file,
            dataset_name=dataset_name,
            row_number=int(idx) + 1,
            customer_id=_clean_cell(row.get("customer_id")),
            full_name=_clean_cell(row.get("full_name")),
            email=_clean_cell(row.get("email")),
            phone=_clean_cell(row.get("phone")),
            country=_clean_cell(row.get("country")),
            segment=_clean_cell(row.get("segment")),
            total_spend_raw=_clean_cell(row.get("total_spend")),
            status=_clean_cell(row.get("status")),
            updated_at_raw=updated_raw,
            source_updated_at=_parse_iso_timestamp(updated_raw),
            processed_status="PENDING",
            raw_payload=raw_payload,
        )
        db.add(record)
        staged_rows.append(record)

    db.commit()
    for row in staged_rows:
        db.refresh(row)
    return staged_rows


def save_uploaded_csv(filename: str, raw_bytes: bytes) -> Path:
    """Save an uploaded CSV file safely inside data/uploads/."""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    target_path = UPLOADS_DIR / safe_name
    target_path.write_bytes(raw_bytes)
    return target_path


def list_sample_csvs() -> list[dict[str, Any]]:
    """Inspect built-in sample CSV datasets in data/samples/."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    samples: list[dict[str, Any]] = []
    for csv_path in sorted(SAMPLES_DIR.glob("*.csv")):
        df = pd.read_csv(csv_path, dtype=str)
        samples.append(
            {
                "filename": csv_path.name,
                "size_bytes": csv_path.stat().st_size,
                "row_count": int(len(df)),
                "columns": [str(c) for c in df.columns],
            }
        )
    return samples
