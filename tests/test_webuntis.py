import json
import unittest
from datetime import date

from app.logutil import JsonLogger
from app.webuntis import WebUntisClient, WebUntisError, parse_hmm, parse_lesson, parse_untis_date

from helpers import make_cfg

LOGGER = JsonLogger("ERROR")

RAW_LESSON = {
    "id": 1001,
    "date": 20240115,
    "startTime": 800,
    "endTime": 850,
    "su": [{"id": 20, "name": "MA", "longname": "Mathematics"}],
    "te": [{"id": 10, "name": "SMI", "longname": "Smith"}],
    "ro": [{"id": 30, "name": "R101", "longname": "Room 101"}],
    "kl": [{"id": 1, "name": "1A", "longname": "Class 1A"}],
    "code": "cancelled",
    "lstext": "Klausur",
    "info": "Teacher absent",
}


class FakeTransport:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def __call__(self, url, body, headers):
        self.calls.append({"url": url, "payload": json.loads(body), "headers": headers})
        entry = self.script.pop(0)
        if isinstance(entry, Exception):
            raise entry
        status, response = entry
        return status, {}, json.dumps(response).encode("utf-8")


class ParseTest(unittest.TestCase):
    def test_parse_hmm(self):
        self.assertEqual(parse_hmm(800), 480)
        self.assertEqual(parse_hmm(1055), 655)
        self.assertEqual(parse_hmm(0), 0)

    def test_parse_untis_date(self):
        self.assertEqual(parse_untis_date(20240115), date(2024, 1, 15))
        self.assertEqual(parse_untis_date("20240115"), date(2024, 1, 15))

    def test_parse_lesson(self):
        lesson = parse_lesson(RAW_LESSON)
        self.assertEqual(lesson.id, 1001)
        self.assertEqual(lesson.day, date(2024, 1, 15))
        self.assertEqual((lesson.start_min, lesson.end_min), (480, 530))
        self.assertEqual(lesson.subject, "MA")
        self.assertEqual(lesson.subject_long, "Mathematics")
        self.assertEqual(lesson.teachers, ["SMI"])
        self.assertEqual(lesson.rooms, ["R101"])
        self.assertEqual(lesson.classes, ["1A"])
        self.assertEqual(lesson.classes_long, ["Class 1A"])
        self.assertTrue(lesson.cancelled)
        self.assertFalse(lesson.exam)
        self.assertEqual(lesson.exam_name, "")
        self.assertEqual(lesson.info, "Teacher absent")

    def test_exam_lstype(self):
        raw = dict(RAW_LESSON, code="", lstext="", lstype="ex")
        lesson = parse_lesson(raw)
        self.assertTrue(lesson.exam)
        self.assertEqual(lesson.exam_name, "")

    def test_lstext_alone_is_not_exam(self):
        lesson = parse_lesson(dict(RAW_LESSON, code="", lstext="MEDT-Basis-3D"))
        self.assertFalse(lesson.exam)
        self.assertEqual(lesson.exam_name, "")

    def test_exam_field_dict(self):
        lesson = parse_lesson(dict(RAW_LESSON, exam={"name": "Klausur"}, lstext=""))
        self.assertTrue(lesson.exam)
        self.assertEqual(lesson.exam_name, "Klausur")

    def test_exam_lstype_uses_lstext_as_name(self):
        lesson = parse_lesson(dict(RAW_LESSON, lstype="ex", lstext="Klausur"))
        self.assertTrue(lesson.exam)
        self.assertEqual(lesson.exam_name, "Klausur")

    def test_plain_string_fallbacks(self):
        raw = {"id": 1, "date": "20240115", "startTime": 800, "endTime": 850, "subject": "PH"}
        lesson = parse_lesson(raw)
        self.assertEqual(lesson.subject, "PH")
        self.assertFalse(lesson.exam)
        self.assertFalse(lesson.cancelled)


