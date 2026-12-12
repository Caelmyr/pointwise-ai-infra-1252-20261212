from pathlib import Path
from tempfile import TemporaryDirectory

from stripfocus.console import dispatch
from stripfocus.scenario import demo, pulse
from stripfocus.storage import database, InvalidOperation
from support import StripCase


class TestInspection(StripCase):
    def setUp(self):
        super().setUp()
        self.setup_stage()

    def test_repeat_photo_ack_only_advances_once(self):
        first = self.take(3)
        self.take(5)
        self.assertEqual(self.op('ack', ticket='photo-3', pulse='photo-3'), first)
        self.assertEqual(self.op('stage')['head'], 5)
        self.assertEqual(len(self.op('photos')), 2)

    def test_optical_signal_requires_persisted_instrument_evidence(self):
        self.op('nominate', x=3, y=0, ticket='coverage')
        with self.assertRaisesRegex(InvalidOperation, 'pulse is not on file'):
            self.op('ack', ticket='coverage', pulse='missing')
        self.assertEqual(self.op('stage')['head'], 0)

    def test_map_update_leaves_frozen_candidate_evidence_traceable(self):
        self.take(3)
        self.correct()
        self.op('freeze')
        original = self.op('photos')[0]
        self.assertEqual(original['generation'], 1)
        self.assertEqual(original['target']['contrast'], '4')
        self.assertEqual(self.op('map-proof', x=3, y=0)['pixel']['contrast'], '6')

    def test_old_pending_nomination_rejected_after_turn(self):
        self.op('nominate', x=3, y=0, ticket='old')
        self.op('pulse', **pulse('prior-turn', 60))
        self.op('turn', direction='west')
        with self.assertRaisesRegex(InvalidOperation, 'earlier approach'):
            self.op('ack', ticket='old', pulse='prior-turn')

    def test_work_order_exposes_motor_location_as_derived_metadata(self):
        self.take(3)
        listing = self.op('work-order')
        self.assertEqual([(item['target']['x'], item['encoder']) for item in listing['reachable']], [(5,100)])
        self.assertEqual(self.op('condition')['completed'], [3])

    def test_issued_cell_cannot_move_when_ticket_retried(self):
        issued = self.op('nominate', x=3, y=0, ticket='first')
        self.assertEqual(self.op('nominate', x=3, y=0, ticket='first'), issued)
        with self.assertRaisesRegex(InvalidOperation, 'different coordinate'):
            self.op('nominate', x=5, y=0, ticket='first')

    def test_real_sqlite_reopen_preserves_stage_and_acceptance(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / 'proof.sqlite'
            expected = demo(target)
            with database(target) as connection:
                stage = dispatch(connection, 'stage', {'job': 'review'})
                results = dispatch(connection, 'photos', {'job': 'review'})
            self.assertEqual(stage, expected['stage'])
            self.assertEqual(results[0]['receipt'], expected['receipt'])

    def test_fitting_current_nomination_does_not_override_an_actual_photo(self):
        self.take(3)
        with self.assertRaisesRegex(InvalidOperation, 'already photographed'):
            self.op('nominate', x=3, y=0, ticket='repeated')
