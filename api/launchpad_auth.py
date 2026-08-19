"""
api/launchpad_auth.py
----------------------
Auth dependency for the Launchpad admin router (api/launchpad_routes.py).

This is a SINGLE SHARED SECRET (one static API key, compared via
`hmac.compare_digest` against the `LAUNCHPAD_API_KEY` environment variable),
appropriate for a solo-operator project where the only caller is the
repo owner's own admin tooling. It is NOT real multi-user authentication --
there is no concept of separate accounts, roles, scopes, or token
revocation/rotation beyond changing the env var and redeploying. Do not
reuse this pattern for anything with more than one trusted operator.
"""
from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException


def require_launchpad_key(x_launchpad_key: str | None = Header(default=None)) -> None:
    """FastAPI dependency: raises HTTPException(401) unless `x_launchpad_key`
    matches the server's LAUNCHPAD_API_KEY env var exactly (constant-time
    compare via hmac.compare_digest). An unset LAUNCHPAD_API_KEY on the
    server is treated as "auth is broken", not "no auth required" -- it
    always raises 401 in that case, never lets a request through.

    The header is declared optional (`Header(default=None)`) rather than
    required (`Header(...)`) so a request with NO `X-Launchpad-Key` header
    at all still reaches this function and gets a clean 401, instead of
    FastAPI's own request-validation layer short-circuiting it to a 422
    before this dependency ever runs."""
    expected = os.environ.get("LAUNCHPAD_API_KEY")
    if not expected or not x_launchpad_key or not hmac.compare_digest(x_launchpad_key, expected):
        raise HTTPException(status_code=401, detail="invalid or missing X-Launchpad-Key")
