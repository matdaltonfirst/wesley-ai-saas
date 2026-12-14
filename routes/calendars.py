"""Calendar feed routes: connect, preview, refresh, and remove ICS feeds."""

import logging
from datetime import datetime

from flask import Blueprint, request, jsonify
from audit import log_event
from permissions import require

from models import db, ChurchCalendar, CalendarEvent
from calendar_feed import refresh_calendar, event_dict, CalendarFeedError
from helpers import iso_utc, is_safe_url, local_now

log = logging.getLogger("wesley")

calendars_bp = Blueprint("calendars", __name__)

MAX_CALENDARS_PER_CHURCH = 3
PREVIEW_EVENT_LIMIT = 15


def _calendar_dict(cal, with_preview=False):
    data = {
        "id": cal.id,
        "url": cal.url,
        "label": cal.label,
        "audience": cal.audience,
        "event_count": cal.event_count,
        "last_fetched_at": iso_utc(cal.last_fetched_at),
        "last_error": cal.last_error,
    }
    if with_preview:
        upcoming = (
            CalendarEvent.query
            .filter_by(calendar_id=cal.id)
            .filter(CalendarEvent.starts_at >= datetime.combine(local_now().date(), datetime.min.time()))
            .order_by(CalendarEvent.starts_at)
            .limit(PREVIEW_EVENT_LIMIT)
            .all()
        )
        data["preview"] = [event_dict(e) for e in upcoming]
    return data


@calendars_bp.route("/api/calendars")
@require("sources.write")
def list_calendars():
    cals = (
        ChurchCalendar.query
        
        .order_by(ChurchCalendar.created_at)
        .all()
    )
    return jsonify({"calendars": [_calendar_dict(c, with_preview=True) for c in cals]})


@calendars_bp.route("/api/calendars", methods=["POST"])
@require("sources.write")
def add_calendar():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    label = (data.get("label") or "").strip()[:200] or "Church calendar"

    if not url or len(url) > 1000:
        return jsonify({"error": "Enter a calendar feed URL."}), 400

    # Planning Center and Apple hand out webcal:// links — same feed over HTTPS.
    if url.lower().startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]

    if not is_safe_url(url):
        return jsonify({"error": "URL must not point to a private or internal network address."}), 400

    # Google Calendar shows an easy-to-copy HTML link next to the ICS one —
    # rewrite the common mistake instead of rejecting it.
    if "calendar.google.com" in url and "/embed?" in url:
        return jsonify({"error": "That is the embed link. In Google Calendar "
                        "settings, copy the address ending in .ics instead."}), 400

    existing = ChurchCalendar.query
    if existing.filter_by(url=url).first():
        return jsonify({"error": "That calendar is already connected."}), 400
    if existing.count() >= MAX_CALENDARS_PER_CHURCH:
        return jsonify({"error": f"You can connect up to {MAX_CALENDARS_PER_CHURCH} calendars."}), 400

    # Staff only unless the website chatbot was chosen on purpose.
    audience = "public" if data.get("audience") == "public" else "staff"
    cal = ChurchCalendar(url=url, label=label, audience=audience)
    db.session.add(cal)
    db.session.flush()

    if not refresh_calendar(cal):
        error = cal.last_error or "Could not read that calendar feed."
        db.session.delete(cal)
        db.session.commit()
        return jsonify({"error": error}), 400

    log.info("Calendar connected: calendar_id=%d (%d events)",
             cal.id, cal.event_count)
    return jsonify({"ok": True, "calendar": _calendar_dict(cal, with_preview=True)}), 201


@calendars_bp.route("/api/calendars/<int:cal_id>/refresh", methods=["POST"])
@require("sources.write")
def refresh_calendar_now(cal_id):
    cal = ChurchCalendar.query.filter_by(
        id=cal_id
    ).first()
    if not cal:
        return jsonify({"error": "Calendar not found."}), 404
    refresh_calendar(cal)
    return jsonify({"ok": cal.last_error is None,
                    "calendar": _calendar_dict(cal, with_preview=True)})


@calendars_bp.route("/api/calendars/<int:cal_id>", methods=["DELETE"])
@require("sources.write")
def delete_calendar(cal_id):
    cal = ChurchCalendar.query.filter_by(
        id=cal_id
    ).first()
    if not cal:
        return jsonify({"error": "Calendar not found."}), 404
    db.session.delete(cal)
    db.session.commit()
    return jsonify({"ok": True})


@calendars_bp.route("/api/calendars/<int:cal_id>", methods=["PATCH"])
@require("sources.write")
def update_calendar(cal_id):
    """Choose who may see a calendar: staff only, or staff and the website chatbot."""
    cal = ChurchCalendar.query.get(cal_id)
    if not cal:
        return jsonify({"error": "Calendar not found."}), 404
    data = request.get_json(silent=True) or {}
    if data.get("audience") not in ("public", "staff"):
        return jsonify({"error": "Audience must be public or staff."}), 400
    cal.audience = data["audience"]
    db.session.commit()
    log_event("calendar.audience", source=cal.label, detail={"audience": cal.audience})
    return jsonify({"ok": True, "calendar": _calendar_dict(cal)})
