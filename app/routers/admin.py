from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import StreamSource, AdConfig
from app.services.auth import get_current_active_admin
from app.schemas import StreamResponse
from app.config import settings

router = APIRouter(prefix="/api/admin", tags=["admin"])

@router.get("/stats")
async def get_dashboard_stats(
    current_user = Depends(get_current_active_admin),
    db: Session = Depends(get_db)
):
    """后台仪表盘统计"""
    total_streams = db.query(StreamSource).count()
    active_streams = db.query(StreamSource).filter(StreamSource.is_active == True).count()
    total_ads = db.query(AdConfig).count()
    active_ads = db.query(AdConfig).filter(AdConfig.is_active == True).count()

    return {
        "streams": {"total": total_streams, "active": active_streams},
        "ads": {"total": total_ads, "active": active_ads},
        "version": settings.version
    }


@router.get("/config")
async def get_system_config(
    current_user = Depends(get_current_active_admin),
):
    """暴露系统关键配置 (不暴露完整密钥)"""
    return {
        "secret_key": (settings.secret_key[:4] + "•" * 28 + settings.secret_key[-4:]) if settings.secret_key else None,
        "secret_key_length": len(settings.secret_key) if settings.secret_key else 0,
        "signature_ttl": settings.signature_ttl,
        "ad_countdown_seconds": settings.ad_countdown_seconds,
        "version": settings.version,
        "database_url": "sqlite:////app/data/streams.db",
        "server": "uvicorn + FastAPI",
    }
