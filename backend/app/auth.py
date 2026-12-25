import base64
import hashlib
import hmac
import json
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi import Depends, Header, HTTPException

from app.config import DATA_DIR, SESSION_ACCESS_TTL_SECONDS, SESSION_REFRESH_TTL_SECONDS
from app.file_persistence import atomic_write_bytes, atomic_write_json, file_lock, read_json, token_digest, utc_now


logger = logging.getLogger(__name__)


class SessionAuthenticationError(ValueError):
    pass


@dataclass(frozen=True)
class AuthenticatedUser:
    id: UUID
    email: str | None
    full_name: str | None
    metadata: dict[str, Any]
    claims: dict[str, Any]


class GuestSessionStore:
    def __init__(self, data_dir: Path | str | None = None) -> None:
        self.data_dir = Path(data_dir or DATA_DIR).expanduser().resolve()
        self.sessions_dir = self.data_dir / "sessions"
        self.locks_dir = self.data_dir / "locks"
        self.secret_path = self.data_dir / "session-signing.key"

    def initialize(self) -> None:
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.locks_dir.mkdir(parents=True, exist_ok=True)
        with file_lock(self.locks_dir / "session-signing-key.lock"):
            if self.secret_path.is_symlink():
                raise SessionAuthenticationError(
                    "The local session signing-key path is unsafe."
                )
            if not self.secret_path.exists():
                atomic_write_bytes(
                    self.secret_path, secrets.token_bytes(32), keep_backup=False
                )
            if len(self.secret_path.read_bytes()) < 32:
                raise SessionAuthenticationError(
                    "The local session signing key is invalid."
                )
            try:
                self.secret_path.chmod(0o600)
            except OSError:
                logger.debug("The current platform does not support private file modes.")

    def _secret(self) -> bytes:
        self.initialize()
        return self.secret_path.read_bytes()

    def _session_path(self, session_id: str) -> Path:
        try:
            normalized = str(UUID(session_id))
        except ValueError as error:
            raise SessionAuthenticationError("Guest session is invalid.") from error
        path = self.sessions_dir / f"{normalized}.json"
        if path.is_symlink():
            raise SessionAuthenticationError("Guest session data is invalid.")
        return path

    @staticmethod
    def _b64(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")

    @staticmethod
    def _unb64(value: str) -> bytes:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

    def _encode(self, payload: dict[str, Any]) -> str:
        header = self._b64(b'{"alg":"HS256","typ":"JWT"}')
        body = self._b64(
            json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        )
        signing_input = f"{header}.{body}".encode("ascii")
        signature = hmac.new(self._secret(), signing_input, hashlib.sha256).digest()
        return f"{header}.{body}.{self._b64(signature)}"

    def _decode(self, token: str, expected_kind: str) -> dict[str, Any]:
        try:
            header, body, signature = token.split(".")
            signing_input = f"{header}.{body}".encode("ascii")
            expected = hmac.new(self._secret(), signing_input, hashlib.sha256).digest()
            if not hmac.compare_digest(self._unb64(signature), expected):
                raise SessionAuthenticationError("Guest session token is invalid.")
            claims = json.loads(self._unb64(body))
            if not isinstance(claims, dict) or claims.get("kind") != expected_kind:
                raise SessionAuthenticationError("Guest session token is invalid.")
            if int(claims.get("exp", 0)) <= int(datetime.now(timezone.utc).timestamp()):
                raise SessionAuthenticationError("Guest session has expired.")
            claims["sid"] = str(UUID(str(claims["sid"])))
            claims["sub"] = str(UUID(str(claims["sub"])))
            return claims
        except SessionAuthenticationError:
            raise
        except (ValueError, KeyError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as error:
            raise SessionAuthenticationError("Guest session token is invalid.") from error

    def _issue(
        self, session_id: str, owner_id: str, version: int, kind: str, ttl: int
    ) -> str:
        now = int(datetime.now(timezone.utc).timestamp())
        return self._encode(
            {
                "sid": session_id,
                "sub": owner_id,
                "kind": kind,
                "ver": version,
                "iat": now,
                "exp": now + ttl,
            }
        )

    @staticmethod
    def _response(
        access_token: str,
        refresh_token: str,
        owner_id: str,
        access_ttl: int,
        profile: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        user = {"id": owner_id, "is_guest": True, "is_anonymous": True}
        if profile:
            user["full_name"] = profile.get("full_name")
            user["profile_data"] = profile.get("profile_data", {})
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "expires_in": access_ttl,
            "token_type": "bearer",
            "user": user,
        }

    def create_guest(self) -> dict[str, Any]:
        self.initialize()
        session_id = str(uuid4())
        owner_id = str(uuid4())
        version = 1
        refresh_token = self._issue(
            session_id,
            owner_id,
            version,
            "refresh",
            SESSION_REFRESH_TTL_SECONDS,
        )
        now = datetime.now(timezone.utc).timestamp()
        record = {
            "session_id": session_id,
            "user_id": owner_id,
            "created_at": utc_now(),
            "refresh_expires_at": now + SESSION_REFRESH_TTL_SECONDS,
            "refresh_token_hash": token_digest(refresh_token),
            "version": version,
            "revoked": False,
            "profile": {"full_name": None, "profile_data": {}},
        }
        with file_lock(self.locks_dir / f"session-{session_id}.lock"):
            atomic_write_json(self._session_path(session_id), record)
        access_token = self._issue(
            session_id,
            owner_id,
            version,
            "access",
            SESSION_ACCESS_TTL_SECONDS,
        )
        return self._response(
            access_token,
            refresh_token,
            owner_id,
            SESSION_ACCESS_TTL_SECONDS,
        )

    def verify_access_token(self, token: str) -> AuthenticatedUser:
        claims = self._decode(token, "access")
        path = self._session_path(claims["sid"])
        record = read_json(path)
        if (
            not isinstance(record, dict)
            or record.get("revoked") is True
            or record.get("user_id") != claims["sub"]
            or record.get("version") != claims.get("ver")
            or float(record.get("refresh_expires_at", 0))
            <= datetime.now(timezone.utc).timestamp()
        ):
            raise SessionAuthenticationError("Guest session is invalid or expired.")
        profile = record.get("profile")
        profile = profile if isinstance(profile, dict) else {}
        metadata = profile.get("profile_data")
        metadata = metadata if isinstance(metadata, dict) else {}
        full_name = profile.get("full_name")
        return AuthenticatedUser(
            id=UUID(claims["sub"]),
            email=None,
            full_name=full_name if isinstance(full_name, str) else None,
            metadata=metadata,
            claims=claims,
        )

    def refresh(self, refresh_token: str) -> dict[str, Any]:
        claims = self._decode(refresh_token, "refresh")
        path = self._session_path(claims["sid"])
        with file_lock(self.locks_dir / f"session-{claims['sid']}.lock"):
            record = read_json(path)
            if (
                not isinstance(record, dict)
                or record.get("revoked") is True
                or record.get("user_id") != claims["sub"]
                or record.get("version") != claims.get("ver")
                or float(record.get("refresh_expires_at", 0))
                <= datetime.now(timezone.utc).timestamp()
                or not hmac.compare_digest(
                    str(record.get("refresh_token_hash", "")),
                    token_digest(refresh_token),
                )
            ):
                raise SessionAuthenticationError(
                    "Refresh token is invalid, expired, or already used."
                )
            version = int(record["version"]) + 1
            next_refresh = self._issue(
                claims["sid"],
                claims["sub"],
                version,
                "refresh",
                SESSION_REFRESH_TTL_SECONDS,
            )
            record["version"] = version
            record["refresh_expires_at"] = (
                datetime.now(timezone.utc).timestamp() + SESSION_REFRESH_TTL_SECONDS
            )
            record["refresh_token_hash"] = token_digest(next_refresh)
            record["last_refreshed_at"] = utc_now()
            atomic_write_json(path, record)
            next_access = self._issue(
                claims["sid"],
                claims["sub"],
                version,
                "access",
                SESSION_ACCESS_TTL_SECONDS,
            )
            profile = record.get("profile")
            return self._response(
                next_access,
                next_refresh,
                claims["sub"],
                SESSION_ACCESS_TTL_SECONDS,
                profile if isinstance(profile, dict) else None,
            )

    def revoke(self, user: AuthenticatedUser) -> None:
        session_id = str(user.claims.get("sid", ""))
        path = self._session_path(session_id)
        with file_lock(self.locks_dir / f"session-{session_id}.lock"):
            record = read_json(path)
            if not isinstance(record, dict) or record.get("user_id") != str(user.id):
                raise SessionAuthenticationError("Guest session is invalid.")
            record["revoked"] = True
            record["revoked_at"] = utc_now()
            atomic_write_json(path, record)

    def update_profile(
        self, user: AuthenticatedUser, changes: dict[str, Any]
    ) -> dict[str, Any]:
        session_id = str(user.claims.get("sid", ""))
        path = self._session_path(session_id)
        with file_lock(self.locks_dir / f"session-{session_id}.lock"):
            record = read_json(path)
            if not isinstance(record, dict) or record.get("user_id") != str(user.id):
                raise SessionAuthenticationError("Guest session is invalid.")
            profile = record.get("profile")
            profile = profile if isinstance(profile, dict) else {}
            profile.update(changes)
            record["profile"] = profile
            atomic_write_json(path, record)
            return {
                "id": str(user.id),
                "email": None,
                "full_name": profile.get("full_name"),
                "profile_data": profile.get("profile_data", {}),
                "created_at": record.get("created_at"),
                "updated_at": utc_now(),
            }

    def get_profile(self, user: AuthenticatedUser) -> dict[str, Any]:
        session_id = str(user.claims.get("sid", ""))
        record = read_json(self._session_path(session_id))
        if not isinstance(record, dict) or record.get("user_id") != str(user.id):
            raise SessionAuthenticationError("Guest session is invalid.")
        profile = record.get("profile")
        profile = profile if isinstance(profile, dict) else {}
        return {
            "id": str(user.id),
            "email": None,
            "full_name": profile.get("full_name"),
            "profile_data": profile.get("profile_data", {}),
            "created_at": record.get("created_at"),
            "updated_at": record.get("last_refreshed_at") or record.get("created_at"),
        }


session_store = GuestSessionStore()


def verify_access_token(token: str) -> AuthenticatedUser:
    return session_store.verify_access_token(token)


def get_optional_current_user(
    authorization: str | None = Header(default=None),
) -> AuthenticatedUser | None:
    if authorization is None:
        return None
    scheme, separator, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not separator or not token.strip():
        raise HTTPException(status_code=401, detail="A valid bearer token is required.")
    try:
        return verify_access_token(token.strip())
    except SessionAuthenticationError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error


def get_current_user(
    user: AuthenticatedUser | None = Depends(get_optional_current_user),
) -> AuthenticatedUser:
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication is required.")
    return user
