from enum import StrEnum


class MemberType(StrEnum):
    REGULAR = "regular"
    EX_OFFICIO = "ex_officio"


class Position(StrEnum):
    NONE = "None"
    SPEAKER = "Speaker"
    VICE_SPEAKER = "Vice-speaker"
    TREASURER = "Treasurer"
    SECRETARY = "Secretary"
    PARLEMENTARIAN = "Parlementarian"


MEMBER_TYPE_CHOICES = tuple((value.value, value.value) for value in MemberType)
POSITION_CHOICES = tuple((value.value, value.value) for value in Position)
