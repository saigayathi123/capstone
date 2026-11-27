"""Data transformation, cleaning, validation, and deduplication using Pandas & NumPy."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Any, Optional

import numpy as np
import pandas as pd

from app.models import SourceData

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
ALLOWED_STATUSES = {"active", "inactive", "pending", "churned"}

COUNTRY_MAP = {
    "us": "United States",
    "usa": "United States",
    "u.s.": "United States",
    "u.s.a.": "United States",
    "united states": "United States",
    "uk": "United Kingdom",
    "u.k.": "United Kingdom",
    "united kingdom": "United Kingdom",
    "in": "India",
    "india": "India",
    "ca": "Canada",
    "canada": "Canada",
    "de": "Germany",
    "germany": "Germany",
    "fr": "France",
    "france": "France",
    "au": "Australia",
    "australia": "Australia",
    "uae": "UAE",
    "south korea": "South Korea",
    "spain": "Spain",
    "ireland": "Ireland",
    "singapore": "Singapore",
    "ghana": "Ghana",
    "hong kong": "Hong Kong",
    "mexico": "Mexico",
    "japan": "Japan",
    "italy": "Italy",
}

SEGMENT_MAP = {
    "enterprise": "Enterprise",
    "mid-market": "Mid-Market",
    "mid market": "Mid-Market",
    "smb": "SMB",
}


@dataclass
class TransformResult:
    valid_records: list[dict[str, Any]]
    invalid_records: list[dict[str, Any]]
    processed_source_ids: list[int]
    quarantined_source_ids: list[int]
    total_input: int
    duplicates_removed: int


def _normalize_text(value: Any) -> Optional[str]:
    if value is None or (isinstance(value, float) and np.isnan(value)) or pd.isna(value):
        return None
    cleaned = re.sub(r"\s+", " ", str(value)).strip()
    return cleaned if cleaned else None


def _normalize_country(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return "Unknown"
    key = value.lower().strip()
    return COUNTRY_MAP.get(key, value.title())


def _normalize_segment(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return "SMB"
    key = value.lower().strip()
    return SEGMENT_MAP.get(key, value.title())


def transform_and_validate(rows: list[SourceData]) -> TransformResult:
    """Clean, validate, and deduplicate extracted SourceData rows with Pandas and NumPy."""
    if not rows:
        return TransformResult(
            valid_records=[],
            invalid_records=[],
            processed_source_ids=[],
            quarantined_source_ids=[],
            total_input=0,
            duplicates_removed=0,
        )

    records = [
        {
            "source_record_id": row.id,
            "source_file": row.source_file,
            "customer_id": row.customer_id,
            "full_name": row.full_name,
            "email": row.email,
            "phone": row.phone,
            "country": row.country,
            "segment": row.segment,
            "total_spend_raw": row.total_spend_raw,
            "status": row.status,
            "updated_at_raw": row.updated_at_raw,
            "source_updated_at": row.source_updated_at,
            "raw_payload": row.raw_payload or {},
        }
        for row in rows
    ]

    df = pd.DataFrame(records)

    # Vectorized / Pandas cleaning
    for col in ["customer_id", "full_name", "email", "phone", "country", "segment", "status"]:
        df[col] = df[col].apply(_normalize_text)

    df["customer_id"] = df["customer_id"].apply(lambda v: v.upper() if isinstance(v, str) and v else None)
    df["full_name"] = df["full_name"].apply(lambda v: v.title() if isinstance(v, str) and v else None)
    df["email"] = df["email"].apply(lambda v: v.lower() if isinstance(v, str) and v else None)
    df["country"] = df["country"].apply(_normalize_country)
    df["segment"] = df["segment"].apply(_normalize_segment)
    df["status"] = df["status"].apply(lambda v: v.lower() if isinstance(v, str) and v else "active")

    # Numeric spend parsing using Pandas + NumPy finiteness check
    spend_numeric = pd.to_numeric(df["total_spend_raw"], errors="coerce")
    df["spend_num"] = np.where(np.isfinite(spend_numeric.to_numpy(dtype=float)), spend_numeric, np.nan)

    # Timestamp parsing
    parsed_ts = pd.to_datetime(df["updated_at_raw"], format="mixed", utc=True, errors="coerce")
    df["parsed_updated_at"] = parsed_ts

    valid_rows: list[dict[str, Any]] = []
    invalid_records: list[dict[str, Any]] = []
    quarantined_source_ids: list[int] = []

    for _, row in df.iterrows():
        errors: list[str] = []

        cid = row["customer_id"] if isinstance(row["customer_id"], str) else None
        fname = row["full_name"] if isinstance(row["full_name"], str) else None
        email = row["email"] if isinstance(row["email"], str) else None
        phone = row["phone"] if isinstance(row["phone"], str) else None
        spend = row["spend_num"]
        ts = row["parsed_updated_at"]
        status_val = row["status"] if isinstance(row["status"], str) else "active"

        if not cid:
            errors.append("Missing customer_id")
        if not fname:
            errors.append("Missing full_name")
        if not email or not EMAIL_REGEX.match(email):
            errors.append(f"Invalid email format: {email!r}")
        if pd.isna(spend):
            errors.append(f"Invalid numeric total_spend: {row['total_spend_raw']!r}")
        elif float(spend) < 0:
            errors.append(f"Negative total_spend not allowed: {float(spend)}")
        if pd.isna(ts):
            errors.append(f"Invalid updated_at timestamp: {row['updated_at_raw']!r}")
        if status_val not in ALLOWED_STATUSES:
            errors.append(f"Unsupported status value: {status_val!r}")

        if errors:
            quarantined_source_ids.append(int(row["source_record_id"]))
            invalid_records.append(
                {
                    "source_record_id": int(row["source_record_id"]),
                    "source_file": row["source_file"],
                    "customer_id": cid,
                    "raw_payload": row["raw_payload"],
                    "validation_errors": "; ".join(errors),
                }
            )
            continue

        dt_val = ts.to_pydatetime()
        if dt_val.tzinfo is None:
            dt_val = dt_val.replace(tzinfo=timezone.utc)

        spend_decimal = Decimal(str(round(float(spend), 2))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        valid_rows.append(
            {
                "source_record_id": int(row["source_record_id"]),
                "customer_id": cid,
                "full_name": fname,
                "email": email,
                "phone": phone,
                "country": row["country"],
                "segment": row["segment"],
                "total_spend": spend_decimal,
                "status": status_val,
                "source_file": row["source_file"],
                "source_updated_at": dt_val,
            }
        )

    if not valid_rows:
        return TransformResult(
            valid_records=[],
            invalid_records=invalid_records,
            processed_source_ids=[],
            quarantined_source_ids=quarantined_source_ids,
            total_input=len(rows),
            duplicates_removed=0,
        )

    # Deduplicate valid rows by customer_id keeping the latest source_updated_at / source_record_id
    valid_df = pd.DataFrame(valid_rows)
    processed_source_ids = [int(sid) for sid in valid_df["source_record_id"].tolist()]

    grouped_source_ids = (
        valid_df.groupby("customer_id")["source_record_id"]
        .apply(lambda s: [int(x) for x in s.tolist()])
        .to_dict()
    )

    valid_df = valid_df.sort_values(
        by=["source_updated_at", "source_record_id"],
        ascending=[True, True],
    )
    before_dedup = len(valid_df)
    deduped_df = valid_df.drop_duplicates(subset=["customer_id"], keep="last")
    duplicates_removed = int(before_dedup - len(deduped_df))

    # Re-sort chronologically for deterministic batch checkpointing
    deduped_df = deduped_df.sort_values(
        by=["source_updated_at", "source_record_id"],
        ascending=[True, True],
    )

    final_records = deduped_df.to_dict(orient="records")
    # Convert Pandas Timestamp back to Python UTC datetime if needed
    for item in final_records:
        item["related_source_ids"] = grouped_source_ids.get(
            item["customer_id"], [int(item["source_record_id"])]
        )
        ts_obj = item["source_updated_at"]
        if isinstance(ts_obj, pd.Timestamp):
            dt_obj = ts_obj.to_pydatetime()
            item["source_updated_at"] = (
                dt_obj.replace(tzinfo=timezone.utc) if dt_obj.tzinfo is None else dt_obj.astimezone(timezone.utc)
            )

    return TransformResult(
        valid_records=final_records,
        invalid_records=invalid_records,
        processed_source_ids=processed_source_ids,
        quarantined_source_ids=quarantined_source_ids,
        total_input=len(rows),
        duplicates_removed=duplicates_removed,
    )
