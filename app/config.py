import copy
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    import yaml
except ImportError:
    yaml = None


class ConfigError(Exception):
    pass


DEFAULTS = {
    "webuntis": {
        "school": "",
        "server": "",
        "username": "",
        "password": "",
        "totp_secret": "",
        "user_agent": "webuntis-ics/1.0",
        "timeout": 30,
        "retries": 3,
    },
    "timetable": {
        "element_type": "STUDENT",
        "element_id": 0,
        "days_back": 0,
        "days_forward": 28,
        "align_to_week": True,
        "subject_include": [],
        "subject_exclude": [],
    },
    "ics": {
        "timezone": "Europe/Berlin",
        "calname": "WebUntis Timetable",
    },
    "templates": {
        "title": "{subject} {exam_short} {cancelled}",
        "description": "Subject: {subject_long}\nTeacher: {teacher}\nRoom: {room}\nClass: {class}\n{exam}",
        "default_subject": "No subject",
        "default_room": "",
        "placeholder_default": "",
        "cancelled_marker": "Cancelled",
        "exam_marker": "Exam",
        "exam_short_marker": "Exam",
    },
    "cancelled": {
        "keep": "keep",
        "mark": True,
        "title_prefix": "",
        "ics_status": True,
    },
    "exams": {
        "mode": "keep",
        "mark": True,
    },
    "merging": {
        "enabled": True,
        "strict_room": True,
        "strict_teacher": True,
        "strict_class": True,
        "allow_metadata_loss": False,
        "irregular_as_normal": True,
        "max_break_minutes": None,
    },
    "cache": {
        "max_age": 3600,
    },
    "http": {
        "host": "0.0.0.0",
        "port": 8080,
        "path": "/calendar.ics",
        "health_path": "/health",
        "bearer_token": "",
        "basic_auth": "",
    },
    "logging": {
        "level": "INFO",
    },
}

ELEMENT_TYPES = {
    "CLASS": 1,
    "KLASSE": 1,
    "TEACHER": 2,
    "SUBJECT": 3,
    "ROOM": 4,
    "STUDENT": 5,
}

ENV_MAP = {
    "WU_SCHOOL": ("webuntis", "school"),
    "WU_SERVER": ("webuntis", "server"),
    "WU_USERNAME": ("webuntis", "username"),
    "WU_PASSWORD": ("webuntis", "password"),
    "WU_TOTP_SECRET": ("webuntis", "totp_secret"),
    "WU_USER_AGENT": ("webuntis", "user_agent"),
    "WU_TIMEOUT": ("webuntis", "timeout"),
    "WU_RETRIES": ("webuntis", "retries"),
    "WU_ELEMENT_TYPE": ("timetable", "element_type"),
    "WU_ELEMENT_ID": ("timetable", "element_id"),
    "WU_DAYS_BACK": ("timetable", "days_back"),
    "WU_DAYS_FORWARD": ("timetable", "days_forward"),
    "WU_SUBJECT_INCLUDE": ("timetable", "subject_include"),
    "WU_SUBJECT_EXCLUDE": ("timetable", "subject_exclude"),
    "ICS_TIMEZONE": ("ics", "timezone"),
    "ICS_CALNAME": ("ics", "calname"),
    "TEMPLATE_TITLE": ("templates", "title"),
    "TEMPLATE_DESCRIPTION": ("templates", "description"),
    "DEFAULT_SUBJECT": ("templates", "default_subject"),
    "DEFAULT_ROOM": ("templates", "default_room"),
    "PLACEHOLDER_DEFAULT": ("templates", "placeholder_default"),
    "CANCELLED_MARKER": ("templates", "cancelled_marker"),
    "EXAM_MARKER": ("templates", "exam_marker"),
    "EXAM_SHORT_MARKER": ("templates", "exam_short_marker"),
    "CANCELLED_KEEP": ("cancelled", "keep"),
    "CANCELLED_MARK": ("cancelled", "mark"),
    "CANCELLED_TITLE_PREFIX": ("cancelled", "title_prefix"),
    "CANCELLED_ICS_STATUS": ("cancelled", "ics_status"),
    "EXAMS_MODE": ("exams", "mode"),
    "EXAMS_MARK": ("exams", "mark"),
    "MERGE_ENABLED": ("merging", "enabled"),
    "MERGE_STRICT_ROOM": ("merging", "strict_room"),
    "MERGE_STRICT_TEACHER": ("merging", "strict_teacher"),
    "MERGE_STRICT_CLASS": ("merging", "strict_class"),
    "MERGE_ALLOW_METADATA_LOSS": ("merging", "allow_metadata_loss"),
    "MERGE_IRREGULAR_AS_NORMAL": ("merging", "irregular_as_normal"),
    "MERGE_MAX_BREAK_MINUTES": ("merging", "max_break_minutes"),
    "CACHE_MAX_AGE": ("cache", "max_age"),
    "HTTP_HOST": ("http", "host"),
    "HTTP_PORT": ("http", "port"),
    "HTTP_PATH": ("http", "path"),
    "HTTP_BEARER_TOKEN": ("http", "bearer_token"),
    "HTTP_BASIC_AUTH": ("http", "basic_auth"),
    "LOG_LEVEL": ("logging", "level"),
}

