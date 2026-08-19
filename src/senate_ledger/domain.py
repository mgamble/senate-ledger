from datetime import datetime
from math import floor
from typing import Optional
from uuid import UUID, uuid5, NAMESPACE_URL

from eventsourcing.domain import Aggregate, event, DomainEvent
from eventsourcing.application import Application, EventSourcedLog

from senate_ledger.member_details import MemberType, Position
from senate_ledger.voting_units import VotingUnit


class Senator(Aggregate):
    @event("SenatorAdded")
    def __init__(
        self,
        name: str,
        email: str,
        voting_unit: VotingUnit,
        member_type: MemberType,
        position: Position,
        term_start: datetime,
        term_end: datetime,
    ) -> None:

        self.name = name
        self.email = email
        self.voting_unit = VotingUnit(voting_unit)
        self.member_type = MemberType(member_type)
        self.position = Position(position)
        self.term_start = term_start
        self.term_end = term_end
        self.meeting_absences: list[UUID] = []
        self.excused_absences: dict[UUID, str] = {}
        self.end_reason: Optional[str] = None

    @event("TermEnded")
    def end_service(self, reason: str, date: datetime) -> None:
        self.term_end = date
        self.end_reason = reason

    @event("SenatorDetailsCorrected")
    def correct_details(
        self,
        reason: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        voting_unit: Optional[VotingUnit] = None,
        member_type: Optional[MemberType] = None,
        position: Optional[Position] = None,
        term_start: Optional[datetime] = None,
        term_end: Optional[datetime] = None,
    ) -> None:
        if name is not None:
            self.name = name
        if email is not None:
            self.email = email
        if voting_unit is not None:
            self.voting_unit = VotingUnit(voting_unit)
        if member_type is not None:
            self.member_type = MemberType(member_type)
        if position is not None:
            self.position = Position(position)
        if term_start is not None:
            self.term_start = term_start
        if term_end is not None:
            self.term_end = term_end

    @event("SenatorServiceReinstated")
    def reinstate_service(self, term_end: datetime, reason: str) -> None:
        self.term_end = term_end
        self.end_reason = None

    @event("AbsenceRecorded")
    def record_absence(self, meeting_id: UUID) -> None:
        if meeting_id not in self.meeting_absences:
            self.meeting_absences.append(meeting_id)

    @event("AbsenceCleared")
    def clear_absence(self, meeting_id: UUID) -> None:
        if meeting_id in self.meeting_absences:
            self.meeting_absences.remove(meeting_id)

    @event("AbsenceExcused")
    def excuse_absence(self, meeting_id: UUID, reason: str) -> None:
        self.excused_absences[meeting_id] = reason
        if meeting_id in self.meeting_absences:
            self.meeting_absences.remove(meeting_id)

    @event("AbsenceExcuseRevoked")
    def revoke_excused_absence(self, meeting_id: UUID, reason: str) -> None:
        self.excused_absences.pop(meeting_id, None)


class Alternate(Aggregate):
    @event("AlternateAdded")
    def __init__(
        self,
        name: str,
        email: str,
        voting_unit: VotingUnit,
        term_start: datetime,
        term_end: datetime,
    ) -> None:
        self.name = name
        self.email = email
        self.voting_unit = VotingUnit(voting_unit)
        self.term_start = term_start
        self.term_end = term_end

    @event("AlternateDetailsCorrected")
    def correct_details(
        self,
        reason: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        voting_unit: Optional[VotingUnit] = None,
        term_start: Optional[datetime] = None,
        term_end: Optional[datetime] = None,
    ) -> None:
        if name is not None:
            self.name = name
        if email is not None:
            self.email = email
        if voting_unit is not None:
            self.voting_unit = VotingUnit(voting_unit)
        if term_start is not None:
            self.term_start = term_start
        if term_end is not None:
            self.term_end = term_end


