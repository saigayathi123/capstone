"""API endpoints for CSV upload, sample dataset import, and dataset preview."""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.config import SAMPLES_DIR
from app.database import get_db
from app.models import SourceData
from app.schemas import (
    DatasetSummary,
    PreviewResponse,
    SampleFileInfo,
    SourceDataRead,
    UploadResponse,
)
from app.services.csv_service import (
    list_sample_csvs,
    parse_csv_bytes,
    save_uploaded_csv,
    stage_dataframe_to_source,
)

router = APIRouter(prefix="/api/sources", tags=["Data Sources"])


@router.get("/samples", response_model=list[SampleFileInfo])
def get_sample_datasets():
    """List built-in sample customer CSV files available for import."""
    return list_sample_csvs()


@router.post("/upload", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_csv(
    file: UploadFile = File(...),
    dataset_name: Optional[str] = Query(default=None, max_length=150),
    db: Session = Depends(get_db),
):
    """Upload a CSV file, persist it to disk, and stage rows into source_data."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv files are supported.",
        )

    raw_bytes = await file.read()
    safe_filename = Path(file.filename).name
    df = parse_csv_bytes(raw_bytes, safe_filename)
    save_uploaded_csv(safe_filename, raw_bytes)

    resolved_dataset_name = dataset_name or Path(safe_filename).stem
    staged_rows = stage_dataframe_to_source(
        db=db,
        df=df,
        source_file=safe_filename,
        dataset_name=resolved_dataset_name,
    )

    return UploadResponse(
        message=f"Successfully staged {len(staged_rows)} rows from '{safe_filename}'.",
        source_file=safe_filename,
        dataset_name=resolved_dataset_name,
        rows_ingested=len(staged_rows),
        columns=[str(c) for c in df.columns],
        preview=[SourceDataRead.model_validate(row) for row in staged_rows[:20]],
    )


@router.post("/load-sample/{filename}", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
def load_sample_dataset(filename: str, db: Session = Depends(get_db)):
    """Load one of the built-in sample CSV datasets into source_data."""
    safe_name = Path(filename).name
    sample_path = SAMPLES_DIR / safe_name
    if not sample_path.exists() or not sample_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sample file '{safe_name}' not found.",
        )

    raw_bytes = sample_path.read_bytes()
    df = parse_csv_bytes(raw_bytes, safe_name)
    dataset_name = Path(safe_name).stem
    staged_rows = stage_dataframe_to_source(
        db=db,
        df=df,
        source_file=safe_name,
        dataset_name=dataset_name,
    )

    return UploadResponse(
        message=f"Loaded sample dataset '{safe_name}' ({len(staged_rows)} rows).",
        source_file=safe_name,
        dataset_name=dataset_name,
        rows_ingested=len(staged_rows),
        columns=[str(c) for c in df.columns],
        preview=[SourceDataRead.model_validate(row) for row in staged_rows[:20]],
    )


@router.get("/datasets", response_model=list[DatasetSummary])
def list_datasets(db: Session = Depends(get_db)):
    """Return aggregated row counts and ingestion status for every staged dataset."""
    rows = (
        db.query(
            SourceData.source_file,
            func.max(SourceData.dataset_name).label("dataset_name"),
            func.count(SourceData.id).label("total_rows"),
            func.sum(case((SourceData.processed_status == "PENDING", 1), else_=0)).label("pending_rows"),
            func.sum(case((SourceData.processed_status == "PROCESSED", 1), else_=0)).label("processed_rows"),
            func.sum(case((SourceData.processed_status == "QUARANTINED", 1), else_=0)).label("quarantined_rows"),
            func.sum(case((SourceData.processed_status == "FAILED", 1), else_=0)).label("failed_rows"),
            func.max(SourceData.ingested_at).label("latest_ingested_at"),
        )
        .group_by(SourceData.source_file)
        .order_by(func.max(SourceData.ingested_at).desc())
        .all()
    )

    return [
        DatasetSummary(
            source_file=row.source_file,
            dataset_name=row.dataset_name,
            total_rows=int(row.total_rows or 0),
            pending_rows=int(row.pending_rows or 0),
            processed_rows=int(row.processed_rows or 0),
            quarantined_rows=int(row.quarantined_rows or 0),
            failed_rows=int(row.failed_rows or 0),
            latest_ingested_at=row.latest_ingested_at,
        )
        .model_copy()
        for row in rows
    ]


@router.get("/preview", response_model=PreviewResponse)
def preview_dataset(
    source_file: Optional[str] = Query(default=None),
    processed_status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Preview staged rows from source_data with filtering and pagination."""
    query = db.query(SourceData)
    if source_file:
        query = query.filter(SourceData.source_file == source_file)
    if processed_status:
        query = query.filter(SourceData.processed_status == processed_status.upper())

    total_rows = query.count()
    records = query.order_by(SourceData.id.asc()).offset(offset).limit(limit).all()

    columns = [
        "id",
        "source_file",
        "customer_id",
        "full_name",
        "email",
        "phone",
        "country",
        "segment",
        "total_spend_raw",
        "status",
        "updated_at_raw",
        "processed_status",
    ]
    return PreviewResponse(
        source_file=source_file,
        total_rows=total_rows,
        limit=limit,
        offset=offset,
        columns=columns,
        records=[SourceDataRead.model_validate(item) for item in records],
    )


@router.delete("/datasets/{source_file}")
def delete_dataset(source_file: str, db: Session = Depends(get_db)):
    """Remove staged rows for a specific source file from source_data."""
    deleted = db.query(SourceData).filter(SourceData.source_file == source_file).delete()
    db.commit()
    if deleted == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No staged rows found for '{source_file}'.",
        )
    return {"message": f"Deleted {deleted} staged rows for '{source_file}'.", "deleted_rows": deleted}
