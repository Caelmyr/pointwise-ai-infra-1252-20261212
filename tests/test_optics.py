from stripfocus.scenario import pulse
from stripfocus.storage import InvalidOperation
from support import StripCase


class TestOptics(StripCase):
    def setUp(self):
        super().setUp()
        self.setup_stage()

    def test_east_and_west_calibration_read_same_target(self):
        self.op('pulse', **pulse('east-3', 60))
        self.op('turn', direction='west')
        self.op('pulse', **pulse('west-3', 66, 'west', 1))
        measure = self.op('fiducial', east_pulse='east-3', west_pulse='west-3')
        self.assertEqual((measure['column'], measure['measured_backlash']), (3, 6))
        self.assertTrue(measure['valid_pair'])

    def test_pulse_revisions_do_not_overwrite_hardware_evidence(self):
        original = self.op('pulse', **pulse('image', 60))
        self.assertEqual(original, self.op('pulse', **pulse('image', 60)))
        with self.assertRaisesRegex(InvalidOperation, 'different capture'):
            self.op('pulse', **pulse('image', 59))

    def test_correct_column_from_previous_direction_is_diagnosed(self):
        self.op('pulse', **pulse('return', 20))
        self.op('turn', direction='west')
        signal = self.op('align', pulse='return', x=1)
        self.assertEqual(signal['column'], 1)
        self.assertEqual(signal['problems'], ['approach-mismatch', 'turn-mismatch'])

    def test_off_grid_pulse_has_residue_without_masking_its_origin(self):
        self.op('pulse', **pulse('shift', 62))
        evidence = self.op('align', pulse='shift', x=3)
        self.assertEqual(evidence['problems'], ['off-raster', 'target-mismatch'])
        residual = self.op('pulse-residuals', x=3)['readings'][0]
        self.assertEqual((residual['closest_grid_offset'], residual['subgrid_residue']), (0, 2))

    def test_turn_report_keeps_prior_raw_capture_separate(self):
        self.op('pulse', **pulse('before', 20))
        self.op('turn', direction='west')
        self.op('pulse', **pulse('after', 26, 'west', 1))
        self.assertEqual([item['pulse'] for item in self.op('pulses', turn=0)['captures']], ['before'])
        self.assertEqual(self.op('pulse-coverage')['coverage'], [dict(x=1, east=0, west=1)])

    def test_nominal_strip_returns_distinct_ticks_for_both_approaches(self):
        marks = self.op('nominal', start=4, stop=6)['marks']
        self.assertEqual(marks, [dict(x=4,east=80,west=86),dict(x=5,east=100,west=106)])

    def test_negative_compensated_position_is_outside_raster(self):
        sample = self.op('pulse', **pulse('wrong-end', 1, 'west', 0))
        self.assertIsNone(sample['column'])
        self.assertIn('off-raster', sample['problems'])