class Meeting(Aggregate):
    @event("MeetingScheduled")
    def __init__(self, date: datetime, meeting_type: str = "regular") -> None:
        self.date = date
        self.type = meeting_type
        self.present: list[UUID] = []
        self.alternates: dict[UUID, UUID] = {}
        self.adjourned = False

    @event("AlternateRegistered")
    def seat_alternate(
        self,
        senator_id: UUID,
        alternate_id: UUID,
    ) -> None:
        self.alternates[senator_id] = alternate_id

    @event("AlternateUnseated")
    def unseat_alternate(self, senator_id: UUID, reason: str) -> None:
        self.alternates.pop(senator_id, None)

    @event("AttendanceRecorded")
    def record_attendance(
        self,
        senators: list[UUID],
    ) -> None:
        for senator_id in senators:
            if senator_id not in self.present:
                self.present.append(senator_id)

    @event("AttendanceReplaced")
    def replace_attendance(self, member_ids: list[UUID], reason: str) -> None:
        self.present = list(dict.fromkeys(member_ids))

    @event("MeetingRescheduled")
    def reschedule(self, date: datetime, reason: str) -> None:
        self.date = date

    @event("MeetingTypeCorrected")
    def correct_type(self, meeting_type: str, reason: str) -> None:
        self.type = meeting_type

    @event("MeetingAdjourned")
    def adjourn(self) -> None:
        self.adjourned = True


class SenatorIDLogged(DomainEvent):
    senator_id: UUID


class AlternateIDLogged(DomainEvent):
    alternate_id: UUID


class MeetingIDLogged(DomainEvent):
    meeting_id: UUID


