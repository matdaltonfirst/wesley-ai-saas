"""Everything the home page shows, worked out from stored data for one reporting week.

Two clocks are used on purpose. *Numbers* follow the chosen week (by default the newest week that
has any, since on Sunday morning the current one is still empty). *Events* always follow the
calendar week we are actually in. A section the person may not see is left as None.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import checklists as C
import streaming
from organization import get_org
from permissions import can

SPARK_WEEKS = 8


def _zone():
    try:
        return ZoneInfo(get_org().timezone or "America/New_York")
    except Exception:
        return ZoneInfo("America/New_York")


def _to_local(dt: datetime) -> datetime:
    return dt.replace(tzinfo=ZoneInfo("UTC")).astimezone(_zone()).replace(tzinfo=None)


def _to_utc(day: date) -> datetime:
    """Naive UTC moment at which the church's local *day* begins."""
    return datetime.combine(day, time.min, _zone()).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def greeting_word() -> str:
    hour = datetime.now(_zone()).hour
    return "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"


def short(d: date) -> str:
    return d.strftime("%b %-d")


# ── Streaming ────────────────────────────────────────────────────────────────

# ── In person ────────────────────────────────────────────────────────────────

SERVICES = (("modern", "Modern worship"), ("traditional", "Traditional worship"))


def _service_weeks(today: date) -> dict:
    """{(service, week start): {"headcount", "checked_in", "total"}} for the two Sunday services.

    Attendance is both added together: the count taken in the service plus everyone who used
    tap check-in. Without a headcount the total is unknown, not just the check-ins."""
    from models import PcoCheckinCount, PcoHeadcount
    since = _to_utc(streaming.week_start(today) - timedelta(weeks=112))
    heads = {h.event_time_id: h.total for h in PcoHeadcount.query.all()}
    out = {}
    for row in PcoCheckinCount.query.filter(PcoCheckinCount.starts_at >= since,
                                            PcoCheckinCount.starts_at < _to_utc(today + timedelta(days=1))).all():
        name = (row.event_name or "").lower()
        key = next((k for k, _ in SERVICES if k in name and "worship" in name), None)
        if not key:
            continue
        week = out.setdefault((key, streaming.week_start(_to_local(row.starts_at).date())),
                              {"headcount": None, "checked_in": None})
        for field, value in (("headcount", heads.get(row.event_time_id)), ("checked_in", row.check_ins)):
            if value is not None:
                week[field] = (week[field] or 0) + value
    for week in out.values():
        week["total"] = (None if week["headcount"] is None
                         else week["headcount"] + (week["checked_in"] or 0))
    return out


def _attendance(selected: date, weeks: dict) -> dict:
    def at(key, back, field="total"):
        return weeks.get((key, selected - timedelta(weeks=back)), {}).get(field)

    services = [{
        "key": key, "label": label, "value": at(key, 0), "checked_in": at(key, 0, "checked_in"),
        "headcount": at(key, 0, "headcount"),
        "change": _change(at(key, 0), at(key, 1)),
        "spark": [at(key, back) for back in range(SPARK_WEEKS - 1, -1, -1)],
    } for key, label in SERVICES]

    def both(back):
        values = [at(key, back) for key, _ in SERVICES]
        return None if None in values else sum(values)

    return {"services": services, "total": both(0), "change": _change(both(0), both(1)),
            "synced": bool(weeks)}


def _pick_week(requested: str, today: date, attended=()):
    current = streaming.week_start(today)
    if requested:
        try:
            earliest = current - timedelta(weeks=103)
            # Clamp before snapping to Sunday: year-1 dates overflow the week arithmetic.
            return streaming.week_start(min(max(date.fromisoformat(requested), earliest), today))
        except ValueError:
            pass
    newest = [date.fromisoformat(w["week_start"]) for w in streaming.weekly_summary(12, today)["weeks"]
              if w["total_views"] is not None]
    newest += [w for w in attended if w > current - timedelta(weeks=12)]
    return max(newest, default=current)


def _change(new, old):
    if new is None or old is None:
        return None
    pct = None if old == 0 else round((new - old) / old * 100, 1)
    return {"diff": new - old, "pct": pct}


