from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import UUID

from senate_ledger.cli import app


class SenateLedgerCliTestCase(TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.database = Path(self.temporary_directory.name) / "ledger.sqlite"

    def run_cli(self, *arguments: str) -> str:
        output = StringIO()
        with redirect_stdout(output):
            app(
                [*arguments, "--database", str(self.database)],
                exit_on_error=False,
                result_action="return_value",
            )
        return output.getvalue()

    def add_senator(self, name: str = "Ada") -> UUID:
        output = self.run_cli(
            "senator",
            "add",
            name,
            "--email",
            f"{name.lower()}@example.org",
            "--voting-unit",
            "faculty",
            "--member-type",
            "regular",
            "--position",
            "senator",
            "--term-start",
            "2026-01-01",
            "--term-end",
            "2026-12-31",
        )
        return UUID(output.strip())

    def test_senator_commands_share_a_persistent_database(self) -> None:
        senator_id = self.add_senator()

        output = self.run_cli("senator", "list")

        self.assertIn(str(senator_id), output)
        self.assertIn("Ada", output)

    def test_meeting_attendance_command_records_present_senators(self) -> None:
        senator_id = self.add_senator()
        meeting_id = UUID(
            self.run_cli("meeting", "schedule", "2026-08-17").strip()
        )

        output = self.run_cli(
            "meeting", "attendance", str(meeting_id), str(senator_id)
        )

        self.assertIn("Recorded 1 present senator", output)
        meetings = self.run_cli("meeting", "list")
        self.assertIn(str(meeting_id), meetings)
        self.assertIn("regular", meetings)

    def test_quorum_command_prints_the_requirement(self) -> None:
        self.add_senator()
        self.add_senator("Grace")

        output = self.run_cli("quorum", "--date", "2026-08-17")

        self.assertEqual(output.strip(), "1")
