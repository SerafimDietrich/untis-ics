from dataclasses import dataclass, field
from datetime import date

CANCELLED_CODES = {"cancelled", "cancellation"}


@dataclass
class Lesson:
    id: int
    day: date
    start_min: int
    end_min: int
    subject: str = ""
    subject_long: str = ""
    teachers: list = field(default_factory=list)
    teachers_long: list = field(default_factory=list)
    rooms: list = field(default_factory=list)
    rooms_long: list = field(default_factory=list)
    classes: list = field(default_factory=list)
    classes_long: list = field(default_factory=list)
    code: str = ""
    exam: bool = False
    exam_name: str = ""
    lstext: str = ""
    info: str = ""
    subst_text: str = ""
    parts: int = 1
    last_duration: int = 0

    @property
    def cancelled(self):
        return self.code.strip().lower() in CANCELLED_CODES

    @property
    def irregular(self):
        return self.code.strip().lower() == "irregular"

    @property
    def category(self):
        if self.cancelled:
            return "cancelled"
        if self.irregular:
            return "irregular"
        return "normal"
