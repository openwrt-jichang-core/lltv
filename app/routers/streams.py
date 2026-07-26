import asyncio
import httpx
import json
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from urllib.parse import urljoin, quote

from app.database import get_db
from app.models import StreamSource
from app.schemas import StreamCreate, StreamUpdate, StreamResponse, SignedStreamResponse
from app.services.signer import stream_signer
from app.services.hls_proxy import rewrite_m3u8_content
from app.services.auth import get_current_active_admin
from app.config import settings

router = APIRouter(prefix="/api", tags=["streams"])

# ── CRUD ─────────────────────────────────────────
@router.post("/streams", response_model=StreamResponse, status_code=201)
async def create_stream(
    stream: StreamCreate,
    db: Session = Depends(get_db),
    _ = Depends(get_current_active_admin)
):
    db_stream = StreamSource(**stream.model_dump())
    db.add(db_stream); db.commit(); db.refresh(db_stream)
    return db_stream

@router.get("/streams", response_model=list[StreamResponse])
async def list_streams(
    active_only: bool = True,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    query = db.query(StreamSource)
    if active_only: query = query.filter(StreamSource.is_active == True)
    return query.offset(skip).limit(limit).all()

@router.get("/streams/{stream_id}", response_model=StreamResponse)
async def get_stream(stream_id: int, db: Session = Depends(get_db)):
    s = db.query(StreamSource).filter(StreamSource.id == stream_id).first()
    if not s: raise HTTPException(status_code=404, detail="Stream not found")
    return s

@router.put("/streams/{stream_id}", response_model=StreamResponse)
async def update_stream(
    stream_id: int,
    update: StreamUpdate,
    db: Session = Depends(get_db),
    _ = Depends(get_current_active_admin)
):
    s = db.query(StreamSource).filter(StreamSource.id == stream_id).first()
    if not s: raise HTTPException(status_code=404, detail="Stream not found")
    for field, value in update.model_dump(exclude_unset=True).items():
        setattr(s, field, value)
    db.commit(); db.refresh(s); return s

@router.delete("/streams/{stream_id}", status_code=204)
async def delete_stream(
    stream_id: int,
    db: Session = Depends(get_db),
    _ = Depends(get_current_active_admin)
):
    s = db.query(StreamSource).filter(StreamSource.id == stream_id).first()
    if not s: raise HTTPException(status_code=404, detail="Stream not found")
    db.delete(s); db.commit(); return

# ── 签名播放 URL ──────────────────────────────────
import time

@router.get("/streams/{stream_id}/play", response_model=SignedStreamResponse)
async def get_playback_url(
    stream_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    s = db.query(StreamSource).filter(StreamSource.id == stream_id, StreamSource.is_active == True).first()
    if not s: raise HTTPException(status_code=404, detail="Stream not found or inactive")
    
    base = f"{request.base_url}api/proxy/stream"
    signed = stream_signer.create_signed_url(stream_id, base)
    return SignedStreamResponse(
        stream_id=s.id, title=s.title, cover_url=s.cover_url,
        signed_url=signed, expires_at=int(time.time()) + settings.signature_ttl
    )

# ── 核心反向代理流中转（已重写 HLS 解析）──────────────
@router.get("/proxy/stream")
async def proxy_stream(request: Request, db: Session = Depends(get_db)):
    token = request.query_params.get("token")
    if not token: raise HTTPException(status_code=400, detail="Missing token")
    
    sig = stream_signer.decode_token(token)
    if not sig: raise HTTPException(status_code=403, detail="Invalid or expired signature")
    
    s = db.query(StreamSource).filter(StreamSource.id == sig["stream_id"], StreamSource.is_active == True).first()
    if not s: raise HTTPException(status_code=404, detail="Stream not found")
    
    headers = {
        "User-Agent": request.headers.get("user-agent", "SecureStreamVMS/1.0"),
        "Accept": "*/*", "Accept-Encoding": "gzip, deflate, br", "Connection": "keep-alive",
    }
    if s.custom_headers:
        try: headers.update(json.loads(s.custom_headers))
        except json.JSONDecodeError: pass
    
    async with httpx.AsyncClient(timeout=settings.proxy_timeout, follow_redirects=True, http2=True) as client:
        resp = await client.get(s.stream_url, headers=headers)
        if resp.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"Upstream error: {resp.status_code}")
        
        content_type = resp.headers.get("content-type", "")
        body = resp.content
        
        # ── HLS 智能解析与 URI 重写 ──────────────────
        if s.stream_type == "hls" or ".m3u8" in s.stream_url:
            is_m3u8_text = False
            # 如果 Content-Type 是文本/m3u8，或 body 看起来像 m3u8
            if any(t in content_type.lower() for t in ["mpegurl", "application/vnd.apple.mpegurl", "text/plain"]):
                is_m3u8_text = True
            elif body.startswith(b"#EXTM3U") or b"#EXT-X-STREAM-INF" in body[:1024]:
                is_m3u8_text = True
            
            if is_m3u8_text:
                text = body.decode('utf-8', errors='replace')
                # 构建代理基地址：用于重写内部 .ts/.m3u8 URI
                proxy_segment_base = f"{request.base_url}api/proxy/segment"
                rewritten = rewrite_m3u8_content(text, s.stream_url, proxy_segment_base, token)
                body = rewritten.encode('utf-8')
                content_type = "application/vnd.apple.mpegurl"
        
        # 直接返回（二进制或已重写的文本）
        from starlette.responses import Response as StarletteResponse
        return StarletteResponse(
            content=body,
            status_code=200,
            media_type=content_type or "application/octet-stream",
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Expose-Headers": "Content-Length",
                "Cache-Control": "no-cache",
            }
        )