class ClientTest(unittest.TestCase):
    def make_client(self, script, env_extra=None):
        cfg = make_cfg(env_extra)["webuntis"]
        transport = FakeTransport(script)
        return WebUntisClient(cfg, LOGGER, request_fn=transport), transport

    def test_authenticate_with_totp_and_timetable(self):
        client, transport = self.make_client(
            [
                (200, {"jsonrpc": "2.0", "result": {"sessionId": "abc"}}),
                (200, {"jsonrpc": "2.0", "result": [RAW_LESSON]}),
            ],
            {"WU_TOTP_SECRET": "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"},
        )
        lessons = client.get_timetable(123, 5, date(2024, 1, 15), date(2024, 2, 15))
        self.assertEqual(len(lessons), 1)
        auth_params = transport.calls[0]["payload"]["params"]
        self.assertEqual(auth_params["user"], "student")
        self.assertEqual(auth_params["password"], "secret")
        self.assertRegex(auth_params["otp"], r"^\d{6}$")
        timetable_call = transport.calls[1]
        self.assertIn("JSESSIONID=abc", timetable_call["headers"]["Cookie"])
        options = timetable_call["payload"]["params"]["options"]
        self.assertEqual(options["element"], {"id": 123, "type": 5})
        self.assertEqual(options["startDate"], 20240115)
        self.assertEqual(options["endDate"], 20240215)
        self.assertTrue(options["showLsText"])
        self.assertEqual(options["subjectFields"], ["id", "name", "longname"])
        self.assertEqual(options["teacherFields"], ["id", "name", "longname"])
        self.assertEqual(options["roomFields"], ["id", "name", "longname"])
        self.assertEqual(options["klasseFields"], ["id", "name", "longname"])

    def test_authenticate_without_totp_has_no_otp_field(self):
        client, transport = self.make_client(
            [(200, {"jsonrpc": "2.0", "result": {"sessionId": "abc"}})]
        )
        client.authenticate()
        self.assertNotIn("otp", transport.calls[0]["payload"]["params"])

    def test_reauthenticates_on_session_error(self):
        client, transport = self.make_client(
            [
                (200, {"jsonrpc": "2.0", "result": {"sessionId": "s1"}}),
                (200, {"jsonrpc": "2.0", "error": {"message": "session expired"}}),
                (200, {"jsonrpc": "2.0", "result": {"sessionId": "s2"}}),
                (200, {"jsonrpc": "2.0", "result": [RAW_LESSON]}),
            ]
        )
        lessons = client.get_timetable(123, 5, date(2024, 1, 15), date(2024, 1, 20))
        self.assertEqual(len(lessons), 1)
        self.assertEqual(len(transport.calls), 4)
        self.assertIn("JSESSIONID=s2", transport.calls[3]["headers"]["Cookie"])

    def test_retries_transient_connection_reset(self):
        from unittest import mock

        client, transport = self.make_client(
            [
                ConnectionResetError(104, "Connection reset by peer"),
                (200, {"jsonrpc": "2.0", "result": {"sessionId": "s1"}}),
                (200, {"jsonrpc": "2.0", "result": [RAW_LESSON]}),
            ]
        )
        with mock.patch("app.webuntis.time.sleep"):
            lessons = client.get_timetable(123, 5, date(2024, 1, 15), date(2024, 1, 20))
        self.assertEqual(len(lessons), 1)
        self.assertEqual(len(transport.calls), 3)

    def test_gives_up_after_configured_attempts(self):
        from unittest import mock

        client, transport = self.make_client(
            [ConnectionResetError(104, "Connection reset by peer")] * 3,
            {"WU_RETRIES": "3"},
        )
        with mock.patch("app.webuntis.time.sleep"):
            with self.assertRaises(WebUntisError):
                client.get_timetable(123, 5, date(2024, 1, 15), date(2024, 1, 20))
        self.assertEqual(len(transport.calls), 3)

    def test_fallback_to_simple_params(self):
        client, transport = self.make_client(
            [
                (200, {"jsonrpc": "2.0", "result": {"sessionId": "s1"}}),
                (200, {"jsonrpc": "2.0", "error": {"message": "unknown options"}}),
                (200, {"jsonrpc": "2.0", "result": [RAW_LESSON]}),
            ]
        )
        lessons = client.get_timetable(123, 5, date(2024, 1, 15), date(2024, 1, 20))
        self.assertEqual(len(lessons), 1)
        self.assertEqual(len(transport.calls), 3)
        simple_call = transport.calls[-1]
        params = simple_call["payload"]["params"]
        self.assertEqual(params["id"], 123)
        self.assertEqual(params["type"], 5)

    def test_element_error_does_not_reauthenticate_or_fallback(self):
        client, transport = self.make_client(
            [
                (200, {"jsonrpc": "2.0", "result": {"sessionId": "s1"}}),
                (200, {"jsonrpc": "2.0", "error": {"message": "no such element elementId:12345, elementType:5"}}),
            ]
        )
        with self.assertRaises(WebUntisError):
            client.get_timetable(12345, 5, date(2024, 1, 15), date(2024, 1, 20))
        self.assertEqual(len(transport.calls), 2)

    def test_http_401_triggers_reauthentication(self):
        client, transport = self.make_client(
            [
                (200, {"jsonrpc": "2.0", "result": {"sessionId": "s1"}}),
                (401, {"error": {"message": "unauthorized"}}),
                (200, {"jsonrpc": "2.0", "result": {"sessionId": "s2"}}),
                (200, {"jsonrpc": "2.0", "result": [RAW_LESSON]}),
            ]
        )
        lessons = client.get_timetable(123, 5, date(2024, 1, 15), date(2024, 1, 20))
        self.assertEqual(len(lessons), 1)
        self.assertEqual(len(transport.calls), 4)
        self.assertIn("JSESSIONID=s2", transport.calls[3]["headers"]["Cookie"])


if __name__ == "__main__":
    unittest.main()
