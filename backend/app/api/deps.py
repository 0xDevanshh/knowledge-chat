import uuid

from fastapi import Header, HTTPException


def get_user_id(x_user_id: str | None = Header(default=None, alias="X-User-Id")) -> str:
    """The caller's anonymous id, sent by the frontend on every request.

    Required and must be a UUID; returned in canonical lowercase form so the
    same id always matches the rows it owns.
    """
    if not x_user_id:
        raise HTTPException(status_code=400, detail="Missing X-User-Id header.")
    try:
        return str(uuid.UUID(x_user_id))
    except ValueError:
        raise HTTPException(status_code=400, detail="X-User-Id header must be a valid UUID.") from None