def _views_by_service(selected: date) -> dict:
    """{platform: rows, None: rows for all platforms}, each row one service's views that week.

    Numbers whose service name says neither modern nor traditional keep their own row, so
    the rows always add up to the figure on the front of the card."""
    from models import StreamingNumber
    sums = {}
    for r in StreamingNumber.query.filter(StreamingNumber.service_date >= selected,
                                          StreamingNumber.service_date < selected + timedelta(days=7),
                                          StreamingNumber.total_views.isnot(None)).all():
        name = (r.service_label or "").lower()
        key = ("traditional" if "traditional" in name else
               "modern" if "modern" in name or "contemporary" in name else "other")
        for scope in (r.platform, None):
            by = sums.setdefault(scope, {})
            by[key] = by.get(key, 0) + r.total_views
    out = {}
    for scope, by in sums.items():
        rows = [{"label": label, "value": by.get(key)} for key, label in
                (("modern", "Modern"), ("traditional", "Traditional"))]
        if "other" in by:
            rows.append({"label": "Service not marked", "value": by["other"]})
        out[scope] = rows
    return out


def _streaming(selected: date, today: date) -> dict:
    weeks = streaming.weekly_summary(12, selected)["weeks"]
    this, prev = weeks[-1], weeks[-2]
    sources, charted = [], []
    split = _views_by_service(selected)
    for key, label in streaming.PLATFORMS.items():
        series = [w["platforms"].get(key, {}).get("total_views") for w in weeks]
        has_history = any(v is not None for v in series)
        current = streaming.in_use(key, selected) and (key != "other" or has_history)
        if has_history or current:
            charted.append({"key": key, "label": label, "estimate": key == "facebook"})
        if not current and series[-1] is None:
            continue
        sources.append({
            "key": key, "label": label, "value": series[-1], "estimate": key == "facebook",
            "change": _change(series[-1], prev["platforms"].get(key, {}).get("total_views")),
            "spark": series[-SPARK_WEEKS:], "services": split.get(key),
        })
    facebook = this["platforms"].get("facebook", {}).get("total_views") is not None
    return {
        "total": this["total_views"], "estimate": facebook,
        "change": _change(this["total_views"], prev["total_views"]), "comparable": this["comparable"],
        "peak": this["highest_peak"], "peak_change": _change(this["highest_peak"], prev["highest_peak"]),
        "minutes": this["watch_minutes"], "minutes_change": _change(this["watch_minutes"], prev["watch_minutes"]),
        "sources": sources, "series": charted, "services": split.get(None),
        "platforms_reporting": this["platforms_with_views"],
        "chart": [{"week": w["week_start"], "label": short(date.fromisoformat(w["week_start"])),
                   "total": w["total_views"],
                   "values": {k: w["platforms"].get(k, {}).get("total_views") for k in streaming.PLATFORMS}}
                  for w in weeks],
        "export_url": f"/api/streaming/export.csv?start={selected.isoformat()}&end={(selected + timedelta(days=6)).isoformat()}",
    }


# ── This week ────────────────────────────────────────────────────────────────

def _events(today: date) -> list:
    """The seven days of the calendar week we are in, each with everything on it.

    Planning Center and the calendar feeds are merged without doubles. An event that
    runs over several days, even from last week, appears on each of them."""
    from models import CalendarEvent, PcoEvent
    start = streaming.week_start(today)
    end = start + timedelta(days=7)
    lo, hi = datetime.combine(start, time.min), datetime.combine(end, time.min)
    found = {}

    def add(title, begins, ends, all_day, where):
        key = (title.strip().lower(), begins.date(), None if all_day else begins.time())
        found.setdefault(key, {"title": title, "begins": begins, "ends": ends,
                               "all_day": all_day, "where": where or ""})

    utc_lo, utc_hi = _to_utc(start), _to_utc(end)
    for e in PcoEvent.query.filter(PcoEvent.starts_at < utc_hi, PcoEvent.removed_at.is_(None),
                                   (PcoEvent.starts_at >= utc_lo) | (PcoEvent.ends_at > utc_lo)).all():
        add(e.name, _to_local(e.starts_at), _to_local(e.ends_at) if e.ends_at else None,
            e.all_day, e.location)
    for e in CalendarEvent.query.filter(CalendarEvent.starts_at < hi,
                                        (CalendarEvent.starts_at >= lo) | (CalendarEvent.ends_at > lo)).all():
        add(e.title, e.starts_at, e.ends_at, e.all_day, e.location)

    days = [{"name": d.strftime("%A"), "short": d.strftime("%a"), "num": d.day, "date": d,
             "past": d < today, "today": d == today, "events": []}
            for d in (start + timedelta(days=i) for i in range(7))]
    for e in sorted(found.values(), key=lambda e: (not e["all_day"], e["begins"].time(), e["title"])):
        first = e["begins"].date()
        # An end is exclusive: finishing at midnight does not put an event on the next day.
        last = max(first, (e["ends"] - timedelta(seconds=1)).date()) if e["ends"] else first
        for day in days:
            if not first <= day["date"] <= last:
                continue
            when = ("All day" if e["all_day"] else
                    e["begins"].strftime("%-I:%M %p") if day["date"] == first else "Continues")
            day["events"].append({"title": e["title"], "time": when, "where": e["where"]})
    return days


