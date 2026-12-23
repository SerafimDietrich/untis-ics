import copy

LIST_FIELDS = ("teachers", "teachers_long", "rooms", "rooms_long", "classes", "classes_long")
METADATA_FIELDS = ("exam_name", "lstext", "info", "subst_text")


def _distinct(items):
    seen = set()
    result = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _join_distinct(first, second):
    return ", ".join(_distinct([first, second]))


def _merge_category(lesson, mcfg):
    if mcfg["irregular_as_normal"] and lesson.irregular:
        return "normal"
    return lesson.category


def _merge_key(lesson, mcfg):
    key = [lesson.day, lesson.subject, _merge_category(lesson, mcfg), lesson.exam]
    if mcfg["strict_teacher"]:
        key.append(tuple(lesson.teachers))
    if mcfg["strict_room"]:
        key.append(tuple(lesson.rooms))
    if mcfg["strict_class"]:
        key.append(tuple(lesson.classes))
    if not mcfg["allow_metadata_loss"]:
        key.extend(getattr(lesson, field_name) for field_name in METADATA_FIELDS)
    return tuple(key)


def _is_short_break(group, lesson, mcfg):
    gap = lesson.start_min - group.end_min
    limit = mcfg.get("max_break_minutes")
    if limit is not None:
        return gap <= limit
    previous = group.last_duration or (group.end_min - group.start_min)
    following = lesson.end_min - lesson.start_min
    return gap < min(previous, following)


def _merge_pair(group, lesson):
    merged = copy.copy(group)
    merged.end_min = max(group.end_min, lesson.end_min)
    merged.parts = group.parts + lesson.parts
    merged.last_duration = lesson.end_min - lesson.start_min
    for field_name in LIST_FIELDS:
        setattr(merged, field_name, _distinct(getattr(group, field_name) + getattr(lesson, field_name)))
    merged.subject_long = _join_distinct(group.subject_long, lesson.subject_long)
    for field_name in METADATA_FIELDS:
        setattr(merged, field_name, _join_distinct(getattr(group, field_name), getattr(lesson, field_name)))
    return merged


def merge_lessons(lessons, mcfg):
    if not mcfg["enabled"]:
        return list(lessons)
    buckets = {}
    for lesson in lessons:
        buckets.setdefault(_merge_key(lesson, mcfg), []).append(lesson)
    merged = []
    for bucket in buckets.values():
        bucket.sort(key=lambda item: (item.day, item.start_min, item.end_min, item.id))
        current = None
        for lesson in bucket:
            if current is None:
                current = lesson
                continue
            if current.day != lesson.day:
                merged.append(current)
                current = lesson
                continue
            if lesson.start_min <= current.end_min or _is_short_break(current, lesson, mcfg):
                current = _merge_pair(current, lesson)
            else:
                merged.append(current)
                current = lesson
        if current is not None:
            merged.append(current)
    merged.sort(key=lambda item: (item.day, item.start_min, item.end_min, item.id))
    return merged
