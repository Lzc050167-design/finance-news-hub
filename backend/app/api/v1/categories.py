from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.logging import logger
from app.repositories.category_repo import CategoryRepository
from app.schemas.category import CategoryOut

router = APIRouter(prefix="/api/v1")


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(
    session: AsyncSession = Depends(get_db),
):
    """Get all categories."""
    categories = await CategoryRepository.get_all(session)
    logger.info(f"Listed {len(categories)} categories")
    return categories
