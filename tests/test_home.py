"""The home page: which week it shows, honest estimates and gaps, and role limits."""

from datetime import date, datetime

import home_data
import streaming
from models import CalendarEvent, ChurchCalendar, PcoCheckinCount, PcoHeadcount, db

from tests.test_permissions import login, make_user

SUNDAY = date(2026, 10, 11)


def _views(day, platform, views):
    streaming.save_number(day, "Sunday service", platform, {"total_views": views}, "csv", by="t")
    db.session.commit()


def test_an_empty_current_week_falls_back_to_the_latest_week_with_numbers(client, church):
    login(client, make_user("a@daltonfumc.com", ["admin"]))
    _views(date(2026, 10, 4), "youtube", 100)
    with client.application.test_request_context():
        from flask_login import login_user
        login_user(make_user("b@daltonfumc.com", ["admin"]))
        d = home_data.build(today=SUNDAY)
        assert d["showing_earlier"] and d["week_label"] == "Oct 4 – Oct 10"
        assert d["streaming"]["total"] == 100 and d["streaming"]["change"] is None
        chosen = home_data.build("2026-10-11", today=SUNDAY)
        assert chosen["streaming"]["total"] is None and not chosen["showing_earlier"]


def test_totals_holding_facebook_are_marked_as_estimates(client, church):
    login(client, make_user("a@daltonfumc.com", ["admin"]))
    today = date.today()
    _views(today, "facebook", 50)
    _views(today, "youtube", 100)
    html = client.get("/home").get_data(as_text=True)
    assert "~150" in html and "~50" in html


def test_a_bad_week_in_the_address_is_ignored(client, church):
    login(client, make_user("a@daltonfumc.com", ["admin"]))
    assert client.get("/home?week=nonsense").status_code == 200
    assert client.get("/home?week=9999-12-31").status_code == 200
    assert client.get("/home?week=0001-01-01").status_code == 200


def test_music_does_not_get_streaming_numbers(client, church):
    login(client, make_user("m@daltonfumc.com", ["music"]))
    _views(date.today(), "youtube", 4321)
    html = client.get("/home").get_data(as_text=True)
    assert "4,321" not in html and "Total views" not in html


def test_attendance_adds_check_ins_to_the_headcount_and_missing_ones_stay_blank(client, church):
    def session(i, name, day, checked_in, headcount=None):
        db.session.add(PcoCheckinCount(event_time_id=i, event_name=name, check_ins=checked_in,
                                       starts_at=datetime(day.year, day.month, day.day, 15)))
        if headcount is not None:
            db.session.add(PcoHeadcount(event_time_id=i, total=headcount))
        db.session.commit()

    session("1", "Traditional Worship", date(2026, 10, 4), 3, 100)
    session("2", "Traditional Worship", SUNDAY, 0, 90)
    session("5", "Modern Worship", date(2026, 10, 4), 18, 34)
    session("3", "Modern Worship", SUNDAY, 15)
    session("4", "Modern Christmas Eve", SUNDAY, 5, 400)
    login(client, make_user("a@daltonfumc.com", ["admin"]))
    with client.application.test_request_context():
        from flask_login import login_user
        login_user(make_user("b@daltonfumc.com", ["admin"]))
        a = home_data.build(today=SUNDAY)["attendance"]
    modern, traditional = a["services"]
    assert (traditional["value"], traditional["change"]["diff"]) == (90, -13)
    assert (modern["value"], modern["checked_in"]) == (None, 15)
    assert a["total"] is None
    assert modern["spark"][-2] == 52


def test_subsplash_leaves_the_cards_after_its_last_sunday_but_stays_in_history(client, church):
    _views(date(2026, 12, 13), "subsplash", 18)
    with client.application.test_request_context():
        last = home_data._streaming(date(2026, 12, 13), date(2026, 12, 14))
        after = home_data._streaming(date(2026, 12, 20), date(2026, 12, 21))
    assert "subsplash" in [s["key"] for s in last["sources"]]
    cards = [s["key"] for s in after["sources"]]
    assert "subsplash" not in cards and "resi" in cards
    assert "subsplash" in [s["key"] for s in after["series"]]


def test_the_week_shows_every_day_including_events_that_started_before_it(client, church):
    cal = ChurchCalendar(url="https://x/staff.ics", label="Staff", audience="staff")
    db.session.add(cal)
    db.session.flush()

    def add(title, start, end, all_day=False):
        db.session.add(CalendarEvent(calendar_id=cal.id, title=title, starts_at=start, ends_at=end, all_day=all_day))

    add("Retreat", datetime(2026, 10, 9), datetime(2026, 10, 13), all_day=True)    # Fri to Mon
    add("Lock-in", datetime(2026, 10, 14, 18), datetime(2026, 10, 15))             # ends at midnight
    add("Next week", datetime(2026, 10, 18, 9), datetime(2026, 10, 18, 10))
    db.session.commit()
    with client.application.test_request_context():
        days = home_data._events(SUNDAY)
    on = [[e["title"] for e in d["events"]] for d in days]
    assert on == [["Retreat"], ["Retreat"], [], ["Lock-in"], [], [], []]


def test_views_are_split_into_modern_and_traditional(client, church):
    for label, platform, views in (("Modern service", "youtube", 120), ("Traditional service", "youtube", 80),
                                   ("Traditional service", "facebook", 40), ("Sunday service", "resi", 15)):
        streaming.save_number(SUNDAY, label, platform, {"total_views": views}, "csv", by="t")
    db.session.commit()
    with client.application.test_request_context():
        s = home_data._streaming(SUNDAY, SUNDAY)

    def rows(services):
        return {r["label"]: r["value"] for r in services}

    cards = {p["key"]: p["services"] for p in s["sources"]}
    assert rows(s["services"]) == {"Modern": 120, "Traditional": 120, "Service not marked": 15}
    assert rows(cards["youtube"]) == {"Modern": 120, "Traditional": 80}
    assert rows(cards["facebook"]) == {"Modern": None, "Traditional": 40}
    assert rows(cards["resi"]) == {"Modern": None, "Traditional": None, "Service not marked": 15}
