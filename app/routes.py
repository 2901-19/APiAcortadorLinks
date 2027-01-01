from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import service
from app.config import settings
from app.db import get_session
from app.schemas import LinkCreate, LinkInfo, LinkResponse

router = APIRouter()


@router.get("/healthz")
def healthz(session: Session = Depends(get_session)):
    try:
        session.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "error"})
    return {"status": "ok"}


@router.post("/api/links", status_code=201, response_model=LinkResponse)
def create_link(payload: LinkCreate, session: Session = Depends(get_session)):
    link = service.create_link(session, payload.target_url, payload.expires_at)
    return LinkResponse(
        code=link.code,
        short_url=f"{settings.base_url.rstrip('/')}/{link.code}",
        target_url=link.target_url,
        created_at=link.created_at,
        expires_at=link.expires_at,
    )


@router.get("/api/links/{code}", response_model=LinkInfo)
def get_link(code: str, session: Session = Depends(get_session)):
    link = service.get_link(session, code)
    if link is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return link


@router.get("/{code}")
def redirect(code: str, session: Session = Depends(get_session)):
    try:
        target_url = service.resolve_link(session, code)
    except service.LinkExpired:
        raise HTTPException(status_code=410, detail="Link expired")
    except service.LinkNotFound:
        raise HTTPException(status_code=404, detail="Link not found")
    return RedirectResponse(url=target_url, status_code=302)
