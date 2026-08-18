from pathlib import Path

from openpyxl import load_workbook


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
