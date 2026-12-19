import os
from secrets import token_urlsafe
from pydantic import Field, model_validator
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    APP_ENV: str = "development"
    SECRET_KEY: str = Field(default_factory=lambda: token_urlsafe(48), min_length=32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    
    DATABASE_URL: str = "sqlite+aiosqlite:///./codechat.db"
    CLOUD_PILOT: bool = False
    ONNX_MODEL_DIR: str = ""
    SUPABASE_DB_URL: str = Field(default="", repr=False)
    
    STORAGE_DIR: str = "./data/repos"
    CHROMA_PERSIST_DIR: str = "./data/chroma"
    
    EMBEDDING_MODEL_NAME: str = "all-MiniLM-L6-v2"
    
    # LLM Provider settings: 'gemini' | 'groq' | 'ollama'
    LLM_PROVIDER: str = "local"
    GEMINI_API_KEY: str = ""
    REMOTE_EMBEDDINGS: bool = False
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-2"
    GEMINI_MODEL: str = "gemini-2.5-flash"
    
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-20b"
    
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "codellama:7b"

    @model_validator(mode="after")
    def production_configuration(self):
        if self.CLOUD_PILOT and not (self.SUPABASE_DB_URL and self.ONNX_MODEL_DIR):
            raise ValueError("Cloud pilot requires a persistent Postgres connection and ONNX weights")
        if self.APP_ENV.lower() == "production":
            if "SECRET_KEY" not in self.model_fields_set:
                raise ValueError("Set a persistent SECRET_KEY for production")
            if "*" in self.cors_origins:
                raise ValueError("Use exact production CORS origins")
        return self

    @property
    def cors_origins(self) -> List[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()

# Ensure directories exist
os.makedirs(settings.STORAGE_DIR, exist_ok=True)
os.makedirs(settings.CHROMA_PERSIST_DIR, exist_ok=True)
