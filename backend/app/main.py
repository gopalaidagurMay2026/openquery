import logging
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

# Load .env file into OS environment so providers can read keys via os.getenv()
load_dotenv(Path(__file__).parent.parent / ".env")

from app.core.config import settings
from app.api import query, user, health, discovery, admin, conversations, openai_compat, keys, agent, jobs, studio
from app.services.key_watchdog import get_key_watchdog
from app.services.job_monitor import get_job_monitor
from app.services.scheduler import get_studio_scheduler
import app.models  # noqa: F401 — register SQLAlchemy models with Base.metadata

logger = logging.getLogger(__name__)

db_available = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    global db_available
    # Startup - try to connect to database, but don't fail if unavailable
    try:
        from app.core.database import engine, Base
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        db_available = True
        logger.info("Database connected successfully")
    except Exception as e:
        db_available = False
        logger.warning(f"Database not available: {e}. Running without persistence.")

    # Start periodic 6h key watchdog, 5m job monitor, and 4h/12h studio schedulers
    watchdog = get_key_watchdog()
    watchdog.start_periodic_loop(interval_seconds=21_600)
    job_monitor = get_job_monitor()
    job_monitor.start_periodic_loop(interval_seconds=300)
    scheduler = get_studio_scheduler()
    scheduler.start()

    yield
    await watchdog.stop_periodic_loop()
    await job_monitor.stop_periodic_loop()
    await scheduler.stop()
    # Shutdown
    if db_available:
        from app.core.database import engine
        await engine.dispose()


app = FastAPI(
    title="AI Query Router API",
    description="One query, best AI, fair price",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(health.router, tags=["health"])
app.include_router(query.router, prefix="/api", tags=["query"])
app.include_router(user.router, prefix="/api", tags=["user"])
app.include_router(conversations.router, tags=["conversations"])
app.include_router(discovery.router, tags=["discovery"])
app.include_router(admin.router, tags=["admin"])
app.include_router(openai_compat.router, tags=["openai-compat"])
app.include_router(keys.router, tags=["keys"])
app.include_router(agent.router, tags=["agent"])
app.include_router(jobs.router, tags=["jobs"])
app.include_router(studio.router, tags=["studio"])


@app.get("/")
async def root():
    return {"message": "AI Query Router API", "version": "1.0.0"}