# ── 片段级代理（.ts / .m4s / .key 等）───────────────
@router.get("/proxy/segment")
async def proxy_segment(
    request: Request,
    target_url: str = Query(...),
    token: str = Query(None),
    db: Session = Depends(get_db)
):
    """
    代理单个 HLS 片段/密钥/子列表。
    可选 token 验证（如果提供了 token，则校验签名）。
    """
    # 验证 token（如果提供）
    stream = None
    if token:
        sig = stream_signer.decode_token(token)
        if sig:
            stream = db.query(StreamSource).filter(
                StreamSource.id == sig["stream_id"],
                StreamSource.is_active == True
            ).first()
    
    headers = {
        "User-Agent": request.headers.get("user-agent", "SecureStreamVMS/1.0"),
        "Accept": "*/*", "Accept-Encoding": "gzip, deflate, br", "Connection": "keep-alive",
    }
    if stream and stream.custom_headers:
        try: headers.update(json.loads(stream.custom_headers))
        except json.JSONDecodeError: pass
    
    async with httpx.AsyncClient(timeout=30, follow_redirects=True, http2=True) as client:
        resp = await client.get(target_url, headers=headers)
        if resp.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"Upstream error: {resp.status_code}")
        
        content_type = resp.headers.get("content-type", "application/octet-stream")
        body = resp.content
        
        # ── 子 m3u8 递归重写 ──────────────────────
        if ".m3u8" in target_url or body.startswith(b"#EXTM3U") or b"#EXT-X-STREAM-INF" in body[:1024]:
            proxy_segment_base = f"{request.base_url}api/proxy/segment"
            text = body.decode('utf-8', errors='replace')
            rewritten = rewrite_m3u8_content(text, target_url, proxy_segment_base, token or "")
            body = rewritten.encode('utf-8')
            content_type = "application/vnd.apple.mpegurl"
        
        from starlette.responses import Response as StarletteResponse
        return StarletteResponse(
            content=body,
            status_code=200,
            media_type=content_type,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "no-cache",
            }
        )

# ── 保留向后兼容的 direct proxy ───────────────────
@router.get("/proxy/direct")
async def proxy_direct(
    url: str = Query(...),
    referer: str = Query(None),
    ua: str = Query(None)
):
    headers = {"User-Agent": ua or "SecureStreamVMS/1.0", "Accept": "*/*"}
    if referer: headers["Referer"] = referer
    
    async def gen():
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            async with client.stream("GET", url, headers=headers) as resp:
                async for chunk in resp.aiter_bytes(8192): yield chunk
    
    return StreamingResponse(gen(), media_type="video/MP2T",
        headers={"Access-Control-Allow-Origin": "*"})
