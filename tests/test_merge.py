import unittest
from datetime import date

from app.merge import merge_lessons

from helpers import make_cfg, make_lesson

DAY = date(2024, 1, 15)


def merging_cfg(**overrides):
    cfg = make_cfg()
    cfg["merging"].update(overrides)
    return cfg["merging"]


class MergeTest(unittest.TestCase):
    def test_adjacent_identical_lessons_merge(self):
        lessons = [
            make_lesson(1, DAY, 480, 530),
            make_lesson(2, DAY, 530, 580),
        ]
        merged = merge_lessons(lessons, merging_cfg())
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].parts, 2)
        self.assertEqual((merged[0].start_min, merged[0].end_min), (480, 580))
        self.assertEqual(merged[0].id, 1)

    def test_long_break_blocks_merge(self):
        lessons = [
            make_lesson(1, DAY, 480, 530),
            make_lesson(2, DAY, 600, 650),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg())), 2)

    def test_short_break_is_ignored_when_merging(self):
        lessons = [
            make_lesson(1, DAY, 480, 530),
            make_lesson(2, DAY, 545, 595),
        ]
        merged = merge_lessons(lessons, merging_cfg())
        self.assertEqual(len(merged), 1)
        self.assertEqual((merged[0].start_min, merged[0].end_min), (480, 595))

    def test_break_as_long_as_lesson_blocks_merge(self):
        lessons = [
            make_lesson(1, DAY, 480, 530),
            make_lesson(2, DAY, 580, 630),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg())), 2)

    def test_fixed_max_break_minutes(self):
        lessons = [
            make_lesson(1, DAY, 480, 530),
            make_lesson(2, DAY, 560, 610),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg(max_break_minutes=20))), 2)
        merged = merge_lessons(lessons, merging_cfg(max_break_minutes=30))
        self.assertEqual(len(merged), 1)

    def test_overlapping_lessons_of_other_subject_do_not_block_merge(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, subject="PAF"),
            make_lesson(2, DAY, 530, 580, subject="GDF"),
            make_lesson(3, DAY, 535, 585, subject="PAF"),
        ]
        merged = merge_lessons(lessons, merging_cfg())
        self.assertEqual(len(merged), 2)
        paf = [item for item in merged if item.subject == "PAF"]
        self.assertEqual(len(paf), 1)
        self.assertEqual((paf[0].start_min, paf[0].end_min), (480, 585))

    def test_overlapping_identical_lessons_merge(self):
        lessons = [
            make_lesson(1, DAY, 480, 580),
            make_lesson(2, DAY, 530, 580),
        ]
        merged = merge_lessons(lessons, merging_cfg())
        self.assertEqual(len(merged), 1)
        self.assertEqual((merged[0].start_min, merged[0].end_min), (480, 580))

    def test_different_day_blocks_merge(self):
        lessons = [
            make_lesson(1, DAY, 480, 530),
            make_lesson(2, date(2024, 1, 16), 480, 530),
        ]
        lessons[1].start_min = 530
        lessons[1].end_min = 580
        self.assertEqual(len(merge_lessons(lessons, merging_cfg())), 2)

    def test_chain_of_three(self):
        lessons = [
            make_lesson(1, DAY, 480, 530),
            make_lesson(2, DAY, 530, 580),
            make_lesson(3, DAY, 580, 630),
        ]
        merged = merge_lessons(lessons, merging_cfg())
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].parts, 3)
        self.assertEqual(merged[0].end_min, 630)

    def test_strict_room_blocks_merge(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, rooms=["R1"]),
            make_lesson(2, DAY, 530, 580, rooms=["R2"]),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg())), 2)

    def test_non_strict_room_merges_and_lists_values(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, rooms=["R1"]),
            make_lesson(2, DAY, 530, 580, rooms=["R2"]),
        ]
        merged = merge_lessons(lessons, merging_cfg(strict_room=False))
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].rooms, ["R1", "R2"])

    def test_non_strict_teacher_and_class(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, teachers=["A"], classes=["1A"]),
            make_lesson(2, DAY, 530, 580, teachers=["B"], classes=["1B"]),
        ]
        merged = merge_lessons(
            lessons, merging_cfg(strict_teacher=False, strict_class=False)
        )
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].teachers, ["A", "B"])
        self.assertEqual(merged[0].classes, ["1A", "1B"])

    def test_strict_teacher_keeps_different_teachers_separate(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, subject="MEDT", teachers=["STF"]),
            make_lesson(2, DAY, 530, 580, subject="MEDT", teachers=["WAG"]),
            make_lesson(3, DAY, 580, 630, subject="MEDT", teachers=["WAG"]),
        ]
        merged = merge_lessons(lessons, merging_cfg(strict_teacher=True))
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0].teachers, ["STF"])
        self.assertEqual((merged[0].start_min, merged[0].end_min), (480, 530))
        self.assertEqual(merged[1].teachers, ["WAG"])
        self.assertEqual((merged[1].start_min, merged[1].end_min), (530, 630))
        self.assertEqual(merged[1].parts, 2)

    def test_non_strict_teacher_lists_distinct_teachers(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, subject="MEDT", teachers=["STF"]),
            make_lesson(2, DAY, 530, 580, subject="MEDT", teachers=["WAG"]),
            make_lesson(3, DAY, 580, 630, subject="MEDT", teachers=["WAG"]),
        ]
        merged = merge_lessons(lessons, merging_cfg(strict_teacher=False))
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].teachers, ["STF", "WAG"])
        self.assertEqual((merged[0].start_min, merged[0].end_min), (480, 630))

    def test_overlapping_different_teachers_stay_separate_when_non_strict(self):
        lessons = [
            make_lesson(1, DAY, 400, 450, subject="MEDT", teachers=["STF"]),
            make_lesson(2, DAY, 530, 580, subject="MEDT", teachers=["STF"]),
            make_lesson(3, DAY, 530, 580, subject="MEDT", teachers=["WAG"]),
            make_lesson(4, DAY, 580, 630, subject="MEDT", teachers=["STF"]),
            make_lesson(5, DAY, 580, 630, subject="MEDT", teachers=["WAG"]),
        ]
        merged = merge_lessons(lessons, merging_cfg(strict_teacher=False))
        self.assertEqual(len(merged), 3)
        for event in merged:
            self.assertEqual(len(event.teachers), 1)
        stf = [event for event in merged if event.teachers == ["STF"]]
        wag = [event for event in merged if event.teachers == ["WAG"]]
        self.assertEqual(len(stf), 2)
        self.assertEqual((stf[0].start_min, stf[0].end_min), (400, 450))
        self.assertEqual((stf[1].start_min, stf[1].end_min), (530, 630))
        self.assertEqual(len(wag), 1)
        self.assertEqual((wag[0].start_min, wag[0].end_min), (530, 630))

    def test_subject_mismatch_always_blocks(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, subject="MA"),
            make_lesson(2, DAY, 530, 580, subject="PH"),
        ]
        merged_cfg = merging_cfg(strict_room=False, strict_teacher=False, strict_class=False)
        self.assertEqual(len(merge_lessons(lessons, merged_cfg)), 2)

    def test_cancelled_never_merges_with_normal(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, code="cancelled"),
            make_lesson(2, DAY, 530, 580, code=""),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg())), 2)

    def test_cancelled_merges_with_cancelled(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, code="cancelled"),
            make_lesson(2, DAY, 530, 580, code="cancelled"),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg())), 1)

    def test_exam_never_merges_with_non_exam(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, exam=True, exam_name="Test"),
            make_lesson(2, DAY, 530, 580, exam=False),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg())), 2)

    def test_exams_with_different_names_kept_separate_by_default(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, exam=True, exam_name="Test A"),
            make_lesson(2, DAY, 530, 580, exam=True, exam_name="Test B"),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg())), 2)

    def test_exams_with_different_names_merge_when_allowed(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, exam=True, exam_name="Test A"),
            make_lesson(2, DAY, 530, 580, exam=True, exam_name="Test B"),
        ]
        merged = merge_lessons(lessons, merging_cfg(allow_metadata_loss=True))
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].exam_name, "Test A, Test B")

    def test_different_info_kept_separate_by_default(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, info="Room change"),
            make_lesson(2, DAY, 530, 580, info=""),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg())), 2)

    def test_irregular_treated_as_normal_by_default(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, code="irregular"),
            make_lesson(2, DAY, 530, 580, code=""),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg())), 1)

    def test_irregular_kept_separate_when_configured(self):
        lessons = [
            make_lesson(1, DAY, 480, 530, code="irregular"),
            make_lesson(2, DAY, 530, 580, code=""),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg(irregular_as_normal=False))), 2)

    def test_merging_disabled(self):
        lessons = [
            make_lesson(1, DAY, 480, 530),
            make_lesson(2, DAY, 530, 580),
        ]
        self.assertEqual(len(merge_lessons(lessons, merging_cfg(enabled=False))), 2)

    def test_unsorted_input_is_sorted(self):
        lessons = [
            make_lesson(2, DAY, 530, 580),
            make_lesson(1, DAY, 480, 530),
        ]
        merged = merge_lessons(lessons, merging_cfg())
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].id, 1)


if __name__ == "__main__":
    unittest.main()
