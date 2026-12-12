from stripfocus.scenario import plan
from stripfocus.storage import InvalidOperation
from support import StripCase


class TestRoll(StripCase):
    def test_registration_requires_same_geometry_on_retry(self):
        self.assertEqual(self.op('register', **plan()), plan())
        with self.assertRaisesRegex(InvalidOperation, 'different scanning setup'):
            self.op('register', **plan(width=8))

    def test_backlash_cannot_alias_the_following_grid_station(self):
        alternate = {**plan('other'), 'backlash': 20}
        with self.assertRaisesRegex(InvalidOperation, 'backlash'):
            self.op('register', **alternate)

    def test_grid_handles_non_divisible_tail_core(self):
        blocks = self.op('block-plan', block_width=3, block_height=1)['blocks']
        self.assertEqual([b['core']['width'] for b in blocks], [3, 3, 1])
        self.assertEqual(blocks[-1]['apron'], dict(x=5, y=0, width=2, height=1))

    def test_ragged_tail_address_uses_actual_width(self):
        self.op('register', **plan('large', 8, 5))
        address = self.op('block-address', roll='large', x=7, y=4, block_width=3, block_height=3)
        self.assertEqual((address['block_index'], address['within_block']), (5, 3))
        self.assertEqual(address['core'], dict(x=6, y=3, width=2, height=2))

    def test_change_across_block_boundary_affects_both_cores(self):
        data = self.op('block-impact', x=2, y=0, width=1, height=1, block_width=2)
        self.assertEqual([row['index'] for row in data['affected_blocks']], [0, 1])
        self.assertEqual(data['affected_blocks'][0]['affected_centers'], dict(x=1, y=0, width=1, height=1))

    def test_guard_clips_only_at_real_raster_edge(self):
        area = self.op('guard', x=0, y=0, guard=2)
        self.assertEqual(area['requested'], dict(x=-2, y=-2, width=5, height=5))
        self.assertEqual(area['visible'], dict(x=0, y=0, width=3, height=1))
        self.assertEqual(area['clipped_cells'], 22)

    def test_roll_rejects_overlarge_image_area(self):
        with self.assertRaisesRegex(InvalidOperation, '32768 cells'):
            self.op('register', **plan('large', 400, 400))
