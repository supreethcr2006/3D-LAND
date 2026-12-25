from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException
from jwt import PyJWKClient

from app.config import get_persistence_settings


_ASYMMETRIC_ALGORITHMS = frozenset({"ES256", "RS256", "EdDSA"})


@dataclass(frozen=True)
class AuthenticatedUser:
    id: UUID
    email: str | None
    full_name: str | None
    metadata: dict[str, Any]
    claims: dict[str, Any]


@lru_cache(maxsize=4)
def _jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(url, timeout=5, cache_keys=True)


def verify_access_token(token: str) -> AuthenticatedUser:
    settings = get_persistence_settings()
    if not settings.supabase_url or not settings.supabase_jwt_issuer:
        raise RuntimeError("Supabase JWT verification is not configured.")

    try:
        header = jwt.get_unverified_header(token)
        algorithm = header.get("alg")
        if algorithm == "HS256":
            if not settings.supabase_jwt_secret:
                raise jwt.InvalidKeyError(
                    "The legacy HS256 JWT secret is not configured."
                )
            signing_key: Any = settings.supabase_jwt_secret
        elif algorithm in _ASYMMETRIC_ALGORITHMS:
            jwks_url = f"{settings.supabase_url}/auth/v1/.well-known/jwks.json"
            signing_key = _jwks_client(jwks_url).get_signing_key_from_jwt(token).key
        else:
            raise jwt.InvalidAlgorithmError("Unsupported JWT signing algorithm.")

        claims = jwt.decode(
            token,
            signing_key,
            algorithms=[algorithm],
            audience=settings.supabase_jwt_audience,
            issuer=settings.supabase_jwt_issuer,
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
        user_id = UUID(claims["sub"])
    except jwt.PyJWKClientConnectionError as error:
        raise ConnectionError("Supabase signing keys are unavailable.") from error
    except (jwt.PyJWKClientError, jwt.InvalidTokenError, ValueError, KeyError) as error:
        raise ValueError("The bearer token is invalid or expired.") from error

    user_metadata = claims.get("user_metadata")
    if not isinstance(user_metadata, dict):
        user_metadata = {}
    full_name = user_metadata.get("full_name") or user_metadata.get("name")
    email = claims.get("email")
    return AuthenticatedUser(
        id=user_id,
        email=email if isinstance(email, str) else None,
        full_name=full_name if isinstance(full_name, str) else None,
        metadata=user_metadata,
        claims=claims,
    )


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
    except RuntimeError as error:
        raise HTTPException(
            status_code=503, detail="Supabase authentication is not configured."
        ) from error
    except ConnectionError as error:
        raise HTTPException(
            status_code=503, detail="Unable to validate credentials with Supabase."
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error


def get_current_user(
    user: AuthenticatedUser | None = Depends(get_optional_current_user),
) -> AuthenticatedUser:
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication is required.")
    return user
