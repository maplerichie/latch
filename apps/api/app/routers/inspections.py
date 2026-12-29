from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.errors import api_error
from app.models import Inspection
from app.schemas import InspectRequest, InspectionOut
from app.services.inspector import InspectionData, inspect_url
from app.services.rate_limit import rate_limit

router = APIRouter(prefix="/inspections", tags=["inspections"])


def serialize(inspection: Inspection) -> InspectionOut:
    return InspectionOut(
        id=inspection.id,
        canonical_url=inspection.canonical_url,
        platform=inspection.platform,
        engine=inspection.engine,
        media_type=inspection.media_type,
        title=inspection.title,
        caption=inspection.caption,
        thumbnail=inspection.thumbnail,
        duration_seconds=inspection.duration_seconds,
        options=inspection.options,
        assets=inspection.assets,
    )


def store_inspection(db: Session, data: InspectionData) -> Inspection:
    inspection = Inspection(
        canonical_url=data.canonical_url,
        platform=data.platform,
        engine=data.engine,
        media_type=data.media_type,
        title=data.title,
        caption=data.caption,
        thumbnail=data.thumbnail,
        duration_seconds=data.duration_seconds,
        options=data.options,
        assets=data.assets,
        expires_at=datetime.now(UTC) + timedelta(seconds=get_settings().inspection_ttl_seconds),
    )
    db.add(inspection)
    db.commit()
    db.refresh(inspection)
    return inspection


@router.post("", response_model=InspectionOut, status_code=201)
def inspect(payload: InspectRequest, request: Request, db: Session = Depends(get_db)) -> InspectionOut:
    rate_limit(request, "inspect", 30, 600)
    data = inspect_url(payload.url)
    return serialize(store_inspection(db, data))


@router.get("/{inspection_id}", response_model=InspectionOut)
def get_inspection(inspection_id: str, db: Session = Depends(get_db)) -> InspectionOut:
    inspection = db.get(Inspection, inspection_id)
    if not inspection:
        raise api_error(404, "inspection_not_found", "This media inspection no longer exists.")
    return serialize(inspection)
