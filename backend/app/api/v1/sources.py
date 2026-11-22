from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.logging import logger
from app.repositories.source_repo import SourceRepository
from app.schemas.source import SourceOut

router = APIRouter(prefix="/api/v1")


@router.get("/sources", response_model=list[SourceOut])
async def list_sources(
    session: AsyncSession = Depends(get_db),
):
    """Get all enabled sources (public endpoint)."""
    sources = await SourceRepository.get_enabled(session)
    logger.info(f"Listed {len(sources)} enabled sources")
    return sources
