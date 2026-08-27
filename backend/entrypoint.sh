#!/bin/sh
set -e

echo "Initializing database migrations..."
cd /app

# Check if alembic_version table exists. If tables were created by create_all
# in a previous deployment, alembic_version won't exist yet and `alembic upgrade`
# would fail trying to re-create existing tables. Stamp first to sync state.
python -c "
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.core.config import settings

async def check():
    engine = create_async_engine(settings.database_url)
    async with engine.connect() as conn:
        result = await conn.execute(text(
            \"SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name = 'alembic_version'\"
        ))
        exists = result.scalar() > 0
    await engine.dispose()
    print('alembic_version exists' if exists else 'alembic_version missing')
    exit(0 if exists else 1)

asyncio.run(check())
" && echo "Alembic tracking table found, running migrations..." \
  && alembic upgrade head \
  || {
    echo "Stamping alembic_version at head (tables may already exist)..."
    alembic stamp head
    echo "Running migrations from current head..."
    alembic upgrade head || {
        echo "Warning: Alembic upgrade failed, falling back to create_all..."
        python -c "
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from app.core.config import settings
from app.core.database import Base
from app.models import user, news, source, category, comment, agent_session, agent_message, crawl_task, follow, message, news_view

async def init_db():
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
    print('Database tables ensured via create_all fallback.')

asyncio.run(init_db())
"
    }
}

echo "Starting application..."
exec "$@"
