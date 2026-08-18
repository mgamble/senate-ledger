# Senate Ledger

An event-sourced ledger for the Einstein Senate.

## CLI

Run the CLI through `uv`:

```console
uv run senate-ledger --help
```

Commands use `senate-ledger.sqlite` in the current directory by default. Choose a
different database with `--database PATH` on any command, or set the
`SENATE_LEDGER_DB` environment variable.

Add and list senators:

```console
uv run senate-ledger senator add "Ada Lovelace" \
  --email ada@example.org \
  --voting-unit faculty \
  --member-type regular \
  --position senator \
  --term-start 2026-01-01 \
  --term-end 2026-12-31

uv run senate-ledger senator list
```

Schedule a meeting and record attendance using an Excel response file containing
an `Email` column:

```console
uv run senate-ledger meeting schedule 2026-09-01
uv run senate-ledger meeting attendance MEETING_ID ATTENDANCE_FILE.xlsx
```

Individual addresses can be supplied instead of, or in addition to, a workbook:

```console
uv run senate-ledger meeting attendance MEETING_ID \
  --email senator@example.org \
  --email alternate@example.org
```

Email matching ignores capitalization and surrounding whitespace. Unmatched
addresses are reported after the import. A present seated alternate prevents the
represented senator from being charged an absence.

Re-running the attendance command replaces the meeting's complete attendance
record. Use `--reason` to describe a correction:

```console
uv run senate-ledger meeting attendance MEETING_ID corrected-attendance.xlsx \
  --reason "Removed an attendee entered in error"
```

## Corrections and excused absences

Corrections create new events rather than rewriting the ledger's history. A
reason is required for each correction:

```console
uv run senate-ledger senator update SENATOR_ID \
  --email corrected@example.org \
  --reason "Corrected directory information"

uv run senate-ledger alternate update ALTERNATE_ID \
  --voting-unit faculty \
  --reason "Corrected voting unit"

uv run senate-ledger meeting reschedule MEETING_ID 2026-09-02 \
  --reason "Original date was incorrect"

uv run senate-ledger meeting set-type MEETING_ID special \
  --reason "This was a special meeting"

uv run senate-ledger meeting unseat-alternate MEETING_ID SENATOR_ID \
  --reason "Alternate assignment was entered in error"
```

An erroneous term ending can be reversed with `senator reinstate`. Excused
absences do not count against good standing and remain excused if attendance is
re-imported:

```console
uv run senate-ledger senator excuse-absence SENATOR_ID MEETING_ID \
  --reason "Approved medical leave"

uv run senate-ledger senator revoke-excuse SENATOR_ID MEETING_ID \
  --reason "Excuse was granted in error"
```

Other useful commands include:

```console
uv run senate-ledger senator standing --date 2026-09-01
uv run senate-ledger senator fallen --date 2026-09-01
uv run senate-ledger quorum --date 2026-09-01
uv run senate-ledger alternate --help
uv run senate-ledger meeting --help
```

## Terminal interface

Launch the interactive Textual interface with the same SQLite database used by
the CLI:

```console
uv run senate-ledger tui
uv run senate-ledger tui --database /path/to/ledger.sqlite
```

The interface provides Dashboard, Senators, Alternates, and Meetings tabs. It
supports roster and meeting corrections, term ending and reinstatement,
alternate assignments, excused absences, and attendance replacement with a
preview of added or removed attendees and changed absences.

Common keys are `1`–`4` to switch tabs, `/` to search, `n` to create, `e` to
correct, `a` for attendance, `r` to refresh, and `q` to quit. Press `Enter` on a
table row to view its details and UUID.
