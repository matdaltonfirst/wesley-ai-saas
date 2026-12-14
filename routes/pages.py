"""HTML page routes: the staff chat and the management dashboard."""

import json

from flask import Blueprint, render_template, request
from flask_login import current_user

from helpers import build_branding_dict
from organization import get_org
from permissions import can, require, require_any

pages_bp = Blueprint("pages", __name__)

# Seeing the management dashboard needs at least one of these.
DASHBOARD_PERMISSIONS = (
    "sunday.read", "guests.read", "chatlogs.read", "kb.read", "sources.write",
    "integrations.read", "team.manage", "instructions.read", "audit.read",
)


@pages_bp.route("/home")
@require_any("chat.use", *DASHBOARD_PERMISSIONS)
def home_page():
    """Where each person lands: this week's numbers, what needs them, and a way straight into chat."""
    import home_data
    from permissions import ROLES
    name = (current_user.display_name or "").strip()
    return render_template(
        "home.html", church_name=get_org().name, user_email=current_user.email,
        first_name=name.split()[0] if name else "",
        role_labels=[ROLES[r] for r in sorted(current_user.roles) if r in ROLES],
        greeting=home_data.greeting_word(),
        d=home_data.build(request.args.get("week")),
    )


@pages_bp.route("/")
@require("chat.use")
def chat_page():
    church = get_org()
    branding = build_branding_dict()
    return render_template(
        "dashboard.html",
        church_name=church.name,
        user_email=current_user.email,
        bot_name=branding["bot_name"],
        welcome_message=branding["welcome_message"],
        primary_color=branding["primary_color"],
        starter_questions=json.dumps(branding["starter_questions"]),
        show_dashboard_link=any(can(p) for p in DASHBOARD_PERMISSIONS),
    )


@pages_bp.route("/dashboard")
@require_any(*DASHBOARD_PERMISSIONS)
def management_dashboard():
    church = get_org()
    branding = build_branding_dict()
    return render_template(
        "settings.html",
        church_name=church.name,
        church_id=church.legacy_widget_id or church.id,
        user_email=current_user.email,
        user_role="admin" if can("team.manage") else "staff",
        perms=sorted(p for p in __import__("permissions").PERMISSIONS if can(p)),
        bot_name=branding["bot_name"],
        welcome_message=branding["welcome_message"],
        primary_color=branding["primary_color"],
        church_city=branding["church_city"],
    )
