"""Admin management, analytics, and Knowledge Base Blueprint (/api/admin/*)."""

from flask import Blueprint, g, jsonify, request

import config
from auth import login_required, role_required
from models import AuditLog, Case, Document, KnowledgeDoc, Report, User, db
from routes.helpers import active_session_count, get_json_body, paginate_and_sort
from services.audit_service import record_audit_event
from services.cache_service import app_cache
from services.kb_seeder import seed_knowledge_base
from services.query_optimizer import grouped_counts
from utils.validators import ValidationError, require_non_empty_str, validate_bool, validate_choice

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.route("/users", methods=["GET"])
@login_required
@role_required("admin")
def admin_list_users():
    search = request.args.get("q", "")
    role = request.args.get("role", "")
    query = User.query
    if search:
        query = query.filter(
            (User.email.ilike(f"%{search}%")) | (User.full_name.ilike(f"%{search}%"))
        )
    if role:
        query = query.filter_by(role=role)
    users, meta = paginate_and_sort(
        query,
        sort_columns={
            "created_at": User.created_at,
            "email": User.email,
            "full_name": User.full_name,
            "role": User.role,
        },
        default_sort="created_at",
    )
    return jsonify({
        "users": [u.to_dict() for u in users],
        "pagination": meta,
        "total": meta["total"],
        "page": meta["page"],
        "per_page": meta["per_page"],
        "pages": meta["pages"],
    })


@admin_bp.route("/users/<user_id>", methods=["PATCH"])
@login_required
@role_required("admin")
def admin_update_user(user_id):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"error": "User not found"}), 404
    data = get_json_body()

    if "role" in data:
        new_role = validate_choice(data["role"], config.USER_ROLES, "role")
        if user.id == g.current_user.id and new_role != "admin":
            raise ValidationError("Cannot demote your own admin account", code="SELF_DEMOTION_FORBIDDEN")
        user.role = new_role

    if "is_active" in data:
        is_active = validate_bool(data["is_active"], "is_active")
        if user.id == g.current_user.id and not is_active:
            raise ValidationError("Cannot disable your own account", code="SELF_DISABLE_FORBIDDEN")
        user.is_active = is_active

    if "is_verified" in data:
        user.is_verified = validate_bool(data["is_verified"], "is_verified")

    db.session.commit()
    record_audit_event(
        "admin.user_updated",
        user_id=g.current_user.id,
        resource_type="user",
        resource_id=user.id,
        details={"updated_fields": sorted(data.keys())},
    )
    return jsonify({"user": user.to_dict()})


@admin_bp.route("/analytics", methods=["GET"])
@login_required
@role_required("admin")
def admin_analytics():
    users_by_role_raw = grouped_counts(User.role)
    cases_by_status = grouped_counts(Case.status)
    users_by_role = {
        "citizen": users_by_role_raw.get("citizen", 0),
        "lawyer": users_by_role_raw.get("lawyer", 0),
        "admin": users_by_role_raw.get("admin", 0),
    }
    return jsonify({
        "total_users": sum(users_by_role_raw.values()),
        "total_cases": sum(cases_by_status.values()),
        "active_cases": cases_by_status.get("active", 0),
        "complete_cases": cases_by_status.get("complete", 0),
        "total_documents": Document.query.count(),
        "total_reports": Report.query.count(),
        "active_sessions": active_session_count(),
        "users_by_role": users_by_role,
    })


@admin_bp.route("/knowledge", methods=["GET"])
@login_required
@role_required("admin")
def admin_list_knowledge():
    docs = KnowledgeDoc.query.order_by(KnowledgeDoc.created_at.desc()).all()
    return jsonify({"docs": [d.to_dict() for d in docs]})


@admin_bp.route("/knowledge", methods=["POST"])
@login_required
@role_required("admin")
def admin_add_knowledge():
    data = get_json_body()
    title = require_non_empty_str(data, "title", max_len=255, message="title and content required")
    content = require_non_empty_str(data, "content", max_len=100000, message="title and content required")
    doc = KnowledgeDoc(
        title=title,
        domain=data.get("domain"),
        jurisdiction=data.get("jurisdiction"),
        doc_type=data.get("doc_type", "statute"),
        content=content,
        source_url=data.get("source_url"),
        added_by=g.current_user.id,
    )
    db.session.add(doc)
    db.session.commit()
    app_cache.invalidate_prefix("kb:")
    return jsonify({"doc": doc.to_dict()}), 201


@admin_bp.route("/knowledge/<doc_id>", methods=["PATCH"])
@login_required
@role_required("admin")
def admin_update_knowledge(doc_id):
    doc = db.session.get(KnowledgeDoc, doc_id)
    if doc is None:
        return jsonify({"error": "Knowledge document not found", "code": "HTTP_404"}), 404

    data = get_json_body()
    if "title" in data:
        doc.title = require_non_empty_str(data, "title", max_len=255, message="title cannot be empty")
    if "content" in data:
        doc.content = require_non_empty_str(data, "content", max_len=100000, message="content cannot be empty")
    for opt_field in ("domain", "jurisdiction", "doc_type", "source_url"):
        if opt_field in data:
            val = data[opt_field]
            setattr(doc, opt_field, val.strip() if isinstance(val, str) and val.strip() else None)

    db.session.commit()
    app_cache.invalidate_prefix("kb:")
    return jsonify({"doc": doc.to_dict(brief=False)})


@admin_bp.route("/knowledge/seed", methods=["POST"])
@login_required
@role_required("admin")
def admin_seed_knowledge():
    result = seed_knowledge_base(added_by=g.current_user.id)
    app_cache.invalidate_prefix("kb:")
    record_audit_event(
        "admin.knowledge_seeded",
        user_id=g.current_user.id,
        resource_type="knowledge",
        details=result,
    )
    return jsonify(result)


@admin_bp.route("/knowledge/<doc_id>", methods=["DELETE"])
@login_required
@role_required("admin")
def admin_delete_knowledge(doc_id):
    doc = db.session.get(KnowledgeDoc, doc_id)
    if doc is None:
        return jsonify({"error": "Knowledge document not found"}), 404
    db.session.delete(doc)
    db.session.commit()
    app_cache.invalidate_prefix("kb:")
    record_audit_event("admin.knowledge_deleted", user_id=g.current_user.id, resource_type="knowledge", resource_id=doc_id)
    return jsonify({"deleted": doc_id})


@admin_bp.route("/audit-logs", methods=["GET"])
@login_required
@role_required("admin")
def admin_list_audit_logs():
    query = AuditLog.query
    action = (request.args.get("action") or "").strip()
    user_id = (request.args.get("user_id") or "").strip()
    resource_type = (request.args.get("resource_type") or "").strip()

    if action:
        query = query.filter_by(action=action)
    if user_id:
        query = query.filter_by(user_id=user_id)
    if resource_type:
        query = query.filter_by(resource_type=resource_type)

    logs, meta = paginate_and_sort(
        query,
        sort_columns={"created_at": AuditLog.created_at, "action": AuditLog.action},
        default_sort="created_at",
    )
    return jsonify({
        "logs": [entry.to_dict() for entry in logs],
        "pagination": meta,
        "total": meta["total"],
        "page": meta["page"],
        "per_page": meta["per_page"],
        "pages": meta["pages"],
    })