TRUE_VALUES = {"1", "true", "yes", "on"}
FALSE_VALUES = {"0", "false", "no", "off"}


def _coerce(value, reference):
    if isinstance(reference, bool):
        lowered = str(value).strip().lower()
        if lowered in TRUE_VALUES:
            return True
        if lowered in FALSE_VALUES:
            return False
        raise ConfigError(f"invalid boolean value: {value!r}")
    if isinstance(reference, int):
        return int(value)
    if isinstance(reference, list):
        return [item.strip() for item in str(value).split(",") if item.strip()]
    return str(value)


def _deep_merge(base, overlay):
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


def _get_path(cfg, path):
    value = cfg
    for key in path:
        value = value[key]
    return value


def _set_path(cfg, path, value):
    target = cfg
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value


def load_config(path=None, env=None):
    env = os.environ if env is None else env
    if path is None:
        path = env.get("WEBUNTIS_ICS_CONFIG")
    if path is None and os.path.exists("config.yaml"):
        path = "config.yaml"

    cfg = copy.deepcopy(DEFAULTS)
    if path:
        text = Path(path).read_text(encoding="utf-8")
        if yaml is not None:
            data = yaml.safe_load(text) or {}
        else:
            data = json.loads(text)
        if not isinstance(data, dict):
            raise ConfigError(f"config file {path} must contain a mapping")
        _deep_merge(cfg, data)

    for name, value in env.items():
        if name in ENV_MAP and str(value) != "":
            path_keys = ENV_MAP[name]
            reference = _get_path(DEFAULTS, path_keys)
            _set_path(cfg, path_keys, _coerce(value, reference))

    _normalize(cfg)
    return cfg


def _normalize(cfg):
    element_type = cfg["timetable"]["element_type"]
    if isinstance(element_type, str):
        key = element_type.strip().upper()
        if key in ELEMENT_TYPES:
            cfg["timetable"]["element_type"] = ELEMENT_TYPES[key]
        else:
            try:
                cfg["timetable"]["element_type"] = int(key)
            except ValueError:
                raise ConfigError(f"unknown timetable.element_type: {element_type!r}")
    else:
        cfg["timetable"]["element_type"] = int(element_type)
    if cfg["timetable"]["element_type"] not in ELEMENT_TYPES.values():
        raise ConfigError(f"invalid timetable.element_type: {element_type!r}")
    cfg["timetable"]["element_id"] = int(cfg["timetable"]["element_id"])

    for key in ("subject_include", "subject_exclude"):
        cfg["timetable"][key] = {str(item).lower() for item in cfg["timetable"][key]}

    max_break = cfg["merging"].get("max_break_minutes")
    cfg["merging"]["max_break_minutes"] = None if max_break in (None, "") else int(max_break)

    try:
        ZoneInfo(cfg["ics"]["timezone"])
    except ZoneInfoNotFoundError:
        raise ConfigError(f"unknown ics.timezone: {cfg['ics']['timezone']!r}")

    if cfg["cancelled"]["keep"] not in ("keep", "skip"):
        raise ConfigError("cancelled.keep must be 'keep' or 'skip'")
    if cfg["exams"]["mode"] not in ("keep", "skip"):
        raise ConfigError("exams.mode must be 'keep' or 'skip'")
    if not str(cfg["http"]["path"]).startswith("/"):
        cfg["http"]["path"] = "/" + str(cfg["http"]["path"])

    missing = []
    for section, key in (
        ("webuntis", "school"),
        ("webuntis", "server"),
        ("webuntis", "username"),
        ("webuntis", "password"),
    ):
        if not cfg[section][key]:
            missing.append(f"{section}.{key}")
    if not cfg["timetable"]["element_id"]:
        missing.append("timetable.element_id")
    if missing:
        raise ConfigError("missing required configuration: " + ", ".join(missing))


def config_summary(cfg):
    summary = copy.deepcopy(cfg)
    for key in ("subject_include", "subject_exclude"):
        summary["timetable"][key] = sorted(summary["timetable"][key])
    summary["webuntis"]["password"] = "***" if cfg["webuntis"]["password"] else ""
    summary["webuntis"]["totp_secret"] = "***" if cfg["webuntis"]["totp_secret"] else ""
    for key in ("bearer_token", "basic_auth"):
        summary["http"][key] = "***" if cfg["http"][key] else ""
    return summary
