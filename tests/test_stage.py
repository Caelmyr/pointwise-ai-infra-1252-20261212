from stripfocus.storage import InvalidOperation
from support import StripCase


class TestStage(StripCase):
    def setUp(self):
        super().setUp()
        self.setup_stage()

    def test_open_replay_does_not_reset_consumed_travel(self):
        self.take(3)
        retry = self.op('open-stage', x=0, y=0, stroke=7)
        self.assertEqual((retry['head'], retry['remaining']), (3,4))

    def test_forecast_budget_includes_a_move_in_each_direction(self):
        self.take(3)
        data = self.op('forecast', points=[1,5])
        self.assertEqual(data['minimum_stroke'], 6)
        self.assertTrue(all(item['stroke'] == 6 and not item['fits'] for item in data['paths']))

    def test_turn_id_advances_only_when_direction_changes(self):
        self.take(3)
        first = self.op('turn', direction='west')
        second = self.op('turn', direction='west')
        self.assertEqual(first, second)
        self.assertEqual((second['turn'], second['head'], second['remaining']), (1,3,4))

    def test_nomination_does_not_spend_motor_stroke(self):
        self.op('nominate', ticket='far', x=5, y=0)
        self.assertEqual(self.op('stage')['remaining'], 7)
        self.take(3)
        self.assertEqual(self.op('stage')['remaining'], 4)

    def test_closed_direction_rejects_a_target_on_the_opposite_side(self):
        self.take(3)
        self.op('turn', direction='west')
        with self.assertRaisesRegex(InvalidOperation, 'behind the approach'):
            self.op('nominate', ticket='future', x=5, y=0)

    def test_remaining_stroke_even_before_first_photo_can_block_target(self):
        self.op('open-stage', job='limited', x=0, y=0, stroke=1)
        with self.assertRaisesRegex(InvalidOperation, 'cannot reach'):
            self.op('nominate', job='limited', ticket='far', x=3, y=0)
        self.assertEqual(self.op('stage-list')[0]['remaining'], 1)

    def test_motion_log_reconciles_across_multiple_real_captures(self):
        self.take(3)
        self.take(5)
        state = self.op('motion-log')
        self.assertTrue(state['conserved'])
        self.assertEqual((state['travelled'], state['recorded_remaining']), (5, 2))
        self.assertEqual([item['distance'] for item in state['segments']], [3, 2])

    def test_job_identifier_binds_origin_as_well_as_current_position(self):
        self.take(3)
        with self.assertRaisesRegex(InvalidOperation, 'different stroke'):
            self.op('open-stage', x=3, y=0, stroke=7)
