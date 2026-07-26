from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
import os

from app.database import engine, Base, SessionLocal
from app.models import User
from app.services.auth import get_password_hash
from app.routers import streams, ads, auth, admin as admin_router
from app.config import settings

# ── 创建表 ───────────────────────────────────────
Base.metadata.create_all(bind=engine)

# ── 初始化默认管理员 ──────────────────────────────
def init_default_admin():
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == "admin").first()
        if not existing:
            admin = User(
                username="admin",
                hashed_password=get_password_hash("admin123"),
                is_admin=True,
                is_active=True
            )
            db.add(admin)
            db.commit()
            print("✅ Default admin created: admin / admin123")
    finally:
        db.close()

init_default_admin()

# ── FastAPI App ──────────────────────────────────
app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description="Secure Stream Management System - Authorized stream proxy with HLS rewriting",
    docs_url="/api/docs",
    redoc_url="/api/redoc"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(streams.router)
app.include_router(ads.router)
app.include_router(auth.router)
app.include_router(admin_router.router)

# 静态文件
os.makedirs("app/static", exist_ok=True)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

from fastapi.responses import FileResponse

@app.get("/", response_class=FileResponse)
async def root():
    """根路径: 渲染专业的 landing 页面"""
    return FileResponse("app/static/index.html")

@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": settings.version}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
