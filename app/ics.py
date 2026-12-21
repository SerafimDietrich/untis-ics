import hashlib
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

PRODID = "-//webuntis-ics//EN"


def escape_text(value):
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def fold_line(line, limit=75):
    if len(line.encode("utf-8")) <= limit:
        return [line]
    parts = []
    current = ""
    current_len = 0
    for char in line:
        char_len = len(char.encode("utf-8"))
        max_len = limit if not parts else limit - 1
        if current and current_len + char_len > max_len:
            parts.append(current)
            current = char
            current_len = char_len
        else:
            current += char
            current_len += char_len
    parts.append(current)
    return [parts[0]] + [" " + part for part in parts[1:]]


def lesson_uid(lesson, cfg):
    basis = "|".join(
        [
            str(cfg["webuntis"]["school"]),
            str(cfg["timetable"]["element_type"]),
            str(cfg["timetable"]["element_id"]),
            str(lesson.id),
            lesson.day.isoformat(),
            str(lesson.start_min),
        ]
    )
    digest = hashlib.sha256(basis.encode("utf-8")).hexdigest()
    return f"{digest}@webuntis-ics"


def build_calendar(events, cfg, now=None):
    tz_name = cfg["ics"]["timezone"]
    ZoneInfo(tz_name)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape_text(cfg['ics']['calname'])}",
        f"X-WR-TIMEZONE:{tz_name}",
    ]
    dtstamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    for event in events:
        lesson = event["lesson"]
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{lesson_uid(lesson, cfg)}",
                f"DTSTAMP:{dtstamp}",
                f"DTSTART;TZID={tz_name}:{event['start_dt'].strftime('%Y%m%dT%H%M%S')}",
                f"DTEND;TZID={tz_name}:{event['end_dt'].strftime('%Y%m%dT%H%M%S')}",
                f"SUMMARY:{escape_text(event['summary'])}",
                f"DESCRIPTION:{escape_text(event['description'])}",
                f"LOCATION:{escape_text(event['location'])}",
            ]
        )
        if lesson.cancelled and cfg["cancelled"]["ics_status"]:
            lines.append("STATUS:CANCELLED")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    physical_lines = []
    for line in lines:
        physical_lines.extend(fold_line(line))
    return "\r\n".join(physical_lines) + "\r\n"
