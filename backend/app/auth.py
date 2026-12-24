import secrets
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Header, HTTPException

from .config import required


def issue(cid):
    return jwt.encode(
        {
            "sub": cid,
            "role": "customer",
            "aud": "supportops-chat",
            "exp": datetime.now(UTC) + timedelta(hours=4),
        },
        required("SESSION_SECRET"),
        algorithm="HS256",
    )


def customer(authorization: str = Header(default="")):
    try:
        scheme, token = authorization.split()
        if scheme.lower() != "bearer":
            raise ValueError()
        claims = jwt.decode(
            token,
            required("SESSION_SECRET"),
            algorithms=["HS256"],
            audience="supportops-chat",
            options={"require": ["exp", "sub", "role"]},
        )
        if claims["role"] == "customer":
            return claims["sub"]
    except (ValueError, jwt.InvalidTokenError):
        pass
    raise HTTPException(401, "Choose a demo identity to start a session.")


def admin(x_admin_key: str = Header(default="")):
    if not secrets.compare_digest(
        x_admin_key.encode(), required("ADMIN_API_KEY").encode()
    ):
        raise HTTPException(403, "The admin key was not accepted.")
