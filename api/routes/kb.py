"""Knowledge base routes."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, text, desc
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.ticket import KBArticle, User
from api.routes.auth import get_current_user

router = APIRouter(tags=["kb"])


class KBCreate(BaseModel):
    title: str
    category: Optional[str] = None
    content: str
    tags: Optional[list[str]] = None
    source: str = "manual"


class KBResponse(BaseModel):
    id: int
    title: Optional[str]
    category: Optional[str]
    content: str
    tags: Optional[list[str]]
    source: Optional[str]

    class Config:
        from_attributes = True


@router.post("/", response_model=KBResponse, status_code=201)
async def create_article(req: KBCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    article = KBArticle(**req.model_dump())
    db.add(article)
    await db.flush()
    return article


@router.get("/search", response_model=list[KBResponse])
async def search_kb(q: str = Query(..., min_length=2), db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Full-text search on knowledge base."""
    result = await db.execute(
        select(KBArticle)
        .where(KBArticle.search_vector.op("@@")(text("plainto_tsquery('english', :q)")))
        .params(q=q)
        .limit(10)
    )
    return result.scalars().all()


@router.get("/", response_model=list[KBResponse])
async def list_articles(
    category: Optional[str] = None,
    limit: int = Query(50, le=200),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = select(KBArticle).order_by(desc(KBArticle.created_at)).limit(limit)
    if category:
        q = q.where(KBArticle.category == category)
    result = await db.execute(q)
    return result.scalars().all()
