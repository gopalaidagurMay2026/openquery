"""
Clerk JWT verification middleware.

Verifies JWTs issued by Clerk using JWKS (JSON Web Key Set).
Falls back to demo mode if CLERK_SECRET_KEY is not configured.
"""

import jwt
import httpx
import time
import os
from typing import Optional
from dataclasses import dataclass
from fastapi import Request, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials


CLERK_JWKS_URL = "https://clerk.your-domain.com/.well-known/jwks.json"  # Override via env
_JWKS_CACHE: dict = {}
_JWKS_CACHE_TIME = 0
_JWKS_CACHE_TTL = 3600  # 1 hour


@dataclass
class AuthUser:
    """Authenticated user from Clerk JWT."""
    clerk_id: str
    email: str
    name: str
    subscription_tier: str = "FREE"


def _get_clerk_domain() -> str:
    """Get Clerk domain from env."""
    return os.getenv("CLERK_DOMAIN", "")


async def _fetch_jwks() -> dict:
    """Fetch Clerk's JWKS (JSON Web Key Set) for JWT verification."""
    global _JWKS_CACHE, _JWKS_CACHE_TIME

    if _JWKS_CACHE and (time.time() - _JWKS_CACHE_TIME) < _JWKS_CACHE_TTL:
        return _JWKS_CACHE

    domain = _get_clerk_domain()
    if not domain:
        return {}

    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(f"https://{domain}/.well-known/jwks.json", timeout=10.0)
            r.raise_for_status()
            _JWKS_CACHE = r.json()
            _JWKS_CACHE_TIME = time.time()
            return _JWKS_CACHE
    except Exception:
        return _JWKS_CACHE or {}


def _get_signing_key(jwks: dict, kid: str) -> Optional[str]:
    """Extract the public key from JWKS for a given key ID."""
    for key in jwks.get("keys", []):
        if key.get("kid") == kid:
            from jwt.algorithms import RSAAlgorithm
            return RSAAlgorithm.from_jwk(key)
    return None


async def verify_clerk_token(token: str) -> Optional[AuthUser]:
    """Verify a Clerk JWT and return the authenticated user."""
    domain = _get_clerk_domain()
    secret_key = os.getenv("CLERK_SECRET_KEY", "")

    # If no Clerk config, return demo user
    if not domain and not secret_key:
        return AuthUser(
            clerk_id="demo_user",
            email="demo@aiqueryrouter.com",
            name="Demo User",
            subscription_tier="FREE"
        )

    try:
        # Get the unverified header to find the key ID
        unverified = jwt.get_unverified_header(token)
        kid = unverified.get("kid")

        # Fetch JWKS and find the matching key
        jwks = await _fetch_jwks()
        if not jwks:
            return None

        signing_key = _get_signing_key(jwks, kid)
        if not signing_key:
            return None

        # Verify the JWT
        payload = jwt.decode(
            token,
            signing_key,
            algorithms=["RS256"],
            audience=os.getenv("CLERK_FRONTEND_API", ""),
            options={"verify_exp": True}
        )

        # Extract user info from Clerk claims
        clerk_id = payload.get("sub", "")
        email = payload.get("email_addresses", [{}])[0].get("email_address", "") if payload.get("email_addresses") else payload.get("email", "")
        name = payload.get("first_name", "") + " " + payload.get("last_name", "")
        name = name.strip() or payload.get("username", "User")

        return AuthUser(
            clerk_id=clerk_id,
            email=email,
            name=name,
            subscription_tier="FREE"
        )
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


# FastAPI dependency
security = HTTPBearer(auto_error=False)

async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security) if False else None,
    request: Request = None,
) -> Optional[AuthUser]:
    """FastAPI dependency: extracts and verifies the current user from JWT.

    Returns None in demo mode (no Clerk configured).
    """
    # Check if Clerk is configured
    domain = _get_clerk_domain()
    secret_key = os.getenv("CLERK_SECRET_KEY", "")

    if not domain and not secret_key:
        # Demo mode - return anonymous user
        return AuthUser(
            clerk_id="demo_user",
            email="demo@aiqueryrouter.com",
            name="Demo User",
            subscription_tier="FREE"
        )

    # Extract token from Authorization header
    auth_header = request.headers.get("Authorization", "") if request else ""
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing authorization token")

    token = auth_header[7:]
    user = await verify_clerk_token(token)

    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return user


# Simpler version that works as a proper Depends
async def optional_auth(request: Request) -> Optional[AuthUser]:
    """FastAPI dependency: optionally authenticates user from JWT."""
    domain = _get_clerk_domain()
    secret_key = os.getenv("CLERK_SECRET_KEY", "")

    if not domain and not secret_key:
        return AuthUser(
            clerk_id="demo_user",
            email="demo@aiqueryrouter.com",
            name="Demo User",
            subscription_tier="FREE"
        )

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None

    token = auth_header[7:]
    return await verify_clerk_token(token)