class SenateLedger(Application):
    def __init__(self, env: Optional[dict[str, str]] = None) -> None:
        super().__init__(env=env)
        self.senator_log = EventSourcedLog(
            events=self.events,
            originator_id=uuid5(
                NAMESPACE_URL,
                "/einstein-senate/senators",
            ),
            logged_cls=SenatorIDLogged,
        )
        self.alternate_log = EventSourcedLog(
            events=self.events,
            originator_id=uuid5(
                NAMESPACE_URL,
                "/einstein-senate/alternates",
            ),
            logged_cls=AlternateIDLogged,
        )
        self.meeting_log = EventSourcedLog(
            events=self.events,
            originator_id=uuid5(
                NAMESPACE_URL,
                "/einstein-senate/meetings",
            ),
            logged_cls=MeetingIDLogged,
        )

    def add_senator(
        self,
        name: str,
        email: str,
        voting_unit: VotingUnit,
        member_type: MemberType,
        position: Position,
        term_start: datetime,
        term_end: datetime,
    ) -> UUID:
        validated_position = Position(position)
        self._require_position_available(
            validated_position,
            term_start,
            term_end,
        )
        senator = Senator(
            name,
            email,
            voting_unit,
            member_type,
            validated_position,
            term_start,
            term_end,
        )
        log_entry = self.senator_log.trigger_event(
            senator_id=senator.id,
        )
        self.save(senator, log_entry)
        return senator.id

    def end_senator(
        self, id: UUID, reason: str, date: Optional[datetime] = None
    ) -> None:
        self._require_reason(reason)
        senator = self.repository.get(id)
        assert isinstance(senator, Senator)
        senator.end_service(reason, date or datetime.now())
        self.save(senator)

    def correct_senator(
        self,
        senator_id: UUID,
        reason: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        voting_unit: Optional[VotingUnit] = None,
        member_type: Optional[MemberType] = None,
        position: Optional[Position] = None,
        term_start: Optional[datetime] = None,
        term_end: Optional[datetime] = None,
    ) -> None:
        self._require_reason(reason)
        changes = (name, email, voting_unit, member_type, position, term_start, term_end)
        if all(value is None for value in changes):
            raise ValueError("Provide at least one senator detail to correct")

        senator = self.repository.get(senator_id)
        assert isinstance(senator, Senator)
        corrected_start = term_start if term_start is not None else senator.term_start
        corrected_end = term_end if term_end is not None else senator.term_end
        if corrected_start > corrected_end:
            raise ValueError("A senator's term start cannot be after the term end")
        corrected_position = (
            Position(position) if position is not None else senator.position
        )
        self._require_position_available(
            corrected_position,
            corrected_start,
            corrected_end,
            exclude_id=senator.id,
        )
        senator.correct_details(
            reason,
            name,
            email,
            voting_unit,
            member_type,
            position,
            term_start,
            term_end,
        )
        for meeting in self.meetings():
            self._reconcile_senator_absence(meeting, senator)
        self.save(senator)

    def reinstate_senator(
        self, senator_id: UUID, term_end: datetime, reason: str
    ) -> None:
        self._require_reason(reason)
        senator = self.repository.get(senator_id)
        assert isinstance(senator, Senator)
        if term_end < senator.term_start:
            raise ValueError("A senator's term end cannot precede the term start")
        self._require_position_available(
            senator.position,
            senator.term_start,
            term_end,
            exclude_id=senator.id,
        )
        senator.reinstate_service(term_end, reason)
        for meeting in self.meetings():
            self._reconcile_senator_absence(meeting, senator)
        self.save(senator)

    def add_alternate(
        self,
        name: str,
        email: str,
        voting_unit: VotingUnit,
        term_start: datetime,
        term_end: datetime,
    ) -> UUID:
        alternate = Alternate(name, email, voting_unit, term_start, term_end)
        log_entry = self.alternate_log.trigger_event(alternate_id=alternate.id)
        self.save(alternate, log_entry)
        return alternate.id

    def correct_alternate(
        self,
        alternate_id: UUID,
        reason: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        voting_unit: Optional[VotingUnit] = None,
        term_start: Optional[datetime] = None,
        term_end: Optional[datetime] = None,
    ) -> None:
        self._require_reason(reason)
        changes = (name, email, voting_unit, term_start, term_end)
        if all(value is None for value in changes):
            raise ValueError("Provide at least one alternate detail to correct")

        alternate = self.repository.get(alternate_id)
        assert isinstance(alternate, Alternate)
        corrected_start = term_start if term_start is not None else alternate.term_start
        corrected_end = term_end if term_end is not None else alternate.term_end
        if corrected_start > corrected_end:
            raise ValueError("An alternate's term start cannot be after the term end")
        alternate.correct_details(
            reason, name, email, voting_unit, term_start, term_end
        )
        self.save(alternate)

    def senators(self) -> list[Senator]:
        return [
            self.repository.get(entry.senator_id) for entry in self.senator_log.get()
        ]

    def alternates(self) -> list[Alternate]:
        return [
            self.repository.get(entry.alternate_id)
            for entry in self.alternate_log.get()
        ]

    def meetings(self) -> list[Meeting]:
        return [
            self.repository.get(entry.meeting_id) for entry in self.meeting_log.get()
        ]

    def schedule_meeting(self, date: datetime, meeting_type: str = "regular") -> UUID:
        meeting = Meeting(date, meeting_type)
        log_entry = self.meeting_log.trigger_event(
            meeting_id=meeting.id,
        )
        self.save(meeting, log_entry)
        return meeting.id

    def seat_alternate(
        self,
        meeting_id: UUID,
        senator_id: UUID,
        alternate_id: UUID,
    ) -> None:
        meeting = self.repository.get(meeting_id)
        senator = self.repository.get(senator_id)
        alternate = self.repository.get(alternate_id)
        assert isinstance(meeting, Meeting)
        assert isinstance(senator, Senator)
        assert isinstance(alternate, Alternate)
        if senator.voting_unit != alternate.voting_unit:
            raise ValueError("An alternate must belong to the senator's voting unit")
        meeting.seat_alternate(senator.id, alternate.id)
        modified = self._reconcile_meeting_absences(meeting)
        self.save(meeting, *modified)

    def unseat_alternate(
        self, meeting_id: UUID, senator_id: UUID, reason: str
    ) -> None:
        self._require_reason(reason)
        meeting = self.repository.get(meeting_id)
        assert isinstance(meeting, Meeting)
        if senator_id not in meeting.alternates:
            raise ValueError("The senator has no seated alternate at this meeting")
        meeting.unseat_alternate(senator_id, reason)
        modified = self._reconcile_meeting_absences(meeting)
        self.save(meeting, *modified)

    def reschedule_meeting(
        self, meeting_id: UUID, date: datetime, reason: str
    ) -> None:
        self._require_reason(reason)
        meeting = self.repository.get(meeting_id)
        assert isinstance(meeting, Meeting)
        meeting.reschedule(date, reason)
        modified = self._reconcile_meeting_absences(meeting)
        self.save(meeting, *modified)

    def correct_meeting_type(
        self, meeting_id: UUID, meeting_type: str, reason: str
    ) -> None:
        self._require_reason(reason)
        meeting = self.repository.get(meeting_id)
        assert isinstance(meeting, Meeting)
        meeting.correct_type(meeting_type, reason)
        modified = self._reconcile_meeting_absences(meeting)
        self.save(meeting, *modified)

    def register_attendance(
        self,
        meeting_id: UUID,
        present: list[Senator | Alternate],
        reason: str = "Attendance recorded",
    ) -> None:
        self._require_reason(reason)
        meeting = self.repository.get(meeting_id)
        assert isinstance(meeting, Meeting)
        meeting.replace_attendance([member.id for member in present], reason)
        modified = self._reconcile_meeting_absences(meeting)
        self.save(meeting, *modified)

    def excuse_absence(
        self, senator_id: UUID, meeting_id: UUID, reason: str
    ) -> None:
        self._require_reason(reason)
        senator = self.repository.get(senator_id)
        meeting = self.repository.get(meeting_id)
        assert isinstance(senator, Senator)
        assert isinstance(meeting, Meeting)
        if meeting.type != "regular":
            raise ValueError("Only absences from regular meetings can be excused")
        if not senator.term_start <= meeting.date <= senator.term_end:
            raise ValueError("The senator was not in term on the meeting date")
        if self._senator_is_represented(meeting, senator.id):
            raise ValueError("The senator was represented at this meeting")
        senator.excuse_absence(meeting.id, reason)
        self.save(senator)

    def revoke_excused_absence(
        self, senator_id: UUID, meeting_id: UUID, reason: str
    ) -> None:
        self._require_reason(reason)
        senator = self.repository.get(senator_id)
        meeting = self.repository.get(meeting_id)
        assert isinstance(senator, Senator)
        assert isinstance(meeting, Meeting)
        if meeting.id not in senator.excused_absences:
            raise ValueError("This absence is not excused")
        senator.revoke_excused_absence(meeting.id, reason)
        self._reconcile_senator_absence(meeting, senator)
        self.save(senator)

    def _reconcile_meeting_absences(self, meeting: Meeting) -> list[Senator]:
        modified = []
        for senator in self.senators():
            starting_version = senator.version
            self._reconcile_senator_absence(meeting, senator)
            if senator.version != starting_version:
                modified.append(senator)
        return modified

    def _reconcile_senator_absence(
        self, meeting: Meeting, senator: Senator
    ) -> None:
        should_record_absence = (
            meeting.type == "regular"
            and senator.term_start <= meeting.date <= senator.term_end
            and not self._senator_is_represented(meeting, senator.id)
            and meeting.id not in senator.excused_absences
        )
        if should_record_absence and meeting.id not in senator.meeting_absences:
            senator.record_absence(meeting.id)
        elif not should_record_absence and meeting.id in senator.meeting_absences:
            senator.clear_absence(meeting.id)

    @staticmethod
    def _senator_is_represented(meeting: Meeting, senator_id: UUID) -> bool:
        present = set(meeting.present)
        alternate_id = meeting.alternates.get(senator_id)
        return senator_id in present or (
            alternate_id is not None and alternate_id in present
        )

    @staticmethod
    def _require_reason(reason: str) -> None:
        if not reason.strip():
            raise ValueError("A reason is required")

    def _require_position_available(
        self,
        position: Position,
        term_start: datetime,
        term_end: datetime,
        exclude_id: Optional[UUID] = None,
    ) -> None:
        if position == Position.NONE:
            return
        for senator in self.senators():
            if senator.id == exclude_id or senator.position != position:
                continue
            terms_overlap = (
                term_start <= senator.term_end and senator.term_start <= term_end
            )
            if terms_overlap:
                raise ValueError(
                    f"The {position.value} position is already held during this term"
                )

    def determine_quorum(self, date: Optional[datetime] = None) -> int:
        """Returns 50% of non-ex-officio senators in good standing, rounded down."""
        eligible = [
            senator
            for senator in self.senators_in_good_standing(date)
            if senator.member_type != "ex_officio"
        ]
        return floor(len(eligible) / 2)

    def senators_in_good_standing(
        self, date: Optional[datetime] = None
    ) -> list[Senator]:
        """A senator in good standing is within their term.
        A senator in good standing is either "ex_officio or does not have 3 absences at regular meetings."""
        effective_date = date or datetime.now()
        return [
            senator
            for senator in self.senators()
            if senator.term_start <= effective_date <= senator.term_end
            and (
                senator.member_type == "ex_officio" or len(senator.meeting_absences) < 3
            )
        ]

    def senators_fallen_out_of_good_standing(
        self, date: Optional[datetime] = None
    ) -> list[Senator]:
        """Returns senators whose absences require their active term to be ended."""
        effective_date = date or datetime.now()
        return [
            senator
            for senator in self.senators()
            if senator.member_type != "ex_officio"
            and senator.end_reason is None
            and senator.term_start <= effective_date <= senator.term_end
            and len(senator.meeting_absences) >= 3
        ]
