from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    # App
    APP_NAME: str = "AI Query Router"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    
    # CORS
    CORS_ORIGINS: List[str] = ["*"]
    
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/aiqueryrouter"
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379"
    
    # Authentication
    CLERK_SECRET_KEY: str = ""
    CLERK_DOMAIN: str = ""          # e.g. "your-app.clerk.accounts.dev"
    CLERK_FRONTEND_API: str = ""    # e.g. "pk_test_your-publishable-key"
    JWT_SECRET: str = "your-secret-key"
    
    # AI Providers
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GOOGLE_AI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    
    # Monitoring
    SENTRY_DSN: str = ""
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"


settings = Settings()
