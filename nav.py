"""The one navigation list every staff page shares, filtered to what this person may open."""

from permissions import can


def nav_items(active: str) -> list:
    from routes.pages import DASHBOARD_PERMISSIONS
    dashboard = any(can(p) for p in DASHBOARD_PERMISSIONS)
    items = [
        ("home", "Home", "/home", "home", True),
        ("chat", "Ask Wesley", "/", "message", can("chat.use")),
        ("streaming", "Streaming", "/streaming", "chart", can("streaming.read")),
        ("checklists", "Event checklists", "/checklists", "check-circle", can("events.read")),
        ("review", "Sermon review", "/review", "pen", can("sunday.read")),
        ("comms", "Communications", "/comms", "inbox", can("requests.submit") or can("requests.manage")),
        ("dashboard", "Chatbot & settings", "/dashboard", "sliders", dashboard),
        ("integrations", "Integrations", "/integrations", "plug", can("integrations.read")),
    ]
    return [{"key": k, "label": label, "href": href, "icon": icon, "active": k == active}
            for k, label, href, icon, allowed in items if allowed]


def template_globals() -> dict:
    """What the shared page frame needs, so no route has to pass it."""
    return {"shell_nav": nav_items, "shell_can_chat": lambda: can("chat.use")}
