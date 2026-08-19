from datetime import datetime
from unittest import TestCase

from senate_ledger.domain import Alternate, Meeting, SenateLedger, Senator
from senate_ledger.member_details import Position
from senate_ledger.voting_units import VotingUnit


class SenateLedgerTestCase(TestCase):
    def setUp(self) -> None:
        self.app = SenateLedger()
        self.term_start = datetime(2026, 1, 1)
        self.term_end = datetime(2026, 12, 31)

    def add_senator(
        self,
        name: str,
        member_type: str = "regular",
        voting_unit: VotingUnit = VotingUnit.MEDICINE,
        position: Position = Position.NONE,
    ):
        return self.app.add_senator(
            name=name,
            email=f"{name.lower()}@example.org",
            voting_unit=voting_unit,
            member_type=member_type,
            position=position,
            term_start=self.term_start,
            term_end=self.term_end,
        )

    def test_end_senator_is_persisted_as_an_event(self) -> None:
        senator_id = self.add_senator("Ada")
        end_date = datetime(2026, 8, 17)

        self.app.end_senator(senator_id, "resigned", end_date)

        senator = self.app.repository.get(senator_id)
        self.assertIsInstance(senator, Senator)
        self.assertEqual(senator.term_end, end_date)
        self.assertEqual(senator.end_reason, "resigned")
        self.assertEqual(senator.version, 2)

    def test_correct_senator_details_and_reinstate_service(self) -> None:
        senator_id = self.add_senator("Ada")
        self.app.correct_senator(
            senator_id,
            reason="Corrected directory information",
            name="Ada Lovelace",
            email="ada.lovelace@example.org",
            position="Speaker",
        )
        self.app.end_senator(senator_id, "Entered in error", datetime(2026, 8, 1))

        self.app.reinstate_senator(
            senator_id,
            datetime(2027, 12, 31),
            "The term ending was entered in error",
        )

        senator = self.app.repository.get(senator_id)
        self.assertEqual(senator.name, "Ada Lovelace")
        self.assertEqual(senator.email, "ada.lovelace@example.org")
        self.assertEqual(senator.position, "Speaker")
        self.assertEqual(senator.term_end, datetime(2027, 12, 31))
        self.assertIsNone(senator.end_reason)

    def test_correct_alternate_details(self) -> None:
        alternate_id = self.app.add_alternate(
            "Grace",
            "wrong@example.org",
            VotingUnit.MEDICINE,
            self.term_start,
            self.term_end,
        )

        self.app.correct_alternate(
            alternate_id,
            reason="Corrected email",
            email="grace@example.org",
        )

        alternate = self.app.repository.get(alternate_id)
        self.assertIsInstance(alternate, Alternate)
        self.assertEqual(alternate.email, "grace@example.org")

    def test_rejects_invalid_voting_unit_when_adding_a_member(self) -> None:
        with self.assertRaisesRegex(ValueError, "not a valid VotingUnit"):
            self.app.add_senator(
                "Ada",
                "ada@example.org",
                "faculty",  # type: ignore[arg-type]
                "regular",
                "None",
                self.term_start,
                self.term_end,
            )

        with self.assertRaisesRegex(ValueError, "not a valid VotingUnit"):
            self.app.add_alternate(
                "Grace",
                "grace@example.org",
                "students",  # type: ignore[arg-type]
                self.term_start,
                self.term_end,
            )

    def test_rejects_invalid_voting_unit_when_correcting_a_member(self) -> None:
        senator_id = self.add_senator("Ada")

        with self.assertRaisesRegex(ValueError, "not a valid VotingUnit"):
            self.app.correct_senator(
                senator_id,
                reason="Incorrect correction",
                voting_unit="faculty",  # type: ignore[arg-type]
            )

        senator = self.app.repository.get(senator_id)
        self.assertEqual(senator.voting_unit, VotingUnit.MEDICINE)

    def test_rejects_invalid_member_type_and_position(self) -> None:
        with self.assertRaisesRegex(ValueError, "not a valid MemberType"):
            self.app.add_senator(
                "Ada",
                "ada@example.org",
                VotingUnit.MEDICINE,
                "alumni",  # type: ignore[arg-type]
                "None",
                self.term_start,
                self.term_end,
            )

        with self.assertRaisesRegex(ValueError, "not a valid Position"):
            self.app.add_senator(
                "Ada",
                "ada@example.org",
                VotingUnit.MEDICINE,
                "regular",
                "senator",  # type: ignore[arg-type]
                self.term_start,
                self.term_end,
            )

    def test_officer_positions_cannot_overlap(self) -> None:
        self.add_senator("Ada", position=Position.SPEAKER)

        with self.assertRaisesRegex(
            ValueError, "Speaker position is already held"
        ):
            self.add_senator("Grace", position=Position.SPEAKER)

        self.add_senator("Marie", position=Position.TREASURER)
        self.add_senator("Katherine")
        self.add_senator("Dorothy")

    def test_officer_position_can_be_reused_after_term_ends(self) -> None:
        self.add_senator("Ada", position=Position.SECRETARY)

        senator_id = self.app.add_senator(
            "Grace",
            "grace@example.org",
            VotingUnit.MEDICINE,
            "regular",
            Position.SECRETARY,
            datetime(2027, 1, 1),
            datetime(2027, 12, 31),
        )

        self.assertIsNotNone(senator_id)

    def test_correction_cannot_duplicate_an_officer_position(self) -> None:
        self.add_senator("Ada", position=Position.VICE_SPEAKER)
        grace_id = self.add_senator("Grace")

        with self.assertRaisesRegex(
            ValueError, "Vice-speaker position is already held"
        ):
            self.app.correct_senator(
                grace_id,
                reason="Elected as an officer",
                position=Position.VICE_SPEAKER,
            )

    def test_reinstatement_cannot_create_an_officer_overlap(self) -> None:
        ada_id = self.add_senator("Ada", position=Position.PARLEMENTARIAN)
        self.app.end_senator(ada_id, "Term ended", datetime(2026, 6, 30))
        self.app.add_senator(
            "Grace",
            "grace@example.org",
            VotingUnit.MEDICINE,
            "regular",
            Position.PARLEMENTARIAN,
            datetime(2026, 7, 1),
            self.term_end,
        )

        with self.assertRaisesRegex(
            ValueError, "Parlementarian position is already held"
        ):
            self.app.reinstate_senator(
                ada_id,
                self.term_end,
                "Original end date was incorrect",
            )

    def test_seat_alternate_is_persisted(self) -> None:
        senator_id = self.add_senator("Ada")
        alternate_id = self.app.add_alternate(
            "Grace",
            "grace@example.org",
            VotingUnit.MEDICINE,
            self.term_start,
            self.term_end,
        )
        meeting_id = self.app.schedule_meeting(datetime(2026, 8, 17))

        self.app.seat_alternate(meeting_id, senator_id, alternate_id)

        meeting = self.app.repository.get(meeting_id)
        self.assertIsInstance(meeting, Meeting)
        self.assertEqual(meeting.alternates, {senator_id: alternate_id})

    def test_alternate_must_match_senators_voting_unit(self) -> None:
        senator_id = self.add_senator("Ada")
        alternate_id = self.app.add_alternate(
            "Grace",
            "grace@example.org",
            VotingUnit.SURGERY,
            self.term_start,
            self.term_end,
        )
        meeting_id = self.app.schedule_meeting(datetime(2026, 8, 17))

        with self.assertRaises(ValueError):
            self.app.seat_alternate(meeting_id, senator_id, alternate_id)

    def test_present_seated_alternate_prevents_senator_absence(self) -> None:
        senator_id = self.add_senator("Ada")
        alternate_id = self.app.add_alternate(
            "Grace",
            "grace@example.org",
            VotingUnit.MEDICINE,
            self.term_start,
            self.term_end,
        )
        meeting_id = self.app.schedule_meeting(datetime(2026, 8, 17))
        self.app.seat_alternate(meeting_id, senator_id, alternate_id)
        alternate = self.app.repository.get(alternate_id)

        self.app.register_attendance(meeting_id, [alternate])

        senator = self.app.repository.get(senator_id)
        meeting = self.app.repository.get(meeting_id)
        self.assertEqual(senator.meeting_absences, [])
        self.assertIn(alternate_id, meeting.present)

    def test_unseating_present_alternate_recalculates_absence(self) -> None:
        senator_id = self.add_senator("Ada")
        alternate_id = self.app.add_alternate(
            "Grace",
            "grace@example.org",
            VotingUnit.MEDICINE,
            self.term_start,
            self.term_end,
        )
        meeting_id = self.app.schedule_meeting(datetime(2026, 8, 17))
        self.app.seat_alternate(meeting_id, senator_id, alternate_id)
        alternate = self.app.repository.get(alternate_id)
        self.app.register_attendance(meeting_id, [alternate])

        self.app.unseat_alternate(
            meeting_id, senator_id, "The alternate assignment was entered in error"
        )

        senator = self.app.repository.get(senator_id)
        meeting = self.app.repository.get(meeting_id)
        self.assertEqual(senator.meeting_absences, [meeting_id])
        self.assertNotIn(senator_id, meeting.alternates)

    def test_regular_meeting_absences_are_persisted_and_can_be_cleared(self) -> None:
        present_id = self.add_senator("Ada")
        absent_id = self.add_senator("Grace")
        meeting_id = self.app.schedule_meeting(datetime(2026, 8, 17))
        present = self.app.repository.get(present_id)

        self.app.register_attendance(meeting_id, [present])

        absent = self.app.repository.get(absent_id)
        self.assertEqual(absent.meeting_absences, [meeting_id])

        self.app.register_attendance(
            meeting_id, [present, self.app.repository.get(absent_id)]
        )
        absent = self.app.repository.get(absent_id)
        self.assertEqual(absent.meeting_absences, [])

    def test_replacing_attendance_can_remove_incorrectly_present_senator(self) -> None:
        senator_id = self.add_senator("Ada")
        meeting_id = self.app.schedule_meeting(datetime(2026, 8, 17))
        senator = self.app.repository.get(senator_id)
        self.app.register_attendance(meeting_id, [senator])

        self.app.register_attendance(
            meeting_id, [], reason="Removed an incorrectly recorded attendee"
        )

        meeting = self.app.repository.get(meeting_id)
        senator = self.app.repository.get(senator_id)
        self.assertEqual(meeting.present, [])
        self.assertEqual(senator.meeting_absences, [meeting_id])

    def test_meeting_corrections_recalculate_absences(self) -> None:
        senator_id = self.app.add_senator(
            "Ada",
            "ada@example.org",
            VotingUnit.MEDICINE,
            "regular",
            "None",
            datetime(2026, 8, 10),
            self.term_end,
        )
        meeting_id = self.app.schedule_meeting(datetime(2026, 8, 1))
        self.app.register_attendance(meeting_id, [])

        self.app.reschedule_meeting(
            meeting_id, datetime(2026, 8, 17), "Original date was incorrect"
        )
        senator = self.app.repository.get(senator_id)
        self.assertEqual(senator.meeting_absences, [meeting_id])

        self.app.correct_meeting_type(
            meeting_id, "special", "This was a special meeting"
        )
        senator = self.app.repository.get(senator_id)
        self.assertEqual(senator.meeting_absences, [])

    def test_non_regular_meetings_do_not_create_absences(self) -> None:
        senator_id = self.add_senator("Ada")
        meeting_id = self.app.schedule_meeting(
            datetime(2026, 8, 17), meeting_type="special"
        )

        self.app.register_attendance(meeting_id, [])

        senator = self.app.repository.get(senator_id)
        self.assertEqual(senator.meeting_absences, [])

    def test_three_absences_remove_non_ex_officio_from_good_standing(self) -> None:
        regular_id = self.add_senator("Ada")
        ex_officio_id = self.add_senator("Grace", member_type="ex_officio")
        for day in (1, 8, 15):
            meeting_id = self.app.schedule_meeting(datetime(2026, 8, day))
            self.app.register_attendance(meeting_id, [])

        standing_ids = {
            senator.id
            for senator in self.app.senators_in_good_standing(
                datetime(2026, 8, 17)
            )
        }

        self.assertNotIn(regular_id, standing_ids)
        self.assertIn(ex_officio_id, standing_ids)

    def test_excused_absence_does_not_count_and_can_be_revoked(self) -> None:
        senator_id = self.add_senator("Ada")
        meeting_ids = []
        for day in (1, 8, 15):
            meeting_id = self.app.schedule_meeting(datetime(2026, 8, day))
            meeting_ids.append(meeting_id)
            self.app.register_attendance(meeting_id, [])

        self.app.excuse_absence(
            senator_id, meeting_ids[-1], "Approved medical leave"
        )
        self.app.register_attendance(
            meeting_ids[-1], [], reason="Corrected attendance import"
        )

        senator = self.app.repository.get(senator_id)
        self.assertEqual(senator.meeting_absences, meeting_ids[:2])
        self.assertEqual(
            senator.excused_absences[meeting_ids[-1]], "Approved medical leave"
        )
        self.assertIn(
            senator_id,
            {
                member.id
                for member in self.app.senators_in_good_standing(
                    datetime(2026, 8, 17)
                )
            },
        )

        self.app.revoke_excused_absence(
            senator_id, meeting_ids[-1], "Excuse was granted to the wrong senator"
        )

        senator = self.app.repository.get(senator_id)
        self.assertEqual(senator.meeting_absences, meeting_ids)
        self.assertNotIn(meeting_ids[-1], senator.excused_absences)

    def test_finds_senators_whose_terms_need_to_be_ended(self) -> None:
        fallen_id = self.add_senator("Ada")
        ended_id = self.add_senator("Grace")
        self.add_senator("Marie", member_type="ex_officio")
        for day in (1, 8, 15):
            meeting_id = self.app.schedule_meeting(datetime(2026, 8, day))
            self.app.register_attendance(meeting_id, [])
        self.app.end_senator(ended_id, "excessive absences", datetime(2026, 8, 16))

        fallen_ids = {
            senator.id
            for senator in self.app.senators_fallen_out_of_good_standing(
                datetime(2026, 8, 17)
            )
        }

        self.assertEqual(fallen_ids, {fallen_id})

    def test_quorum_excludes_ex_officio_members(self) -> None:
        for index in range(4):
            self.add_senator(f"Senator{index}")
        self.add_senator("ExOfficio", member_type="ex_officio")

        quorum = self.app.determine_quorum(datetime(2026, 8, 17))

        self.assertEqual(quorum, 2)