def _posts(selected: date) -> list:
    from models import SocialPost
    rows = SocialPost.query.filter(SocialPost.created_at >= _to_utc(selected),
                                   SocialPost.created_at < _to_utc(selected + timedelta(days=7))).all()
    rows.sort(key=lambda p: (p.engagements or 0, p.reach or 0), reverse=True)
    return [{"platform": p.platform.title(), "caption": p.caption or "(no caption)", "link": p.permalink
             if (p.permalink or "").startswith("https://") else None,
             "reach": p.reach, "engagements": p.engagements,
             "when": short(_to_local(p.created_at).date())} for p in rows[:5]]


def _email(selected: date) -> list:
    from models import EmailCampaign
    rows = (EmailCampaign.query.filter(EmailCampaign.sent_at >= _to_utc(selected),
                                       EmailCampaign.sent_at < _to_utc(selected + timedelta(days=7)))
            .order_by(EmailCampaign.sent_at.desc()).limit(4).all())
    return [{"name": c.name or "Untitled email", "sends": c.sends, "opens": c.opens, "clicks": c.clicks,
             "open_rate": round(c.opens / c.sends * 100) if c.sends and c.opens is not None else None}
            for c in rows]


# ── Work waiting ─────────────────────────────────────────────────────────────

def work_items() -> list:
    """The queues this person works, each with a live count."""
    from models import AnswerFeedback, Checklist, CommsRequest, GuestConnection, SermonPacket
    items = []

    def add(title, link, count, note, icon):
        items.append({"title": title, "link": link, "count": count, "note": note, "icon": icon})

    if can("guests.read"):
        add("Guests to follow up", "/dashboard#guest-connections",
            GuestConnection.query.filter_by(status="new").count(), "New website guest connections", "users")
    if can("requests.manage"):
        add("Communications queue", "/comms/admin", CommsRequest.query.filter(
            CommsRequest.status.in_(["in_queue", "in_progress"])).count(), "Waiting or in progress", "inbox")
    elif can("requests.submit"):
        add("Request from communications", "/comms/new", None, "Flyers, graphics and video", "plus-circle")
    if can("sunday.read"):
        import review
        add("Sunday Content", "/dashboard#sermon-packets",
            SermonPacket.query.filter_by(status="ready").count(), "Packets ready to review", "file")
        add("Sermon content review", "/review", len(review.waiting_for_approval()),
            "Sermons waiting for approval", "pen")
    if can("events.read"):
        add("Event checklists", "/checklists", Checklist.query.filter_by(status="active").count(),
            "Active for upcoming events", "check-circle")
    if can("chatlogs.write"):
        add("Chatbot answers to correct", "/dashboard#feedback",
            AnswerFeedback.query.filter_by(status="open").count(), "Flagged or thumbs-down", "message")
    return items


def data_sources() -> list:
    import connectors
    from connectors import runner
    out = []
    for c in connectors.all_connectors():
        h = runner.health(c)
        tone = ("ok" if h.status == "healthy" else "bad" if h.status in ("failing", "needs_reconnect")
                else "warn" if h.status == "stale" else "off")
        out.append({"label": c.label, "tone": tone, "headline": h.headline})
    return out


# ── The page ─────────────────────────────────────────────────────────────────

def build(requested_week: str = None, today: date = None) -> dict:
    today = today or C.today_local()
    weeks = _service_weeks(today) if can("data.checkins_counts") else {}
    selected = _pick_week(requested_week, today,
                          [week for (_, week), v in weeks.items() if v["total"] is not None])
    current = streaming.week_start(today)
    return {
        "today": today,
        "week_label": f"{short(selected)} – {short(selected + timedelta(days=6))}",
        "is_current_week": selected == current,
        "current_label": f"{short(current)} – {short(current + timedelta(days=6))}",
        "showing_earlier": not requested_week and selected != current,
        "prev_week": (selected - timedelta(weeks=1)).isoformat(),
        "next_week": (selected + timedelta(weeks=1)).isoformat() if selected < current else None,
        "attendance": _attendance(selected, weeks) if can("data.checkins_counts") else None,
        "streaming": _streaming(selected, today) if can("streaming.read") else None,
        "events": _events(today) if can("data.calendar") else None,
        "posts": _posts(selected) if can("streaming.read") else None,
        "email": _email(selected) if can("data.email_stats") else None,
        "work": work_items(),
        "sources": data_sources() if can("integrations.read") else None,
    }
