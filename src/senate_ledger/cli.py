import os
from datetime import datetime
from pathlib import Path
from typing import Iterable
from uuid import UUID

from cyclopts import App

from senate_ledger.attendance import normalize_email, read_attendance_emails
from senate_ledger.domain import Alternate, SenateLedger, Senator


DEFAULT_DATABASE = Path(os.environ.get("SENATE_LEDGER_DB", "senate-ledger.sqlite"))

app = App(
    name="senate-ledger",
    help="Manage the Einstein Senate's event-sourced ledger.",
    version="0.1.0",
)
senator_app = app.command(App(name="senator", help="Manage senators."))
alternate_app = app.command(App(name="alternate", help="Manage alternates."))
meeting_app = app.command(App(name="meeting", help="Manage meetings."))


def _ledger(database: Path) -> SenateLedger:
    return SenateLedger(
        env={
            "PERSISTENCE_MODULE": "eventsourcing.sqlite",
            "SQLITE_DBNAME": str(database),
        }
    )


def _format_datetime(value: datetime) -> str:
    return value.isoformat(sep=" ", timespec="minutes")


def _print_table(headers: tuple[str, ...], rows: Iterable[tuple[object, ...]]) -> None:
    values = [[str(value) for value in row] for row in rows]
    if not values:
        print("No records found.")
        return

    widths = [
        max(len(header), *(len(row[index]) for row in values))
        for index, header in enumerate(headers)
    ]
    print(
        "  ".join(header.ljust(widths[index]) for index, header in enumerate(headers))
    )
    print("  ".join("-" * width for width in widths))
    for row in values:
        print(
            "  ".join(value.ljust(widths[index]) for index, value in enumerate(row))
        )


