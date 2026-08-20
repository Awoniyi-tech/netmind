from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    google_api_key: str
    redis_url: str = "redis://localhost:6379"
    chroma_path: str = "./data/chroma_db"
    markdown_dir: str = "./docs/markdown"
    exports_dir: str = "./data/exports"
    cache_dir: str = "./data/cache"
    embedding_model: str = "all-MiniLM-L6-v2"
    llm_model: str = "gemini-2.5-flash"
    llm_temperature: float = 0.1
    chunk_size: int = 1000
    chunk_overlap: int = 200
    retrieval_k: int = 8
    max_upload_mb: int = 10
    rate_limit_per_min: int = 20

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

SUPPORTED_VENDORS = ["huawei", "cisco", "juniper", "mikrotik", "all"]

DOC_TYPES = ["certification", "device_manual", "rfc", "user_upload"]

VENDOR_COLORS = {
    "huawei": "#CF0A2C",
    "cisco":  "#1BA0D7",
    "juniper": "#84BD00",
    "mikrotik": "#FF6600",
    "all": "#6366F1",
}
