from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from openpyxl import load_workbook

from senate_ledger.domain import Alternate, SenateLedger, Senator


@dataclass(frozen=True)
class AttendanceMatch:
    members: tuple[Senator | Alternate, ...]
    unmatched: tuple[str, ...]
    ambiguous: tuple[str, ...]


def normalize_email(value: object) -> str:
    """Normalizes an email value for roster matching."""
    return str(value).strip().casefold() if value is not None else ""


def read_attendance_emails(path: Path) -> set[str]:
    """Reads unique, normalized addresses from an XLSX Email column."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        worksheet = workbook.active
        worksheet.reset_dimensions()
        rows = worksheet.iter_rows(values_only=True)
        try:
            headers = next(rows)
        except StopIteration as error:
            raise ValueError(f"Attendance workbook is empty: {path}") from error

        email_column = next(
            (
                index
                for index, header in enumerate(headers)
                if normalize_email(header) == "email"
            ),
            None,
        )
        if email_column is None:
            raise ValueError(f"Attendance workbook has no Email column: {path}")

        return {
            email
            for row in rows
            if email_column < len(row)
            and (email := normalize_email(row[email_column]))
        }
    finally:
        workbook.close()


def match_attendance_emails(
    ledger: SenateLedger, emails: Iterable[str]
) -> AttendanceMatch:
    """Matches normalized attendance emails to the senate roster."""
    attendance_emails = {
        normalized for email in emails if (normalized := normalize_email(email))
    }
    roster_by_email: dict[str, list[Senator | Alternate]] = {}
    for member in [*ledger.senators(), *ledger.alternates()]:
        email = normalize_email(member.email)
        if email:
            roster_by_email.setdefault(email, []).append(member)

    ambiguous = tuple(
        sorted(
            email
            for email in attendance_emails
            if len(roster_by_email.get(email, [])) > 1
        )
    )
    members = tuple(
        roster_by_email[email][0]
        for email in sorted(attendance_emails)
        if len(roster_by_email.get(email, [])) == 1
    )
    unmatched = tuple(sorted(attendance_emails - roster_by_email.keys()))
    return AttendanceMatch(members, unmatched, ambiguous)
