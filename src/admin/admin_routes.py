from flask import Blueprint, render_template, request

from src.admin.admin_service import AdminService
from src.files.file_routes import file_service


admin_bp = Blueprint("admin", __name__)
admin_service = AdminService()


@admin_bp.route("/", methods=["GET"])
def admin_dashboard():

    statistics = admin_service.get_file_statistics(file_service)

    username = request.args.get("username", "").strip()
    action = request.args.get("action", "").strip()

    logs = admin_service.get_audit_logs()

    if username:
        logs = [
            log for log in logs
            if username.lower() in log["username"].lower()
        ]

    if action:
        logs = [
            log for log in logs
            if log["action"] == action
        ]

    nodes = [
        {
            "id": node.node_id,
            "status": file_service.monitor.get_status(node.node_id),
            "used": node.used_space(),
            "free": node.free_space(),
            "capacity": node.capacity
        }
        for node in file_service.nodes
    ]

    return render_template(
        "admin/index.html",
        statistics=statistics,
        logs=logs,
        username=username,
        action=action,
        nodes=nodes
    )