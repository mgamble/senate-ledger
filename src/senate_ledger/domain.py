from datetime import datetime
from math import floor
from typing import Optional
from uuid import UUID, uuid5, NAMESPACE_URL

from eventsourcing.domain import Aggregate, event, DomainEvent
from eventsourcing.application import Application, EventSourcedLog


class Senator(Aggregate):
    @event("SenatorAdded")
    def __init__(
        self,
        name: str,
        email: str,
        voting_unit: str,
        member_type: str,
        position: str,
        term_start: datetime,
        term_end: datetime,
    ) -> None:

        self.name = name
        self.email = email
        self.voting_unit = voting_unit
        self.member_type = (
            member_type  # regular, ex_officio, alumni, house_staff, alternate
        )
        self.position = position
        self.term_start = term_start
        self.term_end = term_end
        self.meeting_absences: list[UUID] = []
        self.end_reason: Optional[str] = None

    @event("TermEnded")
    def end_service(self, reason: str, date: datetime) -> None:
        self.term_end = date
        self.end_reason = reason

    @event("AbsenceRecorded")
    def record_absence(self, meeting_id: UUID) -> None:
        if meeting_id not in self.meeting_absences:
            self.meeting_absences.append(meeting_id)

    @event("AbsenceCleared")
    def clear_absence(self, meeting_id: UUID) -> None:
        if meeting_id in self.meeting_absences:
            self.meeting_absences.remove(meeting_id)


class Alternate(Aggregate):
    @event("AlternateAdded")
    def __init__(
        self,
        name: str,
        email: str,
        voting_unit: str,
        term_start: datetime,
        term_end: datetime,
    ) -> None:
        self.name = name
        self.email = email
        self.voting_unit = voting_unit
        self.term_start = term_start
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

    @event("AttendanceRecorded")
    def record_attendance(
        self,
        senators: list[UUID],
    ) -> None:
        for senator_id in senators:
            if senator_id not in self.present:
                self.present.append(senator_id)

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
        voting_unit: str,
        member_type: str,
        position: str,
        term_start: datetime,
        term_end: datetime,
    ) -> UUID:
        senator = Senator(
            name, email, voting_unit, member_type, position, term_start, term_end
        )
        log_entry = self.senator_log.trigger_event(
            senator_id=senator.id,
        )
        self.save(senator, log_entry)
        return senator.id

    def end_senator(
        self, id: UUID, reason: str, date: Optional[datetime] = None
    ) -> None:
        senator = self.repository.get(id)
        assert isinstance(senator, Senator)
        senator.end_service(reason, date or datetime.now())
        self.save(senator)

    def add_alternate(
        self,
        name: str,
        email: str,
        voting_unit: str,
        term_start: datetime,
        term_end: datetime,
    ) -> UUID:
        alternate = Alternate(name, email, voting_unit, term_start, term_end)
        log_entry = self.alternate_log.trigger_event(alternate_id=alternate.id)
        self.save(alternate, log_entry)
        return alternate.id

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
        self.save(meeting)

    def register_attendance(
        self, meeting_id: UUID, present: list[Senator | Alternate]
    ) -> None:
        meeting = self.repository.get(meeting_id)
        assert isinstance(meeting, Meeting)
        meeting.record_attendance([member.id for member in present])

        if meeting.type != "regular":
            self.save(meeting)
            return

        all_present = set(meeting.present)
        all_present.update(
            senator_id
            for senator_id, alternate_id in meeting.alternates.items()
            if alternate_id in all_present
        )
        modified = []
        for senator in self.senators():
            if senator.id in all_present:
                if meeting.id in senator.meeting_absences:
                    senator.clear_absence(meeting.id)
                    modified.append(senator)
                continue
            if senator.term_start > meeting.date or senator.term_end < meeting.date:
                continue
            if meeting.id not in senator.meeting_absences:
                senator.record_absence(meeting.id)
                modified.append(senator)
        self.save(meeting, *modified)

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
