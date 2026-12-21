import copy

LIST_FIELDS = ("teachers", "teachers_long", "rooms", "rooms_long", "classes")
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


def can_merge(group, lesson, mcfg):
    if group.day != lesson.day:
        return False
    if group.end_min != lesson.start_min:
        return False
    if group.exam != lesson.exam:
        return False
    if _merge_category(group, mcfg) != _merge_category(lesson, mcfg):
        return False
    if group.subject != lesson.subject:
        return False
    if mcfg["strict_teacher"] and group.teachers != lesson.teachers:
        return False
    if mcfg["strict_room"] and group.rooms != lesson.rooms:
        return False
    if mcfg["strict_class"] and group.classes != lesson.classes:
        return False
    if not mcfg["allow_metadata_loss"]:
        for field_name in METADATA_FIELDS:
            if getattr(group, field_name) != getattr(lesson, field_name):
                return False
    return True


def _merge_pair(group, lesson, mcfg):
    merged = copy.copy(group)
    merged.end_min = lesson.end_min
    merged.parts = group.parts + lesson.parts
    for field_name in LIST_FIELDS:
        setattr(merged, field_name, _distinct(getattr(group, field_name) + getattr(lesson, field_name)))
    merged.subject_long = _join_distinct(group.subject_long, lesson.subject_long)
    for field_name in METADATA_FIELDS:
        setattr(merged, field_name, _join_distinct(getattr(group, field_name), getattr(lesson, field_name)))
    return merged


def merge_lessons(lessons, mcfg):
    if not mcfg["enabled"]:
        return list(lessons)
    merged = []
    for lesson in sorted(lessons, key=lambda item: (item.day, item.start_min, item.end_min, item.id)):
        if merged and can_merge(merged[-1], lesson, mcfg):
            merged[-1] = _merge_pair(merged[-1], lesson, mcfg)
        else:
            merged.append(lesson)
    return merged
