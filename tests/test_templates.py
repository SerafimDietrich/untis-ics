import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from app.templates import render_template

from helpers import make_cfg, make_lesson

TZ = ZoneInfo("Europe/Berlin")
START = datetime(2024, 1, 15, 8, 0, tzinfo=TZ)
END = datetime(2024, 1, 15, 8, 50, tzinfo=TZ)


def render(template, lesson, cfg, **kwargs):
    return render_template(template, lesson, cfg["templates"], START, END, **kwargs)


class TemplateTest(unittest.TestCase):
    def test_basic_placeholders(self):
        cfg = make_cfg()
        lesson = make_lesson()
        self.assertEqual(
            render("{subject} {teacher} {room} {class} {date} {start} {end} {code}", lesson, cfg),
            "MA SMI R101 1A 2024-01-15 08:00 08:50 normal",
        )

    def test_markers_insert_nothing_when_not_applicable(self):
        cfg = make_cfg()
        self.assertEqual(render("{subject} {exam_short} {cancelled}", make_lesson(), cfg), "MA  ")

    def test_unknown_placeholder_uses_default(self):
        cfg = make_cfg()
        self.assertEqual(render("{unknown}", make_lesson(), cfg), "")
        cfg["templates"]["placeholder_default"] = "—"
        self.assertEqual(render("{unknown}", make_lesson(), cfg), "—")

    def test_missing_value_uses_placeholder_default(self):
        cfg = make_cfg()
        cfg["templates"]["placeholder_default"] = "—"
        lesson = make_lesson(teachers=[], rooms=[], classes=[])
        self.assertEqual(render("{teacher}|{room}|{class}", lesson, cfg), "—|—|—")

    def test_markers_stay_empty_despite_placeholder_default(self):
        cfg = make_cfg()
        cfg["templates"]["placeholder_default"] = "—"
        self.assertEqual(render("{exam_short}{cancelled}", make_lesson(), cfg), "")

    def test_default_subject_and_room(self):
        cfg = make_cfg()
        cfg["templates"]["default_subject"] = "No subject"
        cfg["templates"]["default_room"] = "TBD"
        lesson = make_lesson(subject="", subject_long="", rooms=[], rooms_long=[])
        self.assertEqual(render("{subject}/{subject_long}/{room}", lesson, cfg), "No subject/No subject/TBD")

    def test_exam_placeholders(self):
        cfg = make_cfg()
        lesson = make_lesson(exam=True, exam_name="Mathe-Klausur")
        self.assertEqual(render("{exam}|{exam_short}", lesson, cfg), "Mathe-Klausur|Exam")
        self.assertEqual(render("{exam}|{exam_short}", make_lesson(), cfg), "|")

    def test_exam_without_name_uses_marker(self):
        cfg = make_cfg()
        lesson = make_lesson(exam=True, exam_name="")
        self.assertEqual(render("{exam}", lesson, cfg), "Exam")

    def test_cancelled_placeholder(self):
        cfg = make_cfg()
        lesson = make_lesson(code="cancelled")
        self.assertEqual(render("{cancelled}", lesson, cfg), "Cancelled")
        cfg["templates"]["cancelled_marker"] = "Ausfall"
        self.assertEqual(render("{cancelled}", lesson, cfg), "Ausfall")

    def test_normal_marker_is_configurable(self):
        cfg = make_cfg()
        self.assertEqual(render("{code}", make_lesson(), cfg), "normal")
        cfg["templates"]["normal_marker"] = "Regulär"
        self.assertEqual(render("{code}", make_lesson(), cfg), "Regulär")
        self.assertEqual(render("{code}", make_lesson(code="irregular"), cfg), "irregular")

    def test_class_long_placeholder(self):
        cfg = make_cfg()
        lesson = make_lesson(classes_long=["Class 1A (advanced)"])
        self.assertEqual(render("{class}|{class_long}", lesson, cfg), "1A|Class 1A (advanced)")
        self.assertEqual(render("{class_long}", make_lesson(), cfg), "1A")

    def test_multiline_template_preserved(self):
        cfg = make_cfg()
        self.assertEqual(render("line1\nline2 {subject}", make_lesson(), cfg), "line1\nline2 MA")

    def test_long_names(self):
        cfg = make_cfg()
        lesson = make_lesson()
        self.assertEqual(
            render("{subject_long}|{teacher_long}|{room_long}", lesson, cfg),
            "Mathematics|Smith|Room 101",
        )


if __name__ == "__main__":
    unittest.main()
