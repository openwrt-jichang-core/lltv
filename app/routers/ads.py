from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdConfig
from app.schemas import AdCreate, AdUpdate, AdResponse, AdPlaybackConfig
from app.services.auth import get_current_active_admin

router = APIRouter(prefix="/api", tags=["ads"])

# ── Public read ──────────────────────────────────
@router.get("/ads", response_model=list[AdResponse])
async def list_ads(active_only: bool = True, ad_type: str = None, db: Session = Depends(get_db)):
    q = db.query(AdConfig)
    if active_only: q = q.filter(AdConfig.is_active == True)
    if ad_type: q = q.filter(AdConfig.ad_type == ad_type)
    return q.all()

@router.get("/ads/{ad_id}", response_model=AdResponse)
async def get_ad(ad_id: int, db: Session = Depends(get_db)):
    ad = db.query(AdConfig).filter(AdConfig.id == ad_id).first()
    if not ad: raise HTTPException(status_code=404, detail="Ad not found")
    return ad

@router.get("/ads/playback/config", response_model=AdPlaybackConfig)
async def get_playback_ad_config(ad_type: str = "preroll", db: Session = Depends(get_db)):
    ad = db.query(AdConfig).filter(AdConfig.ad_type == ad_type, AdConfig.is_active == True)\
        .order_by(AdConfig.created_at.desc()).first()
    if not ad:
        return AdPlaybackConfig(media_type="image", media_url="", click_url=None,
                                countdown_seconds=15, width=0, height=0, js_script=None)
    return AdPlaybackConfig(media_type=ad.media_type, media_url=ad.media_url,
                            click_url=ad.click_url, countdown_seconds=ad.countdown_seconds,
                            width=ad.width, height=ad.height, js_script=ad.js_script)

# ── Admin write ──────────────────────────────────
@router.post("/ads", response_model=AdResponse, status_code=201)
async def create_ad(ad: AdCreate, db: Session = Depends(get_db), _ = Depends(get_current_active_admin)):
    db_ad = AdConfig(**ad.model_dump())
    db.add(db_ad); db.commit(); db.refresh(db_ad)
    return db_ad

@router.put("/ads/{ad_id}", response_model=AdResponse)
async def update_ad(
    ad_id: int, upd: AdUpdate, db: Session = Depends(get_db),
    _ = Depends(get_current_active_admin)
):
    ad = db.query(AdConfig).filter(AdConfig.id == ad_id).first()
    if not ad: raise HTTPException(status_code=404, detail="Ad not found")
    for f, v in upd.model_dump(exclude_unset=True).items():
        setattr(ad, f, v)
    db.commit(); db.refresh(ad); return ad

@router.delete("/ads/{ad_id}", status_code=204)
async def delete_ad(
    ad_id: int, db: Session = Depends(get_db),
    _ = Depends(get_current_active_admin)
):
    ad = db.query(AdConfig).filter(AdConfig.id == ad_id).first()
    if not ad: raise HTTPException(status_code=404, detail="Ad not found")
    db.delete(ad); db.commit(); return
