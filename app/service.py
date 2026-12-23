import threading
import time
from datetime import datetime, time as dt_time, timedelta
from zoneinfo import ZoneInfo

from .ics import build_calendar
from .merge import merge_lessons
from .templates import render_template
from .webuntis import WebUntisClient


class UpstreamUnavailable(Exception):
    pass


def apply_subject_filter(lessons, tcfg):
    include = tcfg.get("subject_include") or set()
    exclude = tcfg.get("subject_exclude") or set()
    if not include and not exclude:
        return list(lessons)
    result = []
    for lesson in lessons:
        candidates = {lesson.subject.lower(), lesson.subject_long.lower()} - {""}
        if include and not (candidates & include):
            continue
        if exclude and (candidates & exclude):
            continue
        result.append(lesson)
    return result


def lessons_to_events(lessons, cfg, tz):
    tcfg = cfg["templates"]
    events = []
    for lesson in lessons:
        if lesson.cancelled and cfg["cancelled"]["keep"] == "skip":
            continue
        if lesson.exam and cfg["exams"]["mode"] == "skip":
            continue
        start_dt = datetime.combine(lesson.day, dt_time(lesson.start_min // 60, lesson.start_min % 60), tz)
        end_dt = datetime.combine(lesson.day, dt_time(lesson.end_min // 60, lesson.end_min % 60), tz)
        exam_active = lesson.exam and cfg["exams"]["mark"]
        cancelled_active = lesson.cancelled and cfg["cancelled"]["mark"]
        summary = render_template(
            tcfg["title"], lesson, tcfg, start_dt, end_dt, exam_active, cancelled_active
        )
        description = render_template(
            tcfg["description"], lesson, tcfg, start_dt, end_dt, exam_active, cancelled_active
        )
        if lesson.cancelled and cfg["cancelled"]["title_prefix"]:
            summary = cfg["cancelled"]["title_prefix"] + summary
        events.append(
            {
                "lesson": lesson,
                "start_dt": start_dt,
                "end_dt": end_dt,
                "summary": summary,
                "description": description,
                "location": ", ".join(lesson.rooms) or tcfg["default_room"],
            }
        )
    return events


class TimetableService:
    def __init__(self, cfg, logger, client=None):
        self.cfg = cfg
        self.log = logger
        self.client = client or WebUntisClient(cfg["webuntis"], logger)
        self.tz = ZoneInfo(cfg["ics"]["timezone"])
        self._cache = None
        self._retry_after = 0.0
        self._last_error = None
        self._lock = threading.Lock()

    def date_range(self):
        tcfg = self.cfg["timetable"]
        today = datetime.now(self.tz).date()
        start = today - timedelta(days=int(tcfg["days_back"]))
        end = today + timedelta(days=int(tcfg["days_forward"]))
        if tcfg["align_to_week"]:
            start -= timedelta(days=start.weekday())
            end += timedelta(days=6 - end.weekday())
        return start, end

    def get_ics(self):
        max_age = int(self.cfg["cache"]["max_age"])
        with self._lock:
            now = time.monotonic()
            if self._cache is not None:
                age = now - self._cache["fetched_at"]
                if age < max_age:
                    self.log.info("cache_hit", age_seconds=round(age, 1), events=self._cache["count"])
                    return self._cache["ics"], "hit"
            if now < self._retry_after:
                if self._cache is not None:
                    return self._cache["ics"], "stale"
                raise UpstreamUnavailable(str(self._last_error))
            return self._regenerate_locked(max_age)

    def _regenerate_locked(self, max_age):
        started = time.monotonic()
        try:
            ics, count = self._generate()
        except Exception as error:
            self._last_error = error
            self._retry_after = started + max_age
            if self._cache is not None:
                age = time.monotonic() - self._cache["fetched_at"]
                self.log.warning(
                    "upstream_failed_serving_stale",
                    error=str(error),
                    stale_age_seconds=round(age, 1),
                )
                return self._cache["ics"], "stale"
            self.log.error("upstream_failed_no_cache", error=str(error))
            raise
        self._retry_after = 0.0
        self._last_error = None
        self._cache = {"ics": ics, "fetched_at": time.monotonic(), "count": count}
        self.log.info(
            "cache_miss_regenerated",
            events=count,
            duration_ms=round((time.monotonic() - started) * 1000, 1),
        )
        return ics, "miss"

    def _generate(self):
        start, end = self.date_range()
        tcfg = self.cfg["timetable"]
        self.log.info("upstream_fetch", element_id=tcfg["element_id"], start=start.isoformat(), end=end.isoformat())
        lessons = self.client.get_timetable(tcfg["element_id"], tcfg["element_type"], start, end)
        lessons = apply_subject_filter(lessons, tcfg)
        merged = merge_lessons(lessons, self.cfg["merging"])
        events = lessons_to_events(merged, self.cfg, self.tz)
        return build_calendar(events, self.cfg), len(events)
