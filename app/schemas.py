from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

# ── Stream ─────────────────────────────────────
class StreamBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    cover_url: Optional[str] = None
    stream_url: str = Field(..., min_length=10)
    stream_type: str = Field(default="hls", pattern="^(hls|mp4)$")
    custom_headers: Optional[str] = None

class StreamCreate(StreamBase): pass

class StreamUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    cover_url: Optional[str] = None
    stream_url: Optional[str] = Field(None, min_length=10)
    stream_type: Optional[str] = Field(None, pattern="^(hls|mp4)$")
    custom_headers: Optional[str] = None
    is_active: Optional[bool] = None

class StreamResponse(StreamBase):
    id: int
    is_active: bool
    created_at: Optional[datetime] = None
    class Config: from_attributes = True

class SignedStreamResponse(BaseModel):
    stream_id: int
    title: str
    cover_url: Optional[str] = None
    signed_url: str          # 后端签名的临时播放凭证
    expires_at: int

# ── Ad ─────────────────────────────────────────
class AdBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    ad_type: str = Field(default="preroll", pattern="^(preroll|overlay)$")
    media_type: str = Field(default="image", pattern="^(image|video)$")
    media_url: str = Field(..., min_length=10)
    click_url: Optional[str] = None
    countdown_seconds: int = Field(default=15, ge=1, le=60)
    width: int = Field(default=0, ge=0)
    height: int = Field(default=0, ge=0)
    js_script: Optional[str] = None

class AdCreate(AdBase): pass

class AdUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    media_type: Optional[str] = Field(None, pattern="^(image|video)$")
    media_url: Optional[str] = Field(None, min_length=10)
    click_url: Optional[str] = None
    countdown_seconds: Optional[int] = Field(None, ge=1, le=60)
    width: Optional[int] = Field(None, ge=0)
    height: Optional[int] = Field(None, ge=0)
    js_script: Optional[str] = None
    is_active: Optional[bool] = None

class AdResponse(AdBase):
    id: int
    is_active: bool
    created_at: Optional[datetime] = None
    class Config: from_attributes = True

class AdPlaybackConfig(BaseModel):
    media_type: str
    media_url: str
    click_url: Optional[str] = None
    countdown_seconds: int
    width: int
    height: int
    js_script: Optional[str] = None

# ── Auth ───────────────────────────────────────
class Token(BaseModel):
    access_token: str
    token_type: str

class UserLogin(BaseModel):
    username: str
    password: str

class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6)
    is_admin: bool = False

class UserResponse(BaseModel):
    id: int
    username: str
    is_admin: bool
    is_active: bool
    created_at: Optional[datetime] = None
    class Config: from_attributes = True
