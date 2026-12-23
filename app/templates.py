import re

PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")
MARKER_KEYS = {"exam", "exam_short", "cancelled"}


def build_values(lesson, tcfg, start_dt, end_dt, exam_active, cancelled_active):
    placeholder_default = tcfg["placeholder_default"]
    subject = lesson.subject or tcfg["default_subject"]
    subject_long = lesson.subject_long or lesson.subject or tcfg["default_subject"]
    room = ", ".join(lesson.rooms) or tcfg["default_room"]

    if lesson.exam and exam_active:
        exam = lesson.exam_name or tcfg["exam_marker"]
        exam_short = tcfg["exam_short_marker"]
    else:
        exam = ""
        exam_short = ""
    cancelled = tcfg["cancelled_marker"] if (lesson.cancelled and cancelled_active) else ""

    values = {
        "subject": subject,
        "subject_long": subject_long,
        "teacher": ", ".join(lesson.teachers),
        "teacher_long": ", ".join(lesson.teachers_long or lesson.teachers),
        "room": room,
        "room_long": ", ".join(lesson.rooms_long or lesson.rooms) or tcfg["default_room"],
        "class": ", ".join(lesson.classes),
        "class_long": ", ".join(lesson.classes_long or lesson.classes),
        "date": start_dt.date().isoformat(),
        "start": start_dt.strftime("%H:%M"),
        "end": end_dt.strftime("%H:%M"),
        "code": lesson.code or "normal",
        "exam": exam,
        "exam_short": exam_short,
        "cancelled": cancelled,
        "info": lesson.info,
        "lstext": lesson.lstext,
    }
    resolved = {}
    for key, value in values.items():
        if value == "" and key not in MARKER_KEYS:
            resolved[key] = placeholder_default
        else:
            resolved[key] = value
    return resolved


def render_template(template, lesson, tcfg, start_dt, end_dt, exam_active=True, cancelled_active=True):
    values = build_values(lesson, tcfg, start_dt, end_dt, exam_active, cancelled_active)

    def replace(match):
        key = match.group(1)
        if key in values:
            return values[key]
        return tcfg["placeholder_default"]

    return PLACEHOLDER_RE.sub(replace, template or "")
