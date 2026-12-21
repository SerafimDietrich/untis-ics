from datetime import date

from app.config import load_config
from app.models import Lesson

BASE_ENV = {
    "WU_SCHOOL": "demo",
    "WU_SERVER": "https://demo.webuntis.com",
    "WU_USERNAME": "student",
    "WU_PASSWORD": "secret",
    "WU_ELEMENT_ID": "123",
}


def make_cfg(env_extra=None, mutate=None):
    env = dict(BASE_ENV)
    if env_extra:
        env.update(env_extra)
    cfg = load_config(env=env)
    if mutate:
        mutate(cfg)
    return cfg


def make_lesson(lesson_id=1, day=date(2024, 1, 15), start=480, end=530, **kwargs):
    fields = {
        "subject": "MA",
        "subject_long": "Mathematics",
        "teachers": ["SMI"],
        "teachers_long": ["Smith"],
        "rooms": ["R101"],
        "rooms_long": ["Room 101"],
        "classes": ["1A"],
        "code": "",
    }
    fields.update(kwargs)
    return Lesson(id=lesson_id, day=day, start_min=start, end_min=end, **fields)