@senator_app.command
def add(
    name: str,
    *,
    email: str,
    voting_unit: str,
    member_type: str,
    position: str,
    term_start: datetime,
    term_end: datetime,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Add a senator and print the new senator ID."""
    with _ledger(database) as ledger:
        senator_id = ledger.add_senator(
            name,
            email,
            voting_unit,
            member_type,
            position,
            term_start,
            term_end,
        )
    print(senator_id)


@senator_app.command(name="list")
def list_senators(*, database: Path = DEFAULT_DATABASE) -> None:
    """List all senators."""
    with _ledger(database) as ledger:
        senators = ledger.senators()
    _print_senators(senators)


@senator_app.command
def end(
    senator_id: UUID,
    *,
    reason: str,
    date: datetime | None = None,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """End a senator's service."""
    with _ledger(database) as ledger:
        ledger.end_senator(senator_id, reason, date)
    print(f"Ended service for {senator_id}.")


@senator_app.command
def update(
    senator_id: UUID,
    *,
    reason: str,
    name: str | None = None,
    email: str | None = None,
    voting_unit: str | None = None,
    member_type: str | None = None,
    position: str | None = None,
    term_start: datetime | None = None,
    term_end: datetime | None = None,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Correct senator details while preserving the event history."""
    with _ledger(database) as ledger:
        ledger.correct_senator(
            senator_id,
            reason,
            name,
            email,
            voting_unit,
            member_type,
            position,
            term_start,
            term_end,
        )
    print(f"Corrected senator {senator_id}.")


@senator_app.command
def reinstate(
    senator_id: UUID,
    *,
    term_end: datetime,
    reason: str,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Reverse an erroneous term ending."""
    with _ledger(database) as ledger:
        ledger.reinstate_senator(senator_id, term_end, reason)
    print(f"Reinstated senator {senator_id}.")


@senator_app.command(name="excuse-absence")
def excuse_absence(
    senator_id: UUID,
    meeting_id: UUID,
    *,
    reason: str,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Grant an excused absence for a regular meeting."""
    with _ledger(database) as ledger:
        ledger.excuse_absence(senator_id, meeting_id, reason)
    print(f"Excused senator {senator_id} from meeting {meeting_id}.")


@senator_app.command(name="revoke-excuse")
def revoke_excuse(
    senator_id: UUID,
    meeting_id: UUID,
    *,
    reason: str,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Revoke an excused absence granted in error."""
    with _ledger(database) as ledger:
        ledger.revoke_excused_absence(senator_id, meeting_id, reason)
    print(f"Revoked the excuse for senator {senator_id} at meeting {meeting_id}.")


@senator_app.command
def standing(
    *,
    date: datetime | None = None,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """List senators in good standing on a date."""
    with _ledger(database) as ledger:
        senators = ledger.senators_in_good_standing(date)
    _print_senators(senators)


@senator_app.command
def fallen(
    *,
    date: datetime | None = None,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """List senators whose terms should be ended because of absences."""
    with _ledger(database) as ledger:
        senators = ledger.senators_fallen_out_of_good_standing(date)
    _print_senators(senators)


def _print_senators(senators: Iterable[Senator]) -> None:
    _print_table(
        ("ID", "NAME", "UNIT", "TYPE", "TERM END", "ABSENCES", "EXCUSED"),
        (
            (
                senator.id,
                senator.name,
                senator.voting_unit,
                senator.member_type,
                senator.term_end.date(),
                len(senator.meeting_absences),
                len(senator.excused_absences),
            )
            for senator in senators
        ),
    )


@alternate_app.command(name="add")
def add_alternate(
    name: str,
    *,
    email: str,
    voting_unit: str,
    term_start: datetime,
    term_end: datetime,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Add an alternate and print the new alternate ID."""
    with _ledger(database) as ledger:
        alternate_id = ledger.add_alternate(
            name, email, voting_unit, term_start, term_end
        )
    print(alternate_id)


@alternate_app.command(name="list")
def list_alternates(*, database: Path = DEFAULT_DATABASE) -> None:
    """List all alternates."""
    with _ledger(database) as ledger:
        alternates = ledger.alternates()
    _print_table(
        ("ID", "NAME", "UNIT", "TERM START", "TERM END"),
        (
            (
                alternate.id,
                alternate.name,
                alternate.voting_unit,
                alternate.term_start.date(),
                alternate.term_end.date(),
            )
            for alternate in alternates
        ),
    )


@alternate_app.command(name="update")
def update_alternate(
    alternate_id: UUID,
    *,
    reason: str,
    name: str | None = None,
    email: str | None = None,
    voting_unit: str | None = None,
    term_start: datetime | None = None,
    term_end: datetime | None = None,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Correct alternate details while preserving the event history."""
    with _ledger(database) as ledger:
        ledger.correct_alternate(
            alternate_id,
            reason,
            name,
            email,
            voting_unit,
            term_start,
            term_end,
        )
    print(f"Corrected alternate {alternate_id}.")


@meeting_app.command
def schedule(
    date: datetime,
    *,
    meeting_type: str = "regular",
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Schedule a meeting and print the new meeting ID."""
    with _ledger(database) as ledger:
        meeting_id = ledger.schedule_meeting(date, meeting_type)
    print(meeting_id)


@meeting_app.command(name="list")
def list_meetings(*, database: Path = DEFAULT_DATABASE) -> None:
    """List all meetings."""
    with _ledger(database) as ledger:
        meetings = ledger.meetings()
    _print_table(
        ("ID", "DATE", "TYPE", "PRESENT", "ALTERNATES", "ADJOURNED"),
        (
            (
                meeting.id,
                _format_datetime(meeting.date),
                meeting.type,
                len(meeting.present),
                len(meeting.alternates),
                "yes" if meeting.adjourned else "no",
            )
            for meeting in meetings
        ),
    )


@meeting_app.command
def attendance(
    meeting_id: UUID,
    attendance_file: Path | None = None,
    *,
    email: list[str] | None = None,
    reason: str | None = None,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Record attendance from an XLSX file, individual emails, or both."""
    if attendance_file is None and not email:
        raise ValueError("Provide an attendance file or at least one --email")

    attendance_emails = (
        read_attendance_emails(attendance_file)
        if attendance_file is not None
        else set()
    )
    attendance_emails.update(
        normalized
        for value in email or []
        if (normalized := normalize_email(value))
    )
    with _ledger(database) as ledger:
        roster_by_email: dict[str, list[Senator | Alternate]] = {}
        for member in [*ledger.senators(), *ledger.alternates()]:
            email = normalize_email(member.email)
            if email:
                roster_by_email.setdefault(email, []).append(member)

        ambiguous = sorted(
            email
            for email in attendance_emails
            if len(roster_by_email.get(email, [])) > 1
        )
        if ambiguous:
            raise ValueError(
                "Attendance emails match multiple roster members: "
                + ", ".join(ambiguous)
            )

        members = [
            roster_by_email[email][0]
            for email in sorted(attendance_emails)
            if email in roster_by_email
        ]
        unmatched = sorted(attendance_emails - roster_by_email.keys())
        correction_reason = reason or (
            f"Imported attendance from {attendance_file.name}"
            if attendance_file is not None
            else "Recorded attendance from individual emails"
        )
        ledger.register_attendance(meeting_id, members, correction_reason)
    print(f"Recorded {len(members)} present member(s) for {meeting_id}.")
    if unmatched:
        print(f"Unmatched email(s) ({len(unmatched)}):")
        for email in unmatched:
            print(f"  {email}")


@meeting_app.command
def seat_alternate(
    meeting_id: UUID,
    senator_id: UUID,
    alternate_id: UUID,
    *,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Seat an alternate for a senator at a meeting."""
    with _ledger(database) as ledger:
        ledger.seat_alternate(meeting_id, senator_id, alternate_id)
    print(f"Seated alternate {alternate_id} for senator {senator_id}.")


@meeting_app.command
def unseat_alternate(
    meeting_id: UUID,
    senator_id: UUID,
    *,
    reason: str,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Remove an alternate assignment entered in error."""
    with _ledger(database) as ledger:
        ledger.unseat_alternate(meeting_id, senator_id, reason)
    print(f"Removed the alternate assignment for senator {senator_id}.")


@meeting_app.command
def reschedule(
    meeting_id: UUID,
    date: datetime,
    *,
    reason: str,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Correct a meeting's scheduled date."""
    with _ledger(database) as ledger:
        ledger.reschedule_meeting(meeting_id, date, reason)
    print(f"Rescheduled meeting {meeting_id} to {_format_datetime(date)}.")


@meeting_app.command(name="set-type")
def set_meeting_type(
    meeting_id: UUID,
    meeting_type: str,
    *,
    reason: str,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Correct a meeting's type."""
    with _ledger(database) as ledger:
        ledger.correct_meeting_type(meeting_id, meeting_type, reason)
    print(f"Changed meeting {meeting_id} to type {meeting_type}.")


@app.command
def quorum(
    *,
    date: datetime | None = None,
    database: Path = DEFAULT_DATABASE,
) -> None:
    """Print the quorum requirement on a date."""
    with _ledger(database) as ledger:
        required = ledger.determine_quorum(date)
    print(required)


def main() -> None:
    app()
