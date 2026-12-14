"""Authentication routes Blueprint (/api/auth/*)."""

import jwt
from datetime import datetime, timedelta, timezone
from flask import Blueprint, current_app, g, jsonify

import config
from auth import (
    check_password,
    create_token_pair,
    decode_token,
    generate_otp,
    hash_password,
    is_token_revoked,
    is_valid_email,
    login_required,
    revoke_token,
    verify_otp,
)
from models import User, UserPreference, db
from routes.helpers import get_json_body, notify_user
from services.audit_service import record_audit_event
from services.i18n import SUPPORTED_LANGUAGES
from utils.validators import ValidationError, validate_bool, validate_choice

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/signup", methods=["POST"])
def signup():
    data = get_json_body()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password", "")
    full_name = (data.get("full_name") or "").strip()
    role = (data.get("role") or "citizen").strip().lower()

    if not email or not password or not full_name:
        return jsonify({"error": "email, password, and full_name are required"}), 400
    if not is_valid_email(email):
        return jsonify({"error": "Invalid email address"}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400
    if role == "admin":
        return jsonify({"error": "Admin accounts cannot be self-registered"}), 403
    if role not in config.PUBLIC_SIGNUP_ROLES:
        return jsonify({"error": f"Invalid role. Allowed roles: {', '.join(config.PUBLIC_SIGNUP_ROLES)}"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "An account with this email already exists"}), 409

    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        role=role,
        is_verified=True,
    )
    db.session.add(user)
    db.session.commit()

    notify_user(
        user.id,
        "Welcome to Legal Aid AI! 🎉",
        "Your account has been created. Start your first consultation today.",
        "success",
    )

    token, refresh_token = create_token_pair(user.id, user.role)
    return jsonify({"token": token, "refresh_token": refresh_token, "user": user.to_dict()}), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    data = get_json_body()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "email and password required"}), 400

    user = User.query.filter_by(email=email, provider="local").first()
    if not user or not user.password_hash:
        return jsonify({"error": "Invalid email or password"}), 401

    now = datetime.now(timezone.utc)
    if user.locked_until:
        locked_until = (
            user.locked_until.replace(tzinfo=timezone.utc)
            if user.locked_until.tzinfo is None
            else user.locked_until
        )
        if locked_until > now:
            return jsonify({
                "error": "Account temporarily locked due to too many failed login attempts",
                "code": "ACCOUNT_LOCKED",
            }), 423
        user.locked_until = None
        user.failed_login_attempts = 0

    if not check_password(password, user.password_hash):
        user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
        if user.failed_login_attempts >= getattr(config, "MAX_LOGIN_ATTEMPTS", 5):
            user.locked_until = now + timedelta(minutes=getattr(config, "LOCKOUT_MINUTES", 15))
        db.session.commit()
        record_audit_event("auth.login_failed", user_id=user.id, resource_type="user", resource_id=user.id)
        return jsonify({"error": "Invalid email or password"}), 401

    if not user.is_active:
        return jsonify({"error": "Account is disabled"}), 403

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login = now
    db.session.commit()
    record_audit_event("auth.login", user_id=user.id, resource_type="user", resource_id=user.id)

    token, refresh_token = create_token_pair(user.id, user.role)
    return jsonify({"token": token, "refresh_token": refresh_token, "user": user.to_dict()})


@auth_bp.route("/google", methods=["POST"])
def google_login():
    """Google OAuth — verify ID token from frontend."""
    data = get_json_body()
    id_token = data.get("id_token", "")
    if not id_token:
        return jsonify({"error": "id_token required"}), 400

    try:
        import requests as req

        r = req.get("https://oauth2.googleapis.com/tokeninfo", params={"id_token": id_token}, timeout=10)
        r.raise_for_status()
        gdata = r.json()
        if config.GOOGLE_CLIENT_ID and gdata.get("aud") != config.GOOGLE_CLIENT_ID:
            return jsonify({"error": "Token audience mismatch", "code": "OAUTH_AUDIENCE_MISMATCH"}), 401
        iss = gdata.get("iss")
        if iss and iss not in ("accounts.google.com", "https://accounts.google.com"):
            return jsonify({"error": "Invalid Google token issuer", "code": "OAUTH_INVALID_ISSUER"}), 401
        email_verified = gdata.get("email_verified")
        if not (email_verified is True or str(email_verified).lower() == "true"):
            return jsonify({"error": "Google account email is not verified", "code": "OAUTH_EMAIL_UNVERIFIED"}), 401
        google_id = gdata["sub"]
        email = (gdata.get("email") or "").strip().lower()
        if not email:
            return jsonify({"error": "Google token missing email claim", "code": "OAUTH_MISSING_EMAIL"}), 401
        full_name = gdata.get("name", email)
        avatar = gdata.get("picture", "")
    except Exception as exc:
        return jsonify({"error": f"Google token verification failed: {exc}"}), 401

    user = User.query.filter_by(email=email).first()
    if not user:
        user = User(
            email=email,
            full_name=full_name,
            provider="google",
            provider_id=google_id,
            avatar_url=avatar,
            is_verified=True,
        )
        db.session.add(user)
        db.session.commit()
        notify_user(user.id, "Welcome!", "Sign in with Google successful.", "success")
    else:
        if user.provider == "google" and user.provider_id and user.provider_id != google_id:
            return jsonify({"error": "Google identity mismatch", "code": "OAUTH_SUBJECT_MISMATCH"}), 401
        if not user.is_active:
            return jsonify({"error": "Account is disabled", "code": "ACCOUNT_DISABLED"}), 403
        user.last_login = datetime.now(timezone.utc)
        db.session.commit()

    token, refresh_token = create_token_pair(user.id, user.role)
    return jsonify({"token": token, "refresh_token": refresh_token, "user": user.to_dict()})


