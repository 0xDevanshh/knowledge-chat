import uuid

from fastapi import Header, HTTPException


def parse_user_id(value: str) -> str:
    """Canonical lowercase UUID, or 400."""
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise HTTPException(status_code=400, detail="X-User-Id header must be a valid UUID.") from None


def get_user_id(x_user_id: str | None = Header(default=None, alias="X-User-Id")) -> str:
    """The caller's anonymous id, sent by the frontend on every request.

    Required and must be a UUID; returned in canonical lowercase form so the
    same id always matches the rows it owns.
    """
    if not x_user_id:
        raise HTTPException(status_code=400, detail="Missing X-User-Id header.")
    return parse_user_id(x_user_id)


def get_optional_user_id(x_user_id: str | None = Header(default=None, alias="X-User-Id")) -> str | None:
    """Like get_user_id, but a missing header is allowed (None) for endpoints
    that still accept a legacy `user_id` in the body. A present header must
    still be a valid UUID."""
    return parse_user_id(x_user_id) if x_user_id else None
