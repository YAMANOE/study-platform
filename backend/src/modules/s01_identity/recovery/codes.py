"""Recovery codes: one student's each, stored as a digest."""

import hashlib
import uuid

from ...common.one_time_codes import as_read, draw_code


def code_for(student_id: uuid.UUID, operation_id: uuid.UUID) -> str:
    """The code this operation issues. A retry whose first answer was lost gets the same one."""
    return draw_code(f"recovery-code:{student_id}:{operation_id}")


def digest_of(student_id: uuid.UUID, typed: str) -> str:
    """What is stored, and compared with."""
    return hashlib.sha256(f"{student_id}:{as_read(typed)}".encode()).hexdigest()