@auth_bp.route("/request-verify-email", methods=["POST"])
@login_required
def request_verify_email():
    """Issue a 6-digit OTP to verify the current user's email address."""
    code = generate_otp(g.current_user.id, "verify_email")
    payload = {"message": "Verification OTP generated."}
    if current_app.config.get("EXPOSE_DEV_OTP", False):
        payload["dev_otp"] = code
    return jsonify(payload)


@auth_bp.route("/verify-email", methods=["POST"])
@login_required
def verify_email():
    """Verify the authenticated user's email using their verify_email OTP."""
    data = get_json_body()
    otp_code = (data.get("otp") or "").strip()
    if not otp_code:
        return jsonify({"error": "otp is required", "code": "MISSING_FIELD"}), 400
    if not verify_otp(g.current_user.id, otp_code, "verify_email"):
        return jsonify({"error": "Invalid or expired OTP", "code": "INVALID_OTP"}), 400
    g.current_user.is_verified = True
    db.session.commit()
    return jsonify({"message": "Email verified successfully.", "user": g.current_user.to_dict()})


@auth_bp.route("/forgot-password", methods=["POST"])
def forgot_password():
    data = get_json_body()
    email = (data.get("email") or "").strip().lower()
    if not email:
        return jsonify({"error": "email required"}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({"message": "If that email exists, an OTP has been sent."}), 200

    otp = generate_otp(user.id, "password_reset")
    if config.EXPOSE_DEV_OTP or current_app.config.get("EXPOSE_DEV_OTP"):
        return jsonify({
            "message": "OTP generated (development mode).",
            "otp": otp,
            "user_id": user.id,
        })
    return jsonify({"message": "If that email exists, an OTP has been sent."}), 200


@auth_bp.route("/reset-password", methods=["POST"])
def reset_password():
    data = get_json_body()
    user_id = data.get("user_id", "")
    email = (data.get("email") or "").strip().lower()
    otp_code = data.get("otp", "")
    new_password = data.get("new_password", "")

    if not otp_code or not new_password or (not user_id and not email):
        return jsonify({"error": "email (or user_id), otp, and new_password required"}), 400
    if len(new_password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    user = db.session.get(User, user_id) if user_id else User.query.filter_by(email=email).first()
    if not user:
        return jsonify({"error": "Invalid or expired OTP"}), 400

    if not verify_otp(user.id, otp_code, "password_reset"):
        return jsonify({"error": "Invalid or expired OTP"}), 400

    user.password_hash = hash_password(new_password)
    db.session.commit()
    return jsonify({"message": "Password reset successful."})


@auth_bp.route("/me", methods=["GET"])
@login_required
def me():
    return jsonify({"user": g.current_user.to_dict()})


@auth_bp.route("/profile", methods=["PATCH"])
@login_required
def update_profile():
    data = get_json_body()
    full_name = (data.get("full_name") or "").strip()
    if not full_name:
        return jsonify({"error": "full_name is required"}), 400
    if len(full_name) > 255:
        return jsonify({"error": "full_name must be at most 255 characters"}), 400

    g.current_user.full_name = full_name
    db.session.commit()
    return jsonify({"user": g.current_user.to_dict()})


def _get_or_create_preferences(user_id: str) -> UserPreference:
    pref = UserPreference.query.filter_by(user_id=user_id).first()
    if pref is None:
        pref = UserPreference(user_id=user_id)
        db.session.add(pref)
        db.session.commit()
    return pref


@auth_bp.route("/preferences", methods=["GET"])
@login_required
def get_preferences():
    """Return persisted preferences and notification settings for the current user."""
    pref = _get_or_create_preferences(g.current_user.id)
    return jsonify({"preferences": pref.to_dict()})


@auth_bp.route("/preferences", methods=["PATCH"])
@login_required
def update_preferences():
    """Update user consultation defaults and notification preferences."""
    pref = _get_or_create_preferences(g.current_user.id)
    data = get_json_body()

    if "preferred_language" in data:
        lang_map = {lang.lower(): lang for lang in SUPPORTED_LANGUAGES}
        raw = (data["preferred_language"] or "").strip().lower()
        if raw not in lang_map:
            raise ValidationError(
                f"Unsupported language. Allowed: {', '.join(SUPPORTED_LANGUAGES)}",
                code="INVALID_LANGUAGE",
                field="preferred_language",
            )
        pref.preferred_language = lang_map[raw]

    for field in ("default_country", "default_state"):
        if field in data:
            val = data[field]
            setattr(pref, field, val.strip()[:100] if isinstance(val, str) and val.strip() else None)

    for bool_field in ("email_notifications", "deadline_reminders"):
        if bool_field in data:
            setattr(pref, bool_field, validate_bool(data[bool_field], bool_field))

    if "digest_frequency" in data:
        pref.digest_frequency = validate_choice(
            data["digest_frequency"], ("immediate", "daily", "weekly", "off"), "digest_frequency"
        )

    db.session.commit()
    return jsonify({"preferences": pref.to_dict()})


@auth_bp.route("/change-password", methods=["POST"])
@login_required
def change_password():
    data = get_json_body()
    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")

    if not new_password or len(new_password) < 8:
        return jsonify({"error": "New password must be at least 8 characters"}), 400

    user = g.current_user
    if user.password_hash:
        if not current_password or not check_password(current_password, user.password_hash):
            return jsonify({"error": "Current password is incorrect"}), 401
        if current_password == new_password:
            return jsonify({"error": "New password must differ from current password"}), 400

    user.password_hash = hash_password(new_password)
    db.session.commit()
    record_audit_event("auth.password_changed", user_id=user.id, resource_type="user", resource_id=user.id)
    return jsonify({"message": "Password updated successfully."})


@auth_bp.route("/refresh", methods=["POST"])
def refresh_tokens():
    """Exchange a valid unrevoked refresh token for a rotated token pair."""
    data = get_json_body()
    refresh_jwt = (data.get("refresh_token") or "").strip()
    if not refresh_jwt:
        return jsonify({"error": "refresh_token is required", "code": "MISSING_FIELD"}), 400

    try:
        payload = decode_token(refresh_jwt)
    except jwt.ExpiredSignatureError:
        return jsonify({"error": "Refresh token expired", "code": "TOKEN_EXPIRED"}), 401
    except jwt.InvalidTokenError:
        return jsonify({"error": "Invalid refresh token", "code": "INVALID_TOKEN"}), 401

    if payload.get("type") != "refresh":
        return jsonify({"error": "Refresh token required", "code": "INVALID_TOKEN_TYPE"}), 401
    jti = payload.get("jti", "")
    if is_token_revoked(jti):
        return jsonify({"error": "Refresh token has been revoked", "code": "TOKEN_REVOKED"}), 401

    user = db.session.get(User, payload.get("sub"))
    if not user or not user.is_active:
        return jsonify({"error": "User not found or inactive", "code": "USER_INACTIVE"}), 401

    exp_ts = payload.get("exp")
    expires_at = (
        datetime.fromtimestamp(exp_ts, tz=timezone.utc)
        if isinstance(exp_ts, (int, float))
        else datetime.now(timezone.utc)
    )
    revoke_token(jti, user.id, expires_at, token_type="refresh")

    new_access, new_refresh = create_token_pair(user.id, user.role)
    return jsonify({"token": new_access, "refresh_token": new_refresh, "user": user.to_dict()})


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    payload = getattr(g, "token_payload", {}) or {}
    jti = payload.get("jti", "")
    exp_ts = payload.get("exp")
    if isinstance(exp_ts, (int, float)):
        expires_at = datetime.fromtimestamp(exp_ts, tz=timezone.utc)
    else:
        expires_at = datetime.now(timezone.utc)
    revoke_token(jti, g.current_user.id, expires_at, token_type="access")
    record_audit_event("auth.logout", user_id=g.current_user.id, resource_type="user", resource_id=g.current_user.id)

    data = get_json_body()
    refresh_jwt = (data.get("refresh_token") or "").strip()
    if refresh_jwt:
        try:
            r_payload = decode_token(refresh_jwt)
            if r_payload.get("type") == "refresh" and r_payload.get("sub") == g.current_user.id:
                r_exp = r_payload.get("exp")
                r_exp_dt = (
                    datetime.fromtimestamp(r_exp, tz=timezone.utc)
                    if isinstance(r_exp, (int, float))
                    else datetime.now(timezone.utc)
                )
                revoke_token(r_payload.get("jti", ""), g.current_user.id, r_exp_dt, token_type="refresh")
        except jwt.InvalidTokenError:
            pass

    return jsonify({"message": "Logged out successfully"})
