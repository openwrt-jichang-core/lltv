from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from app.config import settings
import os

# 提取实际文件路径，去掉 sqlite:/// 前缀
db_url = settings.database_url
if db_url.startswith("sqlite:///"):
    db_path = db_url[len("sqlite://"):]  # 保留前导 /，如 /app/data/streams.db
else:
    db_path = db_url

# 确保父目录存在（安全处理 read_only 环境）
parent_dir = os.path.dirname(db_path)
if parent_dir and not os.path.exists(parent_dir):
    try:
        os.makedirs(parent_dir, exist_ok=True)
    except OSError:
        pass  # 可能为 read-only，由运行时 volume 挂载保证目录存在

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
    echo=False
)

# WAL 模式，提升并发性能
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_conn, connection_record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
