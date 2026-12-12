import json
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

from stripfocus.console import dispatch, initialize
from stripfocus.http_api import server
from stripfocus.__main__ import main
from stripfocus.scenario import correction, plan, pulse, sources, tile
from stripfocus.storage import database, InvalidOperation
from support import StripCase


class TestAdoptMap(StripCase):
    def setUp(self):
        super().setUp()
        self.setup_stage()

    def adopt(self, name='corr-2'):
        return self.op('adopt-map', adoption=name)

    def shoot(self, job, x, token):
        stage = self.op('stage', job=job)
        self.op('nominate', job=job, ticket=token, x=x, y=0)
        encoder = x * 20 + (0 if stage['direction'] == 'east' else 6)
        self.op('pulse', job=job, **pulse(token, encoder, stage['direction'], stage['turn']))
        return self.op('ack', job=job, ticket=token, pulse=token)

    def test_adoption_publishes_revised_map_and_plans_round(self):
        self.take(3)
        self.correct()
        record = self.adopt()
        self.assertEqual((record['previous_generation'], record['generation']), (1, 2))
        self.assertTrue(record['published'])
        self.assertEqual(record['entered'], [{'x': 1, 'contrast': '7/2'}])
        self.assertEqual(record['left'], [])
        self.assertEqual(record['completed'], [3])
        self.assertEqual(record['itinerary'], [
            {'x': 5, 'leg': 0, 'direction': 'east', 'cost': 2, 'cumulative': 2, 'encoder': 100}])
        self.assertEqual(record['deferred'],
                         [{'x': 1, 'reason': 'target is behind the approach direction'}])
        self.assertEqual((record['head'], record['remaining'], record['stroke']), (3, 4, 2))
        self.assertEqual(self.op('stage')['generation'], 2)
        self.assertEqual(len(self.op('maps')), 2)
        before = self.op('map-proof', generation=1, x=1, y=0)
        after = self.op('map-proof', generation=2, x=1, y=0)
        self.assertEqual((before['pixel']['weight'], before['pixel']['candidate']), (6, False))
        self.assertEqual((after['pixel']['weight'], after['pixel']['candidate']), (8, True))
        self.assertTrue(after['reconciliation']['balanced'])
        self.assertEqual(after['pixel']['support'][-1]['revision'], 2)

    def test_replay_returns_stored_record_even_after_progress(self):
        self.take(3)
        self.correct()
        record = self.adopt()
        self.assertEqual(self.adopt(), record)
        self.take(5)
        self.assertEqual(self.adopt(), record)
        self.assertEqual(self.op('stage')['head'], 5)

    def test_unchanged_evidence_publishes_no_generation(self):
        self.take(3)
        record = self.adopt('noop')
        self.assertFalse(record['published'])
        self.assertEqual((record['previous_generation'], record['generation']), (1, 1))
        self.assertEqual(record['entered'], [])
        self.assertEqual(record['left'], [])
        self.assertEqual(len(self.op('maps')), 1)

    def test_adoption_record_and_receipts_survive_restart(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'replay.sqlite'
            with database(path) as connection:
                initialize(connection)

                def call(operation, **payload):
                    return dispatch(connection, operation, {'roll': 'silver', 'job': 'review', **payload})

                call('register', **plan())
                call('ingest', tiles=sources())
                call('freeze')
                call('open-stage', x=0, y=0, stroke=7)
                call('nominate', ticket='prior', x=3, y=0)
                call('pulse', **pulse('photo-3', 60))
                call('ack', ticket='prior', pulse='photo-3')
                call('ingest', tiles=correction())
                record = call('adopt-map', adoption='corr-2')
                call('nominate', ticket='patch-5', x=5, y=0)
                call('pulse', **pulse('photo-5', 100))
                call('ack', ticket='patch-5', pulse='photo-5')
            with database(path) as connection:
                initialize(connection)
                again = dispatch(connection, 'adopt-map', {'job': 'review', 'adoption': 'corr-2'})
                photos = dispatch(connection, 'photos', {'job': 'review'})
            self.assertEqual(again, record)
            self.assertEqual([entry['receipt']['generation'] for entry in photos], [1, 2])
            self.assertEqual([entry['target']['x'] for entry in photos], [3, 5])
            self.assertEqual(photos[0]['receipt']['target']['contrast'], '4')

    def test_adoption_before_probe_advances_schedules_whole_row(self):
        self.correct()
        record = self.adopt()
        self.assertEqual([step['x'] for step in record['itinerary']], [1, 3, 5])
        self.assertEqual([step['cumulative'] for step in record['itinerary']], [1, 3, 5])
        self.assertTrue(all(step['leg'] == 0 for step in record['itinerary']))
        self.assertEqual(record['deferred'], [])
        for x in (1, 3, 5):
            self.take(x)
        state = self.op('motion-log')
        self.assertTrue(state['conserved'])
        self.assertEqual((state['travelled'], state['recorded_remaining']), (5, 2))

    def test_reversal_leg_appended_only_when_it_covers_all_behind(self):
        self.op('open-stage', job='wide', x=0, y=0, stroke=12)
        self.shoot('wide', 3, 'photo-3')
        self.correct()
        record = self.op('adopt-map', job='wide', adoption='corr-2')
        self.assertEqual([(step['x'], step['leg'], step['direction']) for step in record['itinerary']],
                         [(5, 0, 'east'), (1, 1, 'west')])
        self.assertEqual(record['itinerary'][1]['encoder'], 26)
        self.assertEqual(record['deferred'], [])
        self.shoot('wide', 5, 'leg-5')
        self.op('turn', job='wide', direction='west')
        self.shoot('wide', 1, 'leg-1')
        self.assertTrue(self.op('motion-log', job='wide')['conserved'])

    def test_opposite_side_deferred_wholesale_when_reversal_exceeds_stroke(self):
        self.take(3)
        self.correct()
        record = self.adopt()
        self.assertEqual([step['x'] for step in record['itinerary']], [5])
        self.assertEqual(record['deferred'],
                         [{'x': 1, 'reason': 'target is behind the approach direction'}])

    def test_round_with_targets_only_behind_still_schedules_a_shot(self):
        self.op('open-stage', job='wide', x=0, y=0, stroke=12)
        self.shoot('wide', 3, 'photo-3')
        self.shoot('wide', 5, 'photo-5')
        self.correct()
        record = self.op('adopt-map', job='wide', adoption='corr-2')
        self.assertEqual([(step['x'], step['leg'], step['direction'], step['cost'])
                          for step in record['itinerary']], [(1, 1, 'west', 4)])
        self.assertEqual(record['deferred'], [])
        self.op('turn', job='wide', direction='west')
        receipt = self.shoot('wide', 1, 'photo-1')
        self.assertEqual((receipt['head'], receipt['remaining']), (1, 3))

    def test_candidate_leaving_is_reported_without_scheduling(self):
        self.take(3)
        self.op('ingest', tiles=[tile(4, 0, 1, 1, [9], revision=2)])
        record = self.adopt('raise-4')
        self.assertEqual(record['entered'], [])
        self.assertEqual(record['left'], [{'x': 3, 'contrast': '4'}, {'x': 5, 'contrast': '9/2'}])
        self.assertEqual(record['itinerary'], [])
        self.assertEqual(record['deferred'], [])

    def test_exact_threshold_correction_enters_this_round(self):
        self.op('register', **plan('edge', 3, 1))
        self.op('ingest', roll='edge',
                tiles=[tile(0, 0, 3, 1, [0, 6, 0], valid=[True, True, False])])
        self.op('freeze', roll='edge')
        self.op('open-stage', roll='edge', job='edge-job', x=0, y=0, stroke=4)
        self.op('ingest', roll='edge', tiles=[tile(2, 0, 1, 1, [0], revision=2)])
        record = self.op('adopt-map', roll='edge', job='edge-job', adoption='zero-2')
        self.assertEqual(record['entered'], [{'x': 1, 'contrast': '3'}])
        self.assertEqual([step['x'] for step in record['itinerary']], [1])
        self.op('nominate', roll='edge', job='edge-job', ticket='edge-1', x=1, y=0)
        self.op('pulse', roll='edge', job='edge-job', **pulse('edge-p1', 20))
        receipt = self.op('ack', roll='edge', job='edge-job', ticket='edge-1', pulse='edge-p1')
        self.assertEqual(receipt['target']['contrast'], '3')

    def test_pending_nomination_from_superseded_map_is_rejected(self):
        self.op('nominate', ticket='stale', x=5, y=0)
        self.correct()
        self.adopt()
        self.op('pulse', **pulse('photo-5', 100))
        with self.assertRaisesRegex(InvalidOperation, 'earlier approach or map'):
            self.op('ack', ticket='stale', pulse='photo-5')
        self.assertEqual(self.op('stage')['head'], 0)
        self.op('nominate', ticket='fresh', x=5, y=0)
        self.op('ack', ticket='fresh', pulse='photo-5')
        self.assertEqual(self.op('stage')['head'], 5)

    def test_pending_nomination_survives_an_unchanged_adoption(self):
        self.op('nominate', ticket='keep', x=5, y=0)
        self.adopt('noop')
        self.op('pulse', **pulse('photo-5', 100))
        self.op('ack', ticket='keep', pulse='photo-5')
        self.assertEqual(self.op('stage')['head'], 5)

    def test_unknown_job_is_rejected(self):
        with self.assertRaisesRegex(InvalidOperation, 'not opened'):
            self.op('adopt-map', job='ghost', adoption='corr-2')


class TestAckPulseEvidence(StripCase):
    def setUp(self):
        super().setUp()
        self.setup_stage()
        self.op('nominate', ticket='patch-3', x=3, y=0)

    def failed_ack_leaves_no_trace(self, token):
        with self.assertRaisesRegex(InvalidOperation, 'pulse'):
            self.op('ack', ticket='patch-3', pulse=token)
        stage = self.op('stage')
        self.assertEqual((stage['head'], stage['remaining']), (0, 7))
        self.assertEqual(self.op('photos'), [])
        self.assertIsNone(self.op('ticket', ticket='patch-3')['receipt'])

    def test_wrong_direction_pulse_conflicts(self):
        self.op('pulse', **pulse('west-3', 66, 'west', 0))
        self.failed_ack_leaves_no_trace('west-3')

    def test_wrong_turn_pulse_conflicts(self):
        self.op('pulse', **pulse('next-turn', 60, 'east', 1))
        self.failed_ack_leaves_no_trace('next-turn')

    def test_off_by_one_encoder_conflicts(self):
        self.op('pulse', **pulse('shifted', 61))
        self.failed_ack_leaves_no_trace('shifted')

    def test_encoder_for_another_column_conflicts(self):
        self.op('pulse', **pulse('other-cell', 80))
        self.failed_ack_leaves_no_trace('other-cell')

    def test_failed_attempts_do_not_consume_ticket_or_pulses(self):
        self.op('pulse', **pulse('bad-west', 66, 'west', 0))
        self.op('pulse', **pulse('bad-turn', 60, 'east', 1))
        self.op('pulse', **pulse('bad-shift', 59))
        for token in ('bad-west', 'bad-turn', 'bad-shift'):
            with self.assertRaisesRegex(InvalidOperation, 'pulse'):
                self.op('ack', ticket='patch-3', pulse=token)
        self.op('pulse', **pulse('good', 60))
        receipt = self.op('ack', ticket='patch-3', pulse='good')
        self.assertEqual((receipt['head'], receipt['remaining']), (3, 4))
        self.assertEqual(self.op('ack', ticket='patch-3', pulse='good'), receipt)
        with self.assertRaisesRegex(InvalidOperation, 'cannot be replaced'):
            self.op('ack', ticket='patch-3', pulse='bad-shift')
        self.assertEqual(len(self.op('photos')), 1)


class TestAdoptInterfaces(unittest.TestCase):
    def prepare(self, path):
        with database(path) as connection:
            initialize(connection)
            dispatch(connection, 'register', plan())
            dispatch(connection, 'ingest', {'roll': 'silver', 'tiles': sources()})
            dispatch(connection, 'freeze', {'roll': 'silver'})
            dispatch(connection, 'open-stage', {'roll': 'silver', 'job': 'review',
                                                'x': 0, 'y': 0, 'stroke': 7})
            dispatch(connection, 'ingest', {'roll': 'silver', 'tiles': correction()})

    def test_http_post_matches_dispatcher_json(self):
        with TemporaryDirectory() as folder:
            path = str(Path(folder) / 'http.sqlite')
            self.prepare(path)
            httpd = server(path, '127.0.0.1', 0)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                port = httpd.server_address[1]
                body = json.dumps({'job': 'review', 'adoption': 'corr-2'}).encode()
                request = Request(f'http://127.0.0.1:{port}/v1/adopt-map', data=body,
                                  headers={'Content-Type': 'application/json'})
                with urlopen(request) as response:
                    record = json.loads(response.read())
                with urlopen(request) as response:
                    replayed = json.loads(response.read())
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join()
            with database(path) as connection:
                expected = dispatch(connection, 'adopt-map', {'job': 'review', 'adoption': 'corr-2'})
            self.assertEqual(record, expected)
            self.assertEqual(replayed, record)
            self.assertEqual([step['x'] for step in record['itinerary']], [1, 3, 5])

    def test_cli_round_trip(self):
        import contextlib
        import io

        with TemporaryDirectory() as folder:
            path = str(Path(folder) / 'cli.sqlite')
            request = Path(folder) / 'adopt.json'
            request.write_text(json.dumps({'job': 'review', 'adoption': 'corr-2'}))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['--db', path, 'demo']), 0)
                correction_file = Path(__file__).parent.parent / 'examples' / 'correction.json'
                self.assertEqual(main(['--db', path, 'ingest', str(correction_file)]), 0)
                first = io.StringIO()
                with contextlib.redirect_stdout(first):
                    self.assertEqual(main(['--db', path, 'adopt-map', str(request)]), 0)
                second = io.StringIO()
                with contextlib.redirect_stdout(second):
                    self.assertEqual(main(['--db', path, 'adopt-map', str(request)]), 0)
            record = json.loads(first.getvalue())
            self.assertEqual(json.loads(second.getvalue()), record)
            self.assertEqual((record['previous_generation'], record['generation']), (1, 2))
            self.assertEqual([step['x'] for step in record['itinerary']], [5])
