from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase

from textual.widgets import DataTable, Input, Static, TabbedContent, TextArea

from senate_ledger.storage import open_ledger
from senate_ledger.tui import SenateLedgerTUI
from senate_ledger.tui.dialogs import AttendanceDialog, ConfirmDialog, FormDialog


class SenateLedgerTUITestCase(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.database = Path(self.temporary_directory.name) / "ledger.sqlite"

    async def test_dashboard_and_tables_load_persisted_records(self) -> None:
        with open_ledger(self.database) as ledger:
            ledger.add_senator(
                "Ada",
                "ada@example.org",
                "faculty",
                "regular",
                "senator",
                datetime(2026, 1, 1),
                datetime(2026, 12, 31),
            )
            ledger.schedule_meeting(datetime(2026, 8, 17))

        app = SenateLedgerTUI(self.database)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()

            self.assertEqual(app.query_one("#senators-table", DataTable).row_count, 1)
            self.assertEqual(app.query_one("#meetings-table", DataTable).row_count, 1)
            self.assertEqual(str(app.query_one("#metric-active", Static).content), "1")

    async def test_add_senator_form_persists_a_senator(self) -> None:
        app = SenateLedgerTUI(self.database)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.press("2", "n")
            await pilot.pause()
            self.assertIsInstance(app.screen, FormDialog)

            values = {
                "name": "Ada",
                "email": "ada@example.org",
                "voting_unit": "faculty",
                "member_type": "regular",
                "position": "senator",
                "term_start": "2026-01-01",
                "term_end": "2026-12-31",
            }
            for key, value in values.items():
                app.screen.query_one(f"#field-{key}", Input).value = value
            await pilot.click("#save")
            await pilot.pause()

            self.assertEqual(app.query_one("#senators-table", DataTable).row_count, 1)
        with open_ledger(self.database) as ledger:
            self.assertEqual(ledger.senators()[0].email, "ada@example.org")

    async def test_attendance_preview_and_confirmation_persist_attendance(self) -> None:
        with open_ledger(self.database) as ledger:
            senator_id = ledger.add_senator(
                "Ada",
                "ada@example.org",
                "faculty",
                "regular",
                "senator",
                datetime(2026, 1, 1),
                datetime(2026, 12, 31),
            )
            meeting_id = ledger.schedule_meeting(datetime(2026, 8, 17))

        app = SenateLedgerTUI(self.database)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.press("4", "a")
            await pilot.pause()
            self.assertIsInstance(app.screen, AttendanceDialog)
            app.screen.query_one("#attendance-emails", TextArea).text = "ada@example.org"

            await pilot.click("#preview")
            await pilot.pause()
            self.assertIsInstance(app.screen, ConfirmDialog)
            await pilot.click("#confirm")
            await pilot.pause()

            self.assertEqual(
                app.query_one("#main-tabs", TabbedContent).active, "meetings"
            )

        with open_ledger(self.database) as ledger:
            meeting = ledger.repository.get(meeting_id)
            senator = ledger.repository.get(senator_id)
            self.assertEqual(meeting.present, [senator_id])
            self.assertEqual(senator.meeting_absences, [])
