import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from app.logutil import JsonLogger
from app.service import TimetableService, UpstreamUnavailable, apply_subject_filter, lessons_to_events

from helpers import make_cfg, make_lesson

LOGGER = JsonLogger("ERROR")
TZ = ZoneInfo("Europe/Berlin")


class FakeClient:
    def __init__(self, lessons=None):
        self.lessons = lessons or []
        self.error = None
        self.calls = 0

    def get_timetable(self, element_id, element_type, start, end):
        self.calls += 1
        if self.error:
            raise self.error
        return list(self.lessons)


def make_service(cfg, client):
    return TimetableService(cfg, LOGGER, client=client)


class CacheTest(unittest.TestCase):
    def test_second_request_served_from_cache(self):
        cfg = make_cfg()
        client = FakeClient([make_lesson()])
        service = make_service(cfg, client)
        first, status1 = service.get_ics()
        second, status2 = service.get_ics()
        self.assertEqual((status1, status2), ("miss", "hit"))
        self.assertEqual(client.calls, 1)
        self.assertEqual(first, second)
        self.assertIn("BEGIN:VCALENDAR", first)

    def test_max_age_zero_forces_regeneration(self):
        cfg = make_cfg(mutate=lambda c: c["cache"].update({"max_age": 0}))
        client = FakeClient([make_lesson()])
        service = make_service(cfg, client)
        service.get_ics()
        _, status = service.get_ics()
        self.assertEqual(status, "miss")
        self.assertEqual(client.calls, 2)

    def test_stale_cache_served_when_upstream_fails(self):
        cfg = make_cfg(mutate=lambda c: c["cache"].update({"max_age": 0}))
        client = FakeClient([make_lesson()])
        service = make_service(cfg, client)
        first, _ = service.get_ics()
        client.error = RuntimeError("WebUntis unreachable")
        second, status = service.get_ics()
        self.assertEqual(status, "stale")
        self.assertEqual(first, second)

    def test_error_without_cache_propagates(self):
        cfg = make_cfg()
        client = FakeClient()
        client.error = RuntimeError("boom")
        service = make_service(cfg, client)
        with self.assertRaises(RuntimeError):
            service.get_ics()

    def test_failure_backoff_without_cache(self):
        cfg = make_cfg()
        client = FakeClient()
        client.error = RuntimeError("down")
        service = make_service(cfg, client)
        with self.assertRaises(RuntimeError):
            service.get_ics()
        with self.assertRaises(UpstreamUnavailable):
            service.get_ics()
        self.assertEqual(client.calls, 1)

    def test_failure_backoff_zero_retries_immediately(self):
        cfg = make_cfg(mutate=lambda c: c["cache"].update({"failure_backoff": 0}))
        client = FakeClient()
        client.error = RuntimeError("down")
        service = make_service(cfg, client)
        with self.assertRaises(RuntimeError):
            service.get_ics()
        with self.assertRaises(RuntimeError):
            service.get_ics()
        self.assertEqual(client.calls, 2)

    def test_failure_backoff_serves_stale_without_upstream(self):
        cfg = make_cfg()
        client = FakeClient([make_lesson()])
        service = make_service(cfg, client)
        service.get_ics()
        client.error = RuntimeError("down")
        service._cache["fetched_at"] -= 7200
        _, status = service.get_ics()
        self.assertEqual(status, "stale")
        _, status = service.get_ics()
        self.assertEqual(status, "stale")
        self.assertEqual(client.calls, 2)


class DateRangeTest(unittest.TestCase):
    def test_default_range_aligned_to_weeks(self):
        service = make_service(make_cfg(), FakeClient())
        start, end = service.date_range()
        today = datetime.now(TZ).date()
        self.assertEqual(start.weekday(), 0)
        self.assertEqual(end.weekday(), 6)
        self.assertLessEqual(start, today)
        self.assertGreaterEqual(end, today)
        self.assertGreaterEqual((end - start).days, 27)

    def test_unaligned_range_uses_offsets(self):
        cfg = make_cfg(
            {"WU_DAYS_BACK": "3", "WU_DAYS_FORWARD": "5"},
            mutate=lambda c: c["timetable"].update({"align_to_week": False}),
        )
        service = make_service(cfg, FakeClient())
        start, end = service.date_range()
        today = datetime.now(TZ).date()
        self.assertEqual((today - start).days, 3)
        self.assertEqual((end - today).days, 5)


class FilterAndEventTest(unittest.TestCase):
    def test_subject_include_exclude(self):
        lessons = [make_lesson(1, subject="MA"), make_lesson(2, subject="PH")]
        included = apply_subject_filter(lessons, {"subject_include": {"ma"}, "subject_exclude": set()})
        self.assertEqual([lesson.subject for lesson in included], ["MA"])
        excluded = apply_subject_filter(lessons, {"subject_include": set(), "subject_exclude": {"ph"}})
        self.assertEqual([lesson.subject for lesson in excluded], ["MA"])

    def test_cancelled_skip_and_exam_skip(self):
        cfg = make_cfg(
            mutate=lambda c: (c["cancelled"].update({"keep": "skip"}), c["exams"].update({"mode": "skip"}))
        )
        lessons = [
            make_lesson(1),
            make_lesson(2, code="cancelled"),
            make_lesson(3, exam=True, exam_name="Test"),
        ]
        events = lessons_to_events(lessons, cfg, TZ)
        self.assertEqual([event["lesson"].id for event in events], [1])

    def test_cancelled_marker_in_title(self):
        cfg = make_cfg(mutate=lambda c: c["templates"].update({"cancelled_marker": "Ausfall"}))
        events = lessons_to_events([make_lesson(code="cancelled")], cfg, TZ)
        self.assertIn("Ausfall", events[0]["summary"])

    def test_default_location_when_room_missing(self):
        cfg = make_cfg(mutate=lambda c: c["templates"].update({"default_room": "TBD"}))
        events = lessons_to_events([make_lesson(rooms=[], rooms_long=[])], cfg, TZ)
        self.assertEqual(events[0]["location"], "TBD")

    def test_event_datetimes_localized(self):
        events = lessons_to_events([make_lesson()], make_cfg(), TZ)
        self.assertEqual(events[0]["start_dt"].strftime("%H:%M"), "08:00")
        self.assertEqual(events[0]["start_dt"].tzinfo, TZ)


if __name__ == "__main__":
    unittest.main()
