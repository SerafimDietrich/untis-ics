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


def _exact_key(lesson, mcfg):
    key = [
        lesson.day,
        lesson.subject,
        _merge_category(lesson, mcfg),
        lesson.exam,
        tuple(lesson.teachers),
        tuple(lesson.rooms),
        tuple(lesson.classes),
    ]
    if not mcfg["allow_metadata_loss"]:
        key.extend(getattr(lesson, field_name) for field_name in METADATA_FIELDS)
    return tuple(key)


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


def _duration(lesson):
    return lesson.last_duration or (lesson.end_min - lesson.start_min)


def _is_short_break(group, lesson, mcfg):
    gap = lesson.start_min - group.end_min
    limit = mcfg.get("max_break_minutes")
    if limit is not None:
        return gap <= limit
    return gap < min(_duration(group), _duration(lesson))


def _merge_pair(group, lesson):
    merged = copy.copy(group)
    merged.end_min = max(group.end_min, lesson.end_min)
    merged.parts = group.parts + lesson.parts
    merged.last_duration = _duration(lesson)
    for field_name in LIST_FIELDS:
        setattr(merged, field_name, _distinct(getattr(group, field_name) + getattr(lesson, field_name)))
    merged.subject_long = _join_distinct(group.subject_long, lesson.subject_long)
    for field_name in METADATA_FIELDS:
        setattr(merged, field_name, _join_distinct(getattr(group, field_name), getattr(lesson, field_name)))
    return merged


def _sort_key(lesson):
    return (lesson.day, lesson.start_min, lesson.end_min, lesson.id)


def _merge_bucket(lessons, mcfg):
    groups = []
    current = None
    for lesson in sorted(lessons, key=_sort_key):
        if current is None:
            current = lesson
            continue
        if lesson.start_min <= current.end_min or _is_short_break(current, lesson, mcfg):
            current = _merge_pair(current, lesson)
        else:
            groups.append(current)
            current = lesson
    if current is not None:
        groups.append(current)
    return groups


def _merge_groups(groups, mcfg):
    result = []
    for group in sorted(groups, key=_sort_key):
        candidate = None
        for other in result:
            if other.end_min > group.start_min:
                continue
            gap = group.start_min - other.end_min
            if gap > 0 and not _is_short_break(other, group, mcfg):
                continue
            new_end = max(other.end_min, group.end_min)
            if any(
                other_group is not other
                and other_group.start_min < new_end
                and other_group.end_min > other.start_min
                for other_group in result
            ):
                continue
            if candidate is None or other.end_min > candidate.end_min:
                candidate = other
        if candidate is None:
            result.append(group)
        else:
            result[result.index(candidate)] = _merge_pair(candidate, group)
    return result


def merge_lessons(lessons, mcfg):
    if not mcfg["enabled"]:
        return list(lessons)
    exact_buckets = {}
    for lesson in lessons:
        exact_buckets.setdefault(_exact_key(lesson, mcfg), []).append(lesson)
    exact_groups = []
    for bucket in exact_buckets.values():
        exact_groups.extend(_merge_bucket(bucket, mcfg))
    strict_buckets = {}
    for group in exact_groups:
        strict_buckets.setdefault(_merge_key(group, mcfg), []).append(group)
    merged = []
    for bucket in strict_buckets.values():
        merged.extend(_merge_groups(bucket, mcfg))
    merged.sort(key=_sort_key)
    return merged
