from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from app.config import settings
import ssl
from pathlib import Path
from sqlalchemy.engine import make_url

# Configure engine arguments based on DB driver
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

url = settings.DATABASE_URL
options = {}
if settings.CLOUD_PILOT:
    url = make_url(settings.SUPABASE_DB_URL).set(drivername="postgresql+asyncpg")
    url = url.difference_update_query(["sslmode", "ssl"])
    tls = ssl.create_default_context()
    tls.load_verify_locations(cafile=str(Path(__file__).resolve().parents[1] / "supabase-ca.crt"))
    connect_args = {"ssl": tls}
    options = {"pool_size": 3, "max_overflow": 1, "pool_pre_ping": True,
               "execution_options": {"schema_translate_map": {None: "repolens_private"}}}

engine = create_async_engine(
    url,
    hide_parameters=True,
    **options,
    echo=False,
    connect_args=connect_args
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False
)

Base = declarative_base()

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency for providing database session to FastAPI endpoints"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
