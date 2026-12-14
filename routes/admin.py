"""Admin management, analytics, and Knowledge Base Blueprint (/api/admin/*)."""

from flask import Blueprint, g, jsonify, request

import config
from auth import login_required, role_required
from models import Case, Document, KnowledgeDoc, Report, User, db
from routes.helpers import active_session_count, get_json_body, paginate_and_sort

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
        new_role = (data["role"] or "").strip().lower()
        if new_role not in config.USER_ROLES:
            return jsonify({"error": f"Invalid role. Allowed: {', '.join(config.USER_ROLES)}"}), 400
        if user.id == g.current_user.id and new_role != "admin":
            return jsonify({"error": "Cannot demote your own admin account"}), 400
        user.role = new_role

    if "is_active" in data:
        if not isinstance(data["is_active"], bool):
            return jsonify({"error": "is_active must be a boolean"}), 400
        if user.id == g.current_user.id and not data["is_active"]:
            return jsonify({"error": "Cannot disable your own account"}), 400
        user.is_active = data["is_active"]

    if "is_verified" in data:
        if not isinstance(data["is_verified"], bool):
            return jsonify({"error": "is_verified must be a boolean"}), 400
        user.is_verified = data["is_verified"]

    db.session.commit()
    return jsonify({"user": user.to_dict()})


@admin_bp.route("/analytics", methods=["GET"])
@login_required
@role_required("admin")
def admin_analytics():
    return jsonify({
        "total_users": User.query.count(),
        "total_cases": Case.query.count(),
        "active_cases": Case.query.filter_by(status="active").count(),
        "complete_cases": Case.query.filter_by(status="complete").count(),
        "total_documents": Document.query.count(),
        "total_reports": Report.query.count(),
        "active_sessions": active_session_count(),
        "users_by_role": {
            "citizen": User.query.filter_by(role="citizen").count(),
            "lawyer": User.query.filter_by(role="lawyer").count(),
            "admin": User.query.filter_by(role="admin").count(),
        },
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
    if not data.get("title") or not data.get("content"):
        return jsonify({"error": "title and content required"}), 400
    doc = KnowledgeDoc(
        title=data["title"],
        domain=data.get("domain"),
        jurisdiction=data.get("jurisdiction"),
        doc_type=data.get("doc_type", "statute"),
        content=data["content"],
        source_url=data.get("source_url"),
        added_by=g.current_user.id,
    )
    db.session.add(doc)
    db.session.commit()
    return jsonify({"doc": doc.to_dict()}), 201


@admin_bp.route("/knowledge/<doc_id>", methods=["DELETE"])
@login_required
@role_required("admin")
def admin_delete_knowledge(doc_id):
    doc = db.session.get(KnowledgeDoc, doc_id)
    if doc is None:
        return jsonify({"error": "Knowledge document not found"}), 404
    db.session.delete(doc)
    db.session.commit()
    return jsonify({"deleted": doc_id})
