"""
Authentication utilities — JWT tokens, password hashing, OTP generation.
"""

import re
import secrets
import string
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps

import bcrypt
import jwt
from flask import request, jsonify, g

import config
from models import db, User, OTPRecord, RevokedToken

JWT_ISSUER = "jurisai"
JWT_AUDIENCE = "jurisai-api"


# ── Password ─────────────────────────────────────────────────────────────────

def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def check_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


# ── JWT ───────────────────────────────────────────────────────────────────────

def create_token(
    user_id: str,
    role: str,
    token_type: str = "access",
    expires_delta: timedelta | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    if expires_delta is None:
        if token_type == "refresh":
            expires_delta = timedelta(days=getattr(config, "JWT_REFRESH_EXPIRY_DAYS", 7))
        else:
            expires_delta = timedelta(hours=config.JWT_EXPIRY_HOURS)
    payload = {
        "sub": user_id,
        "role": role,
        "type": token_type,
        "jti": str(uuid.uuid4()),
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, config.SECRET_KEY, algorithm="HS256")


def create_token_pair(user_id: str, role: str) -> tuple[str, str]:
    """Return ``(access_token, refresh_token)`` for an authenticated user."""
    return (
        create_token(user_id, role, token_type="access"),
        create_token(user_id, role, token_type="refresh"),
    )


def decode_token(token: str) -> dict:
    return jwt.decode(
        token,
        config.SECRET_KEY,
        algorithms=["HS256"],
        issuer=JWT_ISSUER,
        audience=JWT_AUDIENCE,
    )


def is_token_revoked(jti: str) -> bool:
    if not jti:
        return False
    return RevokedToken.query.filter_by(jti=jti).first() is not None


def revoke_token(jti: str, user_id: str | None, expires_at: datetime, token_type: str = "access") -> None:
    if not jti or is_token_revoked(jti):
        return
    record = RevokedToken(jti=jti, user_id=user_id, expires_at=expires_at, token_type=token_type)
    db.session.add(record)
    db.session.commit()


# ── Decorators ────────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return jsonify({"error": "Missing or invalid Authorization header"}), 401
        token = auth.split(" ", 1)[1]
        try:
            payload = decode_token(token)
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expired", "code": "TOKEN_EXPIRED"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid token", "code": "INVALID_TOKEN"}), 401
        if payload.get("type", "access") != "access":
            return jsonify({"error": "Invalid token type", "code": "INVALID_TOKEN_TYPE"}), 401
        if is_token_revoked(payload.get("jti", "")):
            return jsonify({"error": "Token has been revoked", "code": "TOKEN_REVOKED"}), 401
        user = db.session.get(User, payload["sub"])
        if not user or not user.is_active:
            return jsonify({"error": "User not found or inactive"}), 401
        g.current_user = user
        g.token_role = payload.get("role", user.role)
        g.token_payload = payload
        return f(*args, **kwargs)
    return decorated


def role_required(*roles):
    """Decorator that requires login_required to run first."""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not hasattr(g, "current_user"):
                return jsonify({"error": "Authentication required"}), 401
            if g.current_user.role not in roles:
                return jsonify({"error": f"Requires role: {', '.join(roles)}"}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator


# ── OTP ───────────────────────────────────────────────────────────────────────

def generate_otp(user_id: str, purpose: str = "password_reset") -> str:
    # Invalidate any existing unused OTPs for same user/purpose
    OTPRecord.query.filter_by(user_id=user_id, purpose=purpose, used=False).delete()

    code = "".join(secrets.choice(string.digits) for _ in range(6))
    expires = datetime.now(timezone.utc) + timedelta(minutes=config.OTP_EXPIRY_MINS)
    otp = OTPRecord(user_id=user_id, otp_code=code, purpose=purpose, expires_at=expires)
    db.session.add(otp)
    db.session.commit()
    return code


def verify_otp(user_id: str, code: str, purpose: str = "password_reset") -> bool:
    now = datetime.now(timezone.utc)
    record = OTPRecord.query.filter_by(
        user_id=user_id, purpose=purpose, used=False
    ).order_by(OTPRecord.created_at.desc()).first()
    if not record:
        return False
    # Make expires_at timezone-aware if needed
    exp = record.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        return False
    if not secrets.compare_digest(str(record.otp_code), str(code or "")):
        record.attempts = (record.attempts or 0) + 1
        if record.attempts >= getattr(config, "MAX_OTP_ATTEMPTS", 5):
            record.used = True
        db.session.commit()
        return False
    record.used = True
    db.session.commit()
    return True


# ── Email validation ──────────────────────────────────────────────────────────

def is_valid_email(email: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email))
