from stripfocus.scenario import sources, tile
from stripfocus.storage import InvalidOperation
from support import StripCase


class TestTiles(StripCase):
    def test_overlap_replay_counts_source_identity_only_once(self):
        rows = sources()
        report = self.op('ingest', tiles=rows + rows[:1])
        self.assertEqual((report['stored'], report['seen'], report['replayed']), (7, 9, 2))

    def test_late_revision_does_not_resurrect_masked_center(self):
        masked = tile(3, 0, 1, 1, [400], revision=3, valid=[False])
        live = tile(3, 0, 1, 1, [12], revision=2)
        self.op('ingest', tiles=[masked, live])
        source = self.op('source', x=3, y=0)
        self.assertEqual([sample['revision'] for sample in source['versions']], [2,3])
        self.assertFalse(source['current']['clear'])

    def test_conflicting_overlap_rolls_back_requested_chunk(self):
        self.source()
        valid = tile(6, 0, 1, 1, [11], revision=2)
        conflict = tile(3, 0, 1, 1, [4])
        with self.assertRaisesRegex(InvalidOperation, 'conflicting revision'):
            self.op('ingest', tiles=[valid, conflict])
        self.assertEqual(len(self.op('source', x=6, y=0)['versions']), 1)

    def test_missing_masked_and_usable_zero_are_distinct(self):
        self.op('ingest', tiles=[tile(1, 0, 2, 1, [999, 0], valid=[False, True])])
        result = self.op('strip', y=0, start=0, stop=3)['samples']
        self.assertEqual([item['use'] for item in result], [False, False, True])
        self.assertIsNone(result[0]['source'])
        self.assertEqual(result[2]['source']['value'], 0)

    def test_intake_counts_superseded_evidence_without_inflating_coverage(self):
        self.source()
        self.correct()
        data = self.op('intake-report')
        self.assertEqual((data['stored'], data['clear'], data['masked'], data['unobserved']), (8, 7, 0, 0))
        self.assertEqual(data['revisions'], [dict(revision=1, live=6, stored=7), dict(revision=2, live=1, stored=1)])

    def test_scope_reports_interleaved_span_states(self):
        self.op('ingest', tiles=[tile(1, 0, 3, 1, [7, 8, 8], valid=[True, False, False])])
        spans = self.op('source-coverage')['lines'][0]['spans']
        self.assertEqual([(x['start'], x['stop'], x['status']) for x in spans],
                         [(0,1,'missing'),(1,2,'clear'),(2,4,'masked'),(4,7,'missing')])

    def test_rolled_source_names_prevent_same_coordinate_alias(self):
        from stripfocus.scenario import plan

        self.source()
        self.op('register', **plan('copper'))
        self.op('ingest', roll='copper', tiles=[tile(1, 0, 1, 1, [606])])
        self.assertEqual(self.op('source', x=1, y=0)['current']['value'], 10)
        self.assertEqual(self.op('source', roll='copper', x=1, y=0)['current']['value'], 606)

    def test_shape_padding_is_rejected_instead_of_counting_new_pixels(self):
        with self.assertRaisesRegex(InvalidOperation, 'match the tile area'):
            self.op('ingest', tiles=[tile(2, 0, 1, 1, [0,9999])])
