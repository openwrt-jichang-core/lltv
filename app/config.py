from pydantic_settings import BaseSettings
from pathlib import Path

class Settings(BaseSettings):
    app_name: str = "Secure Stream VMS"
    version: str = "1.0.0"
    debug: bool = False
    
    # Security
    secret_key: str = "your-secret-key-change-in-production-min-32-chars-long!"
    token_expire_minutes: int = 60
    signature_ttl: int = 300  # Stream signature valid for 5 minutes
    
    # Database
    database_url: str = "sqlite:////app/data/streams.db"
    
    # Stream proxy
    proxy_buffer_size: int = 8192
    proxy_timeout: int = 30
    
    # Ad config
    ad_countdown_seconds: int = 15
    
    class Config:
        env_file = ".env"

settings = Settings()
