import secrets
import string
from datetime import datetime
from urllib.parse import urlparse

from sqlalchemy import func, or_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Link

_BASE62 = string.ascii_letters + string.digits


class LinkNotFound(Exception):
    pass


class LinkExpired(Exception):
    pass


def validate_url(url: str) -> str:
    if len(url) > 2048:
        raise ValueError("URL exceeds 2048 characters")
    if any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise ValueError("URL contains whitespace or control characters")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL must use http or https")
    return url


def generate_code() -> str:
    return "".join(secrets.choice(_BASE62) for _ in range(7))


def create_link(
    session: Session, target_url: str, expires_at: datetime | None = None
) -> Link:
    for _ in range(3):
        link = Link(
            code=generate_code(), target_url=target_url, expires_at=expires_at
        )
        session.add(link)
        try:
            session.commit()
            return link
        except IntegrityError:
            session.rollback()
    raise RuntimeError("Could not generate a unique code")


def get_link(session: Session, code: str) -> Link | None:
    return session.get(Link, code)


def resolve_link(session: Session, code: str) -> str:
    # Single atomic statement: expire check + click increment.
    row = session.execute(
        update(Link)
        .where(
            Link.code == code,
            or_(Link.expires_at.is_(None), Link.expires_at > func.now()),
        )
        .values(click_count=Link.click_count + 1)
        .returning(Link.target_url)
    ).first()
    session.commit()
    if row is not None:
        return row[0]
    if session.get(Link, code) is not None:
        raise LinkExpired
    raise LinkNotFound
