import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.ics import build_calendar, escape_text, fold_line, lesson_uid

from helpers import make_cfg, make_lesson

TZ = ZoneInfo("Europe/Berlin")


def make_event(lesson, **overrides):
    event = {
        "lesson": lesson,
        "start_dt": datetime(2024, 1, 15, 8, 0, tzinfo=TZ),
        "end_dt": datetime(2024, 1, 15, 8, 50, tzinfo=TZ),
        "summary": "MA",
        "description": "Subject: Mathematics",
        "location": "R101",
    }
    event.update(overrides)
    return event


class EscapeTest(unittest.TestCase):
    def test_escaping(self):
        self.assertEqual(escape_text("a,b;c\\d\ne"), "a\\,b\\;c\\\\d\\ne")

    def test_crlf_becomes_literal_n(self):
        self.assertEqual(escape_text("a\r\nb"), "a\\nb")


class FoldTest(unittest.TestCase):
    def test_short_line_untouched(self):
        self.assertEqual(fold_line("SUMMARY:MA"), ["SUMMARY:MA"])

    def test_long_line_folds_within_limit(self):
        line = "DESCRIPTION:" + "x" * 200
        parts = fold_line(line)
        self.assertGreater(len(parts), 1)
        for part in parts:
            self.assertLessEqual(len(part.encode("utf-8")), 75)
        for part in parts[1:]:
            self.assertTrue(part.startswith(" "))
        unfolded = parts[0] + "".join(part[1:] for part in parts[1:])
        self.assertEqual(unfolded, line)

    def test_multibyte_characters_not_split(self):
        line = "SUMMARY:" + "Ä" * 100
        parts = fold_line(line)
        for part in parts:
            self.assertLessEqual(len(part.encode("utf-8")), 75)
            part.encode("utf-8").decode("utf-8")
        unfolded = parts[0] + "".join(part[1:] for part in parts[1:])
        self.assertEqual(unfolded, line)


class CalendarTest(unittest.TestCase):
    def test_calendar_wrapper_and_event(self):
        cfg = make_cfg()
        lesson = make_lesson()
        ics = build_calendar([make_event(lesson)], cfg, now=datetime(2024, 1, 1, tzinfo=timezone.utc))
        self.assertTrue(ics.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertTrue(ics.endswith("END:VCALENDAR\r\n"))
        for expected in (
            "VERSION:2.0",
            "PRODID:-//webuntis-ics//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
            "X-WR-CALNAME:WebUntis Timetable",
            "X-WR-TIMEZONE:Europe/Berlin",
            "BEGIN:VEVENT",
            "DTSTAMP:20240101T000000Z",
            "DTSTART;TZID=Europe/Berlin:20240115T080000",
            "DTEND;TZID=Europe/Berlin:20240115T085000",
            "SUMMARY:MA",
            "LOCATION:R101",
            "END:VEVENT",
        ):
            self.assertIn(expected, ics)
        self.assertNotIn("STATUS:CANCELLED", ics)

    def test_all_lines_within_octet_limit(self):
        cfg = make_cfg()
        lesson = make_lesson(subject="VeryLongSubjectName" * 10)
        ics = build_calendar([make_event(lesson, summary=lesson.subject)], cfg)
        for line in ics.split("\r\n"):
            self.assertLessEqual(len(line.encode("utf-8")), 75)

    def test_cancelled_status_toggle(self):
        cfg = make_cfg()
        lesson = make_lesson(code="cancelled")
        ics = build_calendar([make_event(lesson)], cfg)
        self.assertIn("STATUS:CANCELLED", ics)
        cfg["cancelled"]["ics_status"] = False
        ics = build_calendar([make_event(lesson)], cfg)
        self.assertNotIn("STATUS:CANCELLED", ics)

    def test_text_escaping_in_event_fields(self):
        cfg = make_cfg()
        ics = build_calendar([make_event(make_lesson(), summary="Math, advanced; \\ top\nline")], cfg)
        self.assertIn("SUMMARY:Math\\, advanced\\; \\\\ top\\nline", ics)


class UidTest(unittest.TestCase):
    def test_uid_is_stable_sha256(self):
        cfg = make_cfg()
        lesson = make_lesson()
        first = lesson_uid(lesson, cfg)
        self.assertEqual(first, lesson_uid(lesson, cfg))
        self.assertRegex(first, r"^[0-9a-f]{64}@webuntis-ics$")

    def test_uid_depends_on_lesson_identity(self):
        cfg = make_cfg()
        self.assertNotEqual(lesson_uid(make_lesson(1), cfg), lesson_uid(make_lesson(2), cfg))
        self.assertNotEqual(
            lesson_uid(make_lesson(1), cfg),
            lesson_uid(make_lesson(1, start=481), cfg),
        )


if __name__ == "__main__":
    unittest.main()
