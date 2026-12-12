import json

from stripfocus.maps.contracts import canonical, signature
from stripfocus.storage import InvalidOperation
from support import StripCase


class TestMaps(StripCase):
    def setUp(self):
        super().setUp()
        self.source()

    def test_freeze_is_idempotent_across_worker_grid(self):
        first = self.op('freeze', block_width=1, block_height=1)
        self.assertEqual(self.op('freeze', block_width=3), first)
        self.assertEqual(len(self.op('maps')), 1)

    def test_old_source_proof_is_reproducible_after_revision(self):
        self.op('freeze')
        previous = self.op('map-proof', generation=1, x=3, y=0)
        self.correct()
        self.op('freeze')
        self.assertEqual(self.op('map-proof', generation=1, x=3, y=0), previous)
        self.assertTrue(previous['reconciliation']['balanced'])
        current = self.op('map-proof', x=3, y=0)
        self.assertEqual(current['pixel']['contrast'], '6')

    def test_cross_core_diagnostic_lists_only_changed_evidence(self):
        self.op('freeze')
        self.correct()
        after = self.op('freeze')
        delta = self.op('map-diff', before=1, after=after['generation'])['changed']
        self.assertEqual([p['x'] for p in delta], [1,2,3])
        self.assertEqual(delta[0]['added_support'], [(2,0,2)])
        self.assertFalse(delta[0]['before_candidate'])
        self.assertTrue(delta[0]['after_candidate'])

    def test_historical_candidate_sample_footprint_deduplicates_support(self):
        self.op('freeze')
        history = self.op('map-footprint', generation=1)
        self.assertEqual(history['candidates'], 2)
        entries = {item['x']: item for item in history['samples']}
        self.assertEqual(entries[4]['centers'], 2)
        self.assertNotIn(2, entries)

    def test_saved_content_digest_prevents_false_proof(self):
        self.op('freeze')
        self.db.execute("UPDATE contrast_maps SET sha256 = 'damaged'")
        with self.assertRaisesRegex(InvalidOperation, 'digest'):
            self.op('map-proof', x=1, y=0)

    def test_diff_after_freeze_reports_ready_sources_without_counting_equal_points(self):
        self.op('freeze')
        self.assertEqual(self.op('changes')['changes'], [])
        self.correct()
        data = self.op('changes')
        self.assertEqual(data['compared_to'], 1)
        self.assertEqual([item['x'] for item in data['changes'] if item['state'] == 'entered'], [1])

    def test_map_inventory_keeps_previous_generation(self):
        self.op('freeze')
        self.correct()
        self.op('freeze')
        history = self.op('maps')
        self.assertEqual([(item['generation'], item['current']) for item in history], [(1,False),(2,True)])

    def test_balanced_sums_do_not_certify_a_different_candidate(self):
        self.op('freeze')
        raw = self.db.execute('SELECT result FROM contrast_maps').fetchone()['result']
        chart = json.loads(raw)
        chart['pixels'][1]['candidate'] = True
        self.db.execute('UPDATE contrast_maps SET result = ?, sha256 = ?',
                        (canonical(chart), signature(chart)))
        verdict = self.op('map-proof', x=1, y=0)['reconciliation']
        self.assertEqual(verdict['weighted_sum'], 52)
        self.assertFalse(verdict['balanced'])

    def test_frozen_mask_remains_authentic_after_repair(self):
        self.op('freeze')
        self.correct()
        self.op('freeze')
        before = self.op('map-proof', generation=1, x=2, y=0)
        after = self.op('map-proof', generation=2, x=2, y=0)
        self.assertFalse(before['pixel']['center']['clear'])
        self.assertIsNone(before['pixel']['contrast'])
        self.assertEqual(after['pixel']['center']['value'], 0)
        self.assertTrue(before['reconciliation']['balanced'])
        self.assertTrue(after['reconciliation']['balanced'])
