from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.auth import (
    AuthenticatedUser,
    SessionAuthenticationError,
    get_current_user,
    session_store,
)
from app.config import (
    GUEST_SESSION_CREATE_LIMIT,
    GUEST_SESSION_CREATE_WINDOW_SECONDS,
)


router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
_attempts: dict[str, deque[float]] = defaultdict(deque)
_attempts_lock = Lock()


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=4096)


def _check_guest_creation_rate(request: Request) -> None:
    client = request.client
    address = client.host if client else "unknown"
    now = monotonic()
    with _attempts_lock:
        recent = _attempts[address]
        cutoff = now - GUEST_SESSION_CREATE_WINDOW_SECONDS
        while recent and recent[0] <= cutoff:
            recent.popleft()
        if len(recent) >= GUEST_SESSION_CREATE_LIMIT:
            raise HTTPException(
                status_code=429,
                detail="Too many guest sessions were created. Retry shortly.",
                headers={"Retry-After": str(GUEST_SESSION_CREATE_WINDOW_SECONDS)},
            )
        recent.append(now)


@router.post("/guest", status_code=status.HTTP_201_CREATED)
def create_guest_session(request: Request) -> dict:
    _check_guest_creation_rate(request)
    return session_store.create_guest()


@router.post("/refresh")
def refresh_guest_session(request: RefreshRequest) -> dict:
    try:
        return session_store.refresh(request.refresh_token)
    except SessionAuthenticationError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def revoke_guest_session(
    user: AuthenticatedUser = Depends(get_current_user),
) -> Response:
    try:
        session_store.revoke(user)
    except SessionAuthenticationError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)
