from sqlalchemy import Column, Integer, String, DateTime, Text, Boolean
from sqlalchemy.sql import func
from app.database import Base


class StreamSource(Base):
    __tablename__ = "stream_sources"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    cover_url = Column(String(512), nullable=True)
    stream_url = Column(String(512), nullable=False)   # 合作方授权直链
    stream_type = Column(String(10), default="hls")    # hls | mp4
    is_active = Column(Boolean, default=True)
    custom_headers = Column(Text, nullable=True)       # JSON 格式自定义请求头
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class AdConfig(Base):
    __tablename__ = "ad_configs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    ad_type = Column(String(20), default="preroll")      # preroll | overlay
    media_type = Column(String(20), default="image")      # image | video
    media_url = Column(String(512), nullable=False)
    click_url = Column(String(512), nullable=True)
    countdown_seconds = Column(Integer, default=15)
    width = Column(Integer, default=0)
    height = Column(Integer, default=0)
    js_script = Column(Text, nullable=True)               # 第三方广告联盟 JS 插槽
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    is_admin = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
