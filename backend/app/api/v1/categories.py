from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.logging import logger
from app.repositories.category_repo import CategoryRepository
from app.schemas.category import CategoryOut

router = APIRouter(prefix="/api/v1")


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(
    response: Response,
    session: AsyncSession = Depends(get_db),
):
    """Get all categories."""
    # Prevent browser/proxy caching — categories change infrequently but
    # stale data causes UI confusion after schema updates.
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"

    categories = await CategoryRepository.get_all(session)
    logger.info(f"Listed {len(categories)} categories")
    return categories
