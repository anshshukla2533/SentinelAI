from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import DATABASE_URL, MAX_ACTIVE_REQUESTS

ENGINE_KWARGS = {"pool_size": MAX_ACTIVE_REQUESTS, "max_overflow": MAX_ACTIVE_REQUESTS}

if DATABASE_URL.startswith("sqlite"):
    # SQLite has one writer at a time. Wait for it instead of failing after 5 seconds.
    ENGINE_KWARGS["connect_args"] = {"check_same_thread": False, "timeout": 30}
else:
    # Replace connections that died while PostgreSQL restarted.
    ENGINE_KWARGS["pool_pre_ping"] = True

engine = create_engine(DATABASE_URL, **ENGINE_KWARGS)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    expire_on_commit=False,
)

