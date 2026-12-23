import tempfile
import unittest
from pathlib import Path

from app.config import ConfigError, load_config

from helpers import BASE_ENV, make_cfg


class ConfigTest(unittest.TestCase):
    def test_defaults(self):
        cfg = make_cfg()
        self.assertEqual(cfg["timetable"]["element_type"], 5)
        self.assertEqual(cfg["timetable"]["element_id"], 123)
        self.assertEqual(cfg["ics"]["timezone"], "Europe/Berlin")
        self.assertTrue(cfg["merging"]["enabled"])
        self.assertTrue(cfg["merging"]["strict_room"])
        self.assertEqual(cfg["cache"]["max_age"], 3600)
        self.assertEqual(cfg["cache"]["failure_backoff"], 300)
        self.assertEqual(cfg["templates"]["normal_marker"], "normal")
        self.assertEqual(cfg["http"]["path"], "/calendar.ics")
        self.assertEqual(cfg["cancelled"]["keep"], "keep")

    def test_env_overrides_with_type_coercion(self):
        cfg = make_cfg(
            {
                "CACHE_MAX_AGE": "120",
                "MERGE_ENABLED": "false",
                "HTTP_PORT": "9090",
                "WU_SUBJECT_INCLUDE": "MA, PH",
                "ICS_TIMEZONE": "UTC",
            }
        )
        self.assertEqual(cfg["cache"]["max_age"], 120)
        self.assertIs(cfg["merging"]["enabled"], False)
        self.assertEqual(cfg["http"]["port"], 9090)
        self.assertEqual(cfg["timetable"]["subject_include"], {"ma", "ph"})
        self.assertEqual(cfg["ics"]["timezone"], "UTC")

    def test_empty_env_values_are_ignored(self):
        cfg = make_cfg({"CACHE_MAX_AGE": "", "MERGE_ENABLED": ""})
        self.assertEqual(cfg["cache"]["max_age"], 3600)
        self.assertIs(cfg["merging"]["enabled"], True)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.yaml"
            path.write_text(
                "webuntis:\n  school: s\n  server: https://s.webuntis.com\n"
                "  username: u\n  password: file-pass\n"
                "timetable:\n  element_id: 5\n",
                encoding="utf-8",
            )
            cfg = load_config(path=str(path), env={"WU_PASSWORD": ""})
        self.assertEqual(cfg["webuntis"]["password"], "file-pass")

    def test_failure_backoff_config(self):
        self.assertEqual(make_cfg({"CACHE_FAILURE_BACKOFF": "900"})["cache"]["failure_backoff"], 900)

    def test_max_break_minutes_config(self):
        self.assertIsNone(make_cfg()["merging"]["max_break_minutes"])
        self.assertEqual(make_cfg({"MERGE_MAX_BREAK_MINUTES": "25"})["merging"]["max_break_minutes"], 25)
        self.assertEqual(make_cfg({"MERGE_MAX_BREAK_MINUTES": "0"})["merging"]["max_break_minutes"], 0)

    def test_invalid_boolean_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg({"MERGE_ENABLED": "maybe"})

    def test_yaml_file_and_env_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.yaml"
            path.write_text(
                "webuntis:\n  school: file-school\n  server: https://file.webuntis.com\n"
                "  username: file-user\n  password: file-pass\n"
                "timetable:\n  element_id: 55\n  element_type: STUDENT\n"
                "templates:\n  title: '{subject}!'\n",
                encoding="utf-8",
            )
            env = {"WU_PASSWORD": "env-pass"}
            cfg = load_config(path=str(path), env=env)
        self.assertEqual(cfg["webuntis"]["school"], "file-school")
        self.assertEqual(cfg["webuntis"]["password"], "env-pass")
        self.assertEqual(cfg["timetable"]["element_id"], 55)
        self.assertEqual(cfg["templates"]["title"], "{subject}!")

    def test_json_config_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(
                '{"webuntis": {"school": "js", "server": "https://js.webuntis.com",'
                ' "username": "u", "password": "p"}, "timetable": {"element_id": 7}}',
                encoding="utf-8",
            )
            cfg = load_config(path=str(path), env={})
        self.assertEqual(cfg["webuntis"]["school"], "js")
        self.assertEqual(cfg["timetable"]["element_id"], 7)

    def test_missing_required_values_rejected(self):
        env = dict(BASE_ENV)
        del env["WU_ELEMENT_ID"]
        with self.assertRaises(ConfigError):
            load_config(env=env)

    def test_unknown_timezone_rejected(self):
        with self.assertRaises(ConfigError):
            make_cfg({"ICS_TIMEZONE": "Not/AZone"})

    def test_element_type_names_and_numbers(self):
        self.assertEqual(make_cfg({"WU_ELEMENT_TYPE": "KLASSE"})["timetable"]["element_type"], 1)
        self.assertEqual(make_cfg({"WU_ELEMENT_TYPE": "5"})["timetable"]["element_type"], 5)
        with self.assertRaises(ConfigError):
            make_cfg({"WU_ELEMENT_TYPE": "PLANET"})


if __name__ == "__main__":
    unittest.main()
