import re
from datetime import datetime
from pathlib import Path
from typing import Callable
from uuid import UUID

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.coordinate import Coordinate
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Static
from textual.widgets import TabbedContent, TabPane

from senate_ledger.attendance import match_attendance_emails, read_attendance_emails
from senate_ledger.domain import Alternate, Meeting, Senator
from senate_ledger.member_details import MEMBER_TYPE_CHOICES, POSITION_CHOICES
from senate_ledger.storage import DEFAULT_DATABASE, open_ledger
from senate_ledger.voting_units import VOTING_UNIT_CHOICES
from senate_ledger.tui.dialogs import (
    AttendanceDialog,
    ConfirmDialog,
    DetailDialog,
    FieldSpec,
    FormDialog,
)


FormResult = dict[str, str] | None


class SenateLedgerTUI(App[None]):
    CSS_PATH = "senate.tcss"
    TITLE = "Einstein Senate Ledger"
    BINDINGS = [
        ("q", "quit", "Quit"),
        ("r", "refresh", "Refresh"),
        ("n", "new", "New"),
        ("e", "edit", "Edit"),
        ("a", "attendance", "Attendance"),
        ("slash", "search", "Search"),
        ("1", "show_tab('dashboard')", "Dashboard"),
        ("2", "show_tab('senators')", "Senators"),
        ("3", "show_tab('alternates')", "Alternates"),
        ("4", "show_tab('meetings')", "Meetings"),
        ("question_mark", "help", "Help"),
    ]

    def __init__(self, database: Path = DEFAULT_DATABASE) -> None:
        super().__init__()
        self.database = database
        self._pending_attendance: tuple[UUID, tuple[UUID, ...], str] | None = None
        self._last_voting_unit: str | None = None
        self._last_term_start: str | None = None
        self._last_term_end: str | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with TabbedContent(initial="dashboard", id="main-tabs"):
            with TabPane("Dashboard", id="dashboard"):
                with Vertical(id="dashboard-grid"):
                    with Horizontal(id="dashboard-metrics"):
                        with Vertical(classes="metric-card"):
                            yield Label("Senators in term", classes="metric-label")
                            yield Static("0", id="metric-active", classes="metric")
                        with Vertical(classes="metric-card"):
                            yield Label("In good standing", classes="metric-label")
                            yield Static("0", id="metric-standing", classes="metric")
                        with Vertical(classes="metric-card"):
                            yield Label("Quorum required", classes="metric-label")
                            yield Static("0", id="metric-quorum", classes="metric")
                        with Vertical(classes="metric-card warning"):
                            yield Label("Need term review", classes="metric-label")
                            yield Static("0", id="metric-fallen", classes="metric")
                    yield Static("No meetings scheduled", id="meeting-summary")
            with TabPane("Senators", id="senators"):
                yield Input(placeholder="Search name, email, or unit", id="search-senators")
                with Horizontal(classes="action-bar"):
                    yield Button("Add", id="senator-add", variant="primary")
                    yield Button("Correct", id="senator-edit")
                    yield Button("End", id="senator-end")
                    yield Button("Reinstate", id="senator-reinstate")
                    yield Button("Excuse", id="senator-excuse")
                    yield Button("Revoke excuse", id="senator-revoke")
                yield DataTable(id="senators-table", cursor_type="row", zebra_stripes=True)
            with TabPane("Alternates", id="alternates"):
                yield Input(placeholder="Search name, email, or unit", id="search-alternates")
                with Horizontal(classes="action-bar"):
                    yield Button("Add", id="alternate-add", variant="primary")
                    yield Button("Correct", id="alternate-edit")
                yield DataTable(id="alternates-table", cursor_type="row", zebra_stripes=True)
            with TabPane("Meetings", id="meetings"):
                with Horizontal(classes="action-bar"):
                    yield Button("Schedule", id="meeting-add", variant="primary")
                    yield Button("Reschedule", id="meeting-reschedule")
                    yield Button("Set type", id="meeting-type")
                    yield Button("Attendance", id="meeting-attendance")
                    yield Button("Seat alternate", id="meeting-seat")
                    yield Button("Unseat", id="meeting-unseat")
                yield DataTable(id="meetings-table", cursor_type="row", zebra_stripes=True)
        yield Footer()

    def on_mount(self) -> None:
        self.sub_title = str(self.database)
        self.query_one("#senators-table", DataTable).add_columns(
            "Name", "Email", "Unit", "Type", "Term end", "Abs", "Exc"
        )
        self.query_one("#alternates-table", DataTable).add_columns(
            "Name", "Email", "Unit", "Term end"
        )
        self.query_one("#meetings-table", DataTable).add_columns(
            "Date", "Type", "Present", "Alternates", "Status"
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        try:
            with open_ledger(self.database) as ledger:
                senators = ledger.senators()
                alternates = ledger.alternates()
                meetings = ledger.meetings()
                now = datetime.now()
                active = [
                    senator
                    for senator in senators
                    if senator.term_start <= now <= senator.term_end
                ]
                standing = ledger.senators_in_good_standing(now)
                fallen = ledger.senators_fallen_out_of_good_standing(now)
                quorum = ledger.determine_quorum(now)
        except Exception as error:
            self.notify(str(error), title="Unable to load ledger", severity="error")
            return

        self.query_one("#metric-active", Static).update(str(len(active)))
        self.query_one("#metric-standing", Static).update(str(len(standing)))
        self.query_one("#metric-quorum", Static).update(str(quorum))
        self.query_one("#metric-fallen", Static).update(str(len(fallen)))
        self.query_one("#meeting-summary", Static).update(
            self._meeting_summary(meetings, now)
        )
        self._populate_senators(senators)
        self._populate_alternates(alternates)
        self._populate_meetings(meetings)

    @staticmethod
    def _meeting_summary(meetings: list[Meeting], now: datetime) -> str:
        upcoming = sorted(
            (meeting for meeting in meetings if meeting.date >= now),
            key=lambda meeting: meeting.date,
        )
        previous = sorted(
            (meeting for meeting in meetings if meeting.date < now),
            key=lambda meeting: meeting.date,
            reverse=True,
        )
        lines = []
        if upcoming:
            lines.append(f"Next meeting: {upcoming[0].date:%Y-%m-%d %H:%M}")
        if previous:
            lines.append(f"Last meeting: {previous[0].date:%Y-%m-%d %H:%M}")
        return "\n".join(lines) if lines else "No meetings scheduled"

    def _populate_senators(self, senators: list[Senator]) -> None:
        search = self.query_one("#search-senators", Input).value.strip().casefold()
        table = self.query_one("#senators-table", DataTable)
        table.clear()
        for senator in sorted(senators, key=lambda item: item.name.casefold()):
            haystack = f"{senator.name} {senator.email} {senator.voting_unit}".casefold()
            if search and search not in haystack:
                continue
            table.add_row(
                senator.name,
                senator.email,
                senator.voting_unit,
                senator.member_type,
                str(senator.term_end.date()),
                str(len(senator.meeting_absences)),
                str(len(senator.excused_absences)),
                key=str(senator.id),
            )

    def _populate_alternates(self, alternates: list[Alternate]) -> None:
        search = self.query_one("#search-alternates", Input).value.strip().casefold()
        table = self.query_one("#alternates-table", DataTable)
        table.clear()
        for alternate in sorted(alternates, key=lambda item: item.name.casefold()):
            haystack = f"{alternate.name} {alternate.email} {alternate.voting_unit}".casefold()
            if search and search not in haystack:
                continue
            table.add_row(
                alternate.name,
                alternate.email,
                alternate.voting_unit,
                str(alternate.term_end.date()),
                key=str(alternate.id),
            )

    def _populate_meetings(self, meetings: list[Meeting]) -> None:
        table = self.query_one("#meetings-table", DataTable)
        table.clear()
        for meeting in sorted(meetings, key=lambda item: item.date, reverse=True):
            table.add_row(
                f"{meeting.date:%Y-%m-%d %H:%M}",
                meeting.type,
                str(len(meeting.present)),
                str(len(meeting.alternates)),
                "Adjourned" if meeting.adjourned else "Open",
                key=str(meeting.id),
            )

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id not in {"search-senators", "search-alternates"}:
            return
        with open_ledger(self.database) as ledger:
            if event.input.id == "search-senators":
                self._populate_senators(ledger.senators())
            else:
                self._populate_alternates(ledger.alternates())

    def on_button_pressed(self, event: Button.Pressed) -> None:
        actions: dict[str, Callable[[], None]] = {
            "senator-add": self.action_add_senator,
            "senator-edit": self.action_edit_senator,
            "senator-end": self.action_end_senator,
            "senator-reinstate": self.action_reinstate_senator,
            "senator-excuse": self.action_excuse_absence,
            "senator-revoke": self.action_revoke_excuse,
            "alternate-add": self.action_add_alternate,
            "alternate-edit": self.action_edit_alternate,
            "meeting-add": self.action_schedule_meeting,
            "meeting-reschedule": self.action_reschedule_meeting,
            "meeting-type": self.action_set_meeting_type,
            "meeting-attendance": self.action_attendance,
            "meeting-seat": self.action_seat_alternate,
            "meeting-unseat": self.action_unseat_alternate,
        }
        action = actions.get(event.button.id or "")
        if action:
            action()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        record_id = UUID(str(event.row_key.value))
        with open_ledger(self.database) as ledger:
            record = ledger.repository.get(record_id)
        if isinstance(record, Senator):
            details = (
                f"ID: {record.id}\nEmail: {record.email}\nVoting unit: {record.voting_unit}\n"
                f"Member type: {record.member_type}\nPosition: {record.position}\n"
                f"Term: {record.term_start:%Y-%m-%d} through {record.term_end:%Y-%m-%d}\n"
                f"Absences: {len(record.meeting_absences)}\n"
                f"Excused absences: {len(record.excused_absences)}"
            )
            title = record.name
        elif isinstance(record, Alternate):
            details = (
                f"ID: {record.id}\nEmail: {record.email}\nVoting unit: {record.voting_unit}\n"
                f"Term: {record.term_start:%Y-%m-%d} through {record.term_end:%Y-%m-%d}"
            )
            title = record.name
        else:
            details = (
                f"ID: {record.id}\nDate: {record.date:%Y-%m-%d %H:%M}\nType: {record.type}\n"
                f"Present: {len(record.present)}\nAlternates: {len(record.alternates)}\n"
                f"Adjourned: {'yes' if record.adjourned else 'no'}"
            )
            title = "Meeting details"
        self.push_screen(DetailDialog(title, details))

    def _selected_id(self, table_id: str) -> UUID | None:
        table = self.query_one(f"#{table_id}", DataTable)
        if table.row_count == 0:
            self.notify("Select a record first.", severity="warning")
            return None
        cell_key = table.coordinate_to_cell_key(Coordinate(table.cursor_row, 0))
        return UUID(str(cell_key.row_key.value))

    def _show_form(
        self,
        title: str,
        fields: tuple[FieldSpec, ...],
        callback: Callable[[FormResult], None],
    ) -> None:
        self.push_screen(FormDialog(title, fields), callback)

    def _voting_unit_default(self, fallback: str = "") -> str:
        return self._last_voting_unit or fallback

    def _remember_voting_unit(self, data: dict[str, str]) -> None:
        self._last_voting_unit = data["voting_unit"]

    def _remember_term_dates(self, data: dict[str, str]) -> None:
        self._last_term_start = data["term_start"]
        self._last_term_end = data["term_end"]

    @staticmethod
    def _parse_datetime(value: str) -> datetime:
        return datetime.fromisoformat(value)

    def _apply(self, operation: Callable[[], None], success: str) -> None:
        try:
            operation()
        except Exception as error:
            self.notify(str(error), title="Operation failed", severity="error")
            return
        self.notify(success, severity="information")
        self.refresh_data()

    def action_refresh(self) -> None:
        self.refresh_data()
        self.notify("Ledger refreshed.")

    def action_show_tab(self, tab: str) -> None:
        self.query_one("#main-tabs", TabbedContent).active = tab

    def action_search(self) -> None:
        active = self.query_one("#main-tabs", TabbedContent).active
        if active in {"senators", "alternates"}:
            self.query_one(f"#search-{active}", Input).focus()

    def action_new(self) -> None:
        active = self.query_one("#main-tabs", TabbedContent).active
        if active == "senators":
            self.action_add_senator()
        elif active == "alternates":
            self.action_add_alternate()
        elif active == "meetings":
            self.action_schedule_meeting()

    def action_edit(self) -> None:
        active = self.query_one("#main-tabs", TabbedContent).active
        if active == "senators":
            self.action_edit_senator()
        elif active == "alternates":
            self.action_edit_alternate()
        elif active == "meetings":
            self.action_reschedule_meeting()

    def action_help(self) -> None:
        self.push_screen(
            DetailDialog(
                "Keyboard shortcuts",
                "1–4 switch tabs\n/ search\nn new\ne edit\na attendance\n"
                "r refresh\nEnter details\nq quit",
            )
        )

    def action_add_senator(self) -> None:
        self._show_form(
            "Add senator",
            (
                FieldSpec("name", "Name", required=True),
                FieldSpec("email", "Email", required=True),
                FieldSpec(
                    "voting_unit",
                    "Voting unit",
                    self._voting_unit_default(),
                    required=True,
                    choices=VOTING_UNIT_CHOICES,
                ),
                FieldSpec(
                    "member_type",
                    "Member type",
                    "regular",
                    required=True,
                    choices=MEMBER_TYPE_CHOICES,
                ),
                FieldSpec(
                    "position",
                    "Position",
                    "None",
                    required=True,
                    choices=POSITION_CHOICES,
                ),
                FieldSpec(
                    "term_start",
                    "Term start",
                    self._last_term_start or "",
                    placeholder="YYYY-MM-DD",
                    required=True,
                ),
                FieldSpec(
                    "term_end",
                    "Term end",
                    self._last_term_end or "",
                    placeholder="YYYY-MM-DD",
                    required=True,
                ),
            ),
            self._add_senator,
        )

    def _add_senator(self, data: FormResult) -> None:
        if not data:
            return
        self._remember_voting_unit(data)
        self._remember_term_dates(data)
        self._apply(
            lambda: self._add_senator_record(data),
            f"Added senator {data['name']}.",
        )

    def _add_senator_record(self, data: dict[str, str]) -> None:
        with open_ledger(self.database) as ledger:
            ledger.add_senator(
                data["name"],
                data["email"],
                data["voting_unit"],
                data["member_type"],
                data["position"],
                self._parse_datetime(data["term_start"]),
                self._parse_datetime(data["term_end"]),
            )

    def action_edit_senator(self) -> None:
        senator_id = self._selected_id("senators-table")
        if senator_id is None:
            return
        with open_ledger(self.database) as ledger:
            senator = ledger.repository.get(senator_id)
        assert isinstance(senator, Senator)
        self._show_form(
            "Correct senator",
            (
                FieldSpec("name", "Name", senator.name),
                FieldSpec("email", "Email", senator.email),
                FieldSpec(
                    "voting_unit",
                    "Voting unit",
                    self._voting_unit_default(senator.voting_unit),
                    choices=VOTING_UNIT_CHOICES,
                ),
                FieldSpec(
                    "member_type",
                    "Member type",
                    senator.member_type,
                    choices=MEMBER_TYPE_CHOICES,
                ),
                FieldSpec(
                    "position",
                    "Position",
                    senator.position,
                    choices=POSITION_CHOICES,
                ),
                FieldSpec("term_start", "Term start", str(senator.term_start.date())),
                FieldSpec("term_end", "Term end", str(senator.term_end.date())),
                FieldSpec("reason", "Correction reason", required=True),
            ),
            lambda data: self._edit_senator(senator_id, data),
        )

    def _edit_senator(self, senator_id: UUID, data: FormResult) -> None:
        if not data:
            return
        self._remember_voting_unit(data)
        self._apply(
            lambda: self._correct_senator_record(senator_id, data),
            "Senator corrected.",
        )

    def _correct_senator_record(self, senator_id: UUID, data: dict[str, str]) -> None:
        with open_ledger(self.database) as ledger:
            ledger.correct_senator(
                senator_id,
                data["reason"],
                data["name"],
                data["email"],
                data["voting_unit"],
                data["member_type"],
                data["position"],
                self._parse_datetime(data["term_start"]),
                self._parse_datetime(data["term_end"]),
            )

    def action_end_senator(self) -> None:
        senator_id = self._selected_id("senators-table")
        if senator_id is None:
            return
        self._show_form(
            "End senator service",
            (
                FieldSpec("date", "End date", str(datetime.now().date()), required=True),
                FieldSpec("reason", "Reason", required=True),
            ),
            lambda data: self._end_senator(senator_id, data),
        )

    def _end_senator(self, senator_id: UUID, data: FormResult) -> None:
        if not data:
            return
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.end_senator(
                    senator_id, data["reason"], self._parse_datetime(data["date"])
                )
            ),
            "Senator service ended.",
        )

    def action_reinstate_senator(self) -> None:
        senator_id = self._selected_id("senators-table")
        if senator_id is None:
            return
        self._show_form(
            "Reinstate senator",
            (
                FieldSpec("term_end", "Correct term end", required=True),
                FieldSpec("reason", "Reason", required=True),
            ),
            lambda data: self._reinstate_senator(senator_id, data),
        )

    def _reinstate_senator(self, senator_id: UUID, data: FormResult) -> None:
        if not data:
            return
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.reinstate_senator(
                    senator_id, self._parse_datetime(data["term_end"]), data["reason"]
                )
            ),
            "Senator reinstated.",
        )

    def action_excuse_absence(self) -> None:
        senator_id = self._selected_id("senators-table")
        if senator_id is None:
            return
        with open_ledger(self.database) as ledger:
            senator = ledger.repository.get(senator_id)
            meetings = [
                meeting
                for meeting in ledger.meetings()
                if meeting.type == "regular"
                and meeting.id not in senator.excused_absences
                and senator.term_start <= meeting.date <= senator.term_end
            ]
        choices = tuple(
            (f"{meeting.date:%Y-%m-%d} — {meeting.type}", str(meeting.id))
            for meeting in sorted(meetings, key=lambda item: item.date, reverse=True)
        )
        self._show_form(
            "Excuse absence",
            (
                FieldSpec("meeting_id", "Meeting", required=True, choices=choices),
                FieldSpec("reason", "Reason", required=True),
            ),
            lambda data: self._excuse_absence(senator_id, data),
        )

    def _excuse_absence(self, senator_id: UUID, data: FormResult) -> None:
        if not data:
            return
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.excuse_absence(
                    senator_id, UUID(data["meeting_id"]), data["reason"]
                )
            ),
            "Absence excused.",
        )

    def action_revoke_excuse(self) -> None:
        senator_id = self._selected_id("senators-table")
        if senator_id is None:
            return
        with open_ledger(self.database) as ledger:
            senator = ledger.repository.get(senator_id)
            meetings = {meeting.id: meeting for meeting in ledger.meetings()}
        choices = tuple(
            (
                f"{meetings[meeting_id].date:%Y-%m-%d} — {reason}",
                str(meeting_id),
            )
            for meeting_id, reason in senator.excused_absences.items()
            if meeting_id in meetings
        )
        self._show_form(
            "Revoke excused absence",
            (
                FieldSpec("meeting_id", "Meeting", required=True, choices=choices),
                FieldSpec("reason", "Revocation reason", required=True),
            ),
            lambda data: self._revoke_excuse(senator_id, data),
        )

    def _revoke_excuse(self, senator_id: UUID, data: FormResult) -> None:
        if not data:
            return
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.revoke_excused_absence(
                    senator_id, UUID(data["meeting_id"]), data["reason"]
                )
            ),
            "Excused absence revoked.",
        )

    def action_add_alternate(self) -> None:
        self._show_form(
            "Add alternate",
            (
                FieldSpec("name", "Name", required=True),
                FieldSpec("email", "Email", required=True),
                FieldSpec(
                    "voting_unit",
                    "Voting unit",
                    self._voting_unit_default(),
                    required=True,
                    choices=VOTING_UNIT_CHOICES,
                ),
                FieldSpec(
                    "term_start", "Term start", self._last_term_start or "", required=True
                ),
                FieldSpec(
                    "term_end", "Term end", self._last_term_end or "", required=True
                ),
            ),
            self._add_alternate,
        )

    def _add_alternate(self, data: FormResult) -> None:
        if not data:
            return
        self._remember_voting_unit(data)
        self._remember_term_dates(data)
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.add_alternate(
                    data["name"],
                    data["email"],
                    data["voting_unit"],
                    self._parse_datetime(data["term_start"]),
                    self._parse_datetime(data["term_end"]),
                )
            ),
            f"Added alternate {data['name']}.",
        )

    def action_edit_alternate(self) -> None:
        alternate_id = self._selected_id("alternates-table")
        if alternate_id is None:
            return
        with open_ledger(self.database) as ledger:
            alternate = ledger.repository.get(alternate_id)
        assert isinstance(alternate, Alternate)
        self._show_form(
            "Correct alternate",
            (
                FieldSpec("name", "Name", alternate.name),
                FieldSpec("email", "Email", alternate.email),
                FieldSpec(
                    "voting_unit",
                    "Voting unit",
                    self._voting_unit_default(alternate.voting_unit),
                    choices=VOTING_UNIT_CHOICES,
                ),
                FieldSpec("term_start", "Term start", str(alternate.term_start.date())),
                FieldSpec("term_end", "Term end", str(alternate.term_end.date())),
                FieldSpec("reason", "Correction reason", required=True),
            ),
            lambda data: self._edit_alternate(alternate_id, data),
        )

    def _edit_alternate(self, alternate_id: UUID, data: FormResult) -> None:
        if not data:
            return
        self._remember_voting_unit(data)
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.correct_alternate(
                    alternate_id,
                    data["reason"],
                    data["name"],
                    data["email"],
                    data["voting_unit"],
                    self._parse_datetime(data["term_start"]),
                    self._parse_datetime(data["term_end"]),
                )
            ),
            "Alternate corrected.",
        )

    def action_schedule_meeting(self) -> None:
        self._show_form(
            "Schedule meeting",
            (
                FieldSpec("date", "Date and time", placeholder="YYYY-MM-DD HH:MM", required=True),
                FieldSpec("meeting_type", "Meeting type", "regular", required=True),
            ),
            self._schedule_meeting,
        )

    def _schedule_meeting(self, data: FormResult) -> None:
        if not data:
            return
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.schedule_meeting(
                    self._parse_datetime(data["date"]), data["meeting_type"]
                )
            ),
            "Meeting scheduled.",
        )

    def action_reschedule_meeting(self) -> None:
        meeting_id = self._selected_id("meetings-table")
        if meeting_id is None:
            return
        with open_ledger(self.database) as ledger:
            meeting = ledger.repository.get(meeting_id)
        self._show_form(
            "Reschedule meeting",
            (
                FieldSpec("date", "Correct date and time", f"{meeting.date:%Y-%m-%d %H:%M}", required=True),
                FieldSpec("reason", "Correction reason", required=True),
            ),
            lambda data: self._reschedule_meeting(meeting_id, data),
        )

    def _reschedule_meeting(self, meeting_id: UUID, data: FormResult) -> None:
        if not data:
            return
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.reschedule_meeting(
                    meeting_id, self._parse_datetime(data["date"]), data["reason"]
                )
            ),
            "Meeting rescheduled.",
        )

    def action_set_meeting_type(self) -> None:
        meeting_id = self._selected_id("meetings-table")
        if meeting_id is None:
            return
        with open_ledger(self.database) as ledger:
            meeting = ledger.repository.get(meeting_id)
        self._show_form(
            "Correct meeting type",
            (
                FieldSpec("meeting_type", "Meeting type", meeting.type, required=True),
                FieldSpec("reason", "Correction reason", required=True),
            ),
            lambda data: self._set_meeting_type(meeting_id, data),
        )

    def _set_meeting_type(self, meeting_id: UUID, data: FormResult) -> None:
        if not data:
            return
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.correct_meeting_type(
                    meeting_id, data["meeting_type"], data["reason"]
                )
            ),
            "Meeting type corrected.",
        )

    def action_seat_alternate(self) -> None:
        meeting_id = self._selected_id("meetings-table")
        if meeting_id is None:
            return
        with open_ledger(self.database) as ledger:
            senators = ledger.senators()
            alternates = ledger.alternates()
        self._show_form(
            "Seat alternate",
            (
                FieldSpec(
                    "senator_id",
                    "Senator",
                    required=True,
                    choices=tuple((f"{s.name} — {s.voting_unit}", str(s.id)) for s in senators),
                ),
                FieldSpec(
                    "alternate_id",
                    "Alternate",
                    required=True,
                    choices=tuple((f"{a.name} — {a.voting_unit}", str(a.id)) for a in alternates),
                ),
            ),
            lambda data: self._seat_alternate(meeting_id, data),
        )

    def _seat_alternate(self, meeting_id: UUID, data: FormResult) -> None:
        if not data:
            return
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.seat_alternate(
                    meeting_id, UUID(data["senator_id"]), UUID(data["alternate_id"])
                )
            ),
            "Alternate seated.",
        )

    def action_unseat_alternate(self) -> None:
        meeting_id = self._selected_id("meetings-table")
        if meeting_id is None:
            return
        with open_ledger(self.database) as ledger:
            meeting = ledger.repository.get(meeting_id)
            senators = {senator.id: senator for senator in ledger.senators()}
        choices = tuple(
            (senators[senator_id].name, str(senator_id))
            for senator_id in meeting.alternates
            if senator_id in senators
        )
        self._show_form(
            "Unseat alternate",
            (
                FieldSpec("senator_id", "Senator", required=True, choices=choices),
                FieldSpec("reason", "Correction reason", required=True),
            ),
            lambda data: self._unseat_alternate(meeting_id, data),
        )

    def _unseat_alternate(self, meeting_id: UUID, data: FormResult) -> None:
        if not data:
            return
        self._apply(
            lambda: self._with_ledger(
                lambda ledger: ledger.unseat_alternate(
                    meeting_id, UUID(data["senator_id"]), data["reason"]
                )
            ),
            "Alternate assignment removed.",
        )

    def action_attendance(self) -> None:
        meeting_id = self._selected_id("meetings-table")
        if meeting_id is None:
            return
        self.push_screen(
            AttendanceDialog(),
            lambda data: self._preview_attendance(meeting_id, data),
        )

    @staticmethod
    def _split_emails(value: str) -> set[str]:
        return {part.strip() for part in re.split(r"[,;\n]", value) if part.strip()}

    def _preview_attendance(self, meeting_id: UUID, data: FormResult) -> None:
        if not data:
            return
        try:
            emails = self._split_emails(data["emails"])
            if data["path"]:
                emails.update(read_attendance_emails(Path(data["path"])))
            with open_ledger(self.database) as ledger:
                matched = match_attendance_emails(ledger, emails)
                if matched.ambiguous:
                    raise ValueError(
                        "Emails match multiple roster members: "
                        + ", ".join(matched.ambiguous)
                    )
                meeting = ledger.repository.get(meeting_id)
                senators = ledger.senators()
                roster = {member.id: member.name for member in [*senators, *ledger.alternates()]}
                proposed = {member.id for member in matched.members}
                current = set(meeting.present)
                created, cleared = self._absence_changes(meeting, senators, proposed)
        except Exception as error:
            self.notify(str(error), title="Attendance preview failed", severity="error")
            return

        added = [roster.get(member_id, str(member_id)) for member_id in proposed - current]
        removed = [roster.get(member_id, str(member_id)) for member_id in current - proposed]
        summary = (
            f"Matched members: {len(matched.members)}\n"
            f"Added: {', '.join(sorted(added)) or 'none'}\n"
            f"Removed: {', '.join(sorted(removed)) or 'none'}\n"
            f"New absences: {', '.join(created) or 'none'}\n"
            f"Cleared absences: {', '.join(cleared) or 'none'}\n"
            f"Unmatched emails: {', '.join(matched.unmatched) or 'none'}"
        )
        reason = data["reason"] or "Attendance recorded in TUI"
        self._pending_attendance = (
            meeting_id,
            tuple(member.id for member in matched.members),
            reason,
        )
        self.push_screen(
            ConfirmDialog("Attendance preview", summary, "Replace attendance"),
            self._confirm_attendance,
        )

    @staticmethod
    def _absence_changes(
        meeting: Meeting, senators: list[Senator], proposed_present: set[UUID]
    ) -> tuple[list[str], list[str]]:
        represented = set(proposed_present)
        represented.update(
            senator_id
            for senator_id, alternate_id in meeting.alternates.items()
            if alternate_id in proposed_present
        )
        created = []
        cleared = []
        for senator in senators:
            should_be_absent = (
                meeting.type == "regular"
                and senator.term_start <= meeting.date <= senator.term_end
                and senator.id not in represented
                and meeting.id not in senator.excused_absences
            )
            is_absent = meeting.id in senator.meeting_absences
            if should_be_absent and not is_absent:
                created.append(senator.name)
            elif not should_be_absent and is_absent:
                cleared.append(senator.name)
        return sorted(created), sorted(cleared)

    def _confirm_attendance(self, confirmed: bool | None) -> None:
        pending = self._pending_attendance
        self._pending_attendance = None
        if not confirmed or pending is None:
            return
        meeting_id, member_ids, reason = pending

        def operation() -> None:
            with open_ledger(self.database) as ledger:
                members = [ledger.repository.get(member_id) for member_id in member_ids]
                ledger.register_attendance(meeting_id, members, reason)

        self._apply(operation, "Attendance replaced.")

    def _with_ledger(self, operation: Callable[[object], object]) -> None:
        with open_ledger(self.database) as ledger:
            operation(ledger)
