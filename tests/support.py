"""Transactional test harness using the public command dispatcher."""
import unittest
from contextlib import ExitStack

from stripfocus.console import dispatch, initialize
from stripfocus.scenario import correction, plan, pulse, sources
from stripfocus.storage import database


class StripCase(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.db = stack.enter_context(database(':memory:'))
        initialize(self.db)
        self.op('register', **plan())

    def op(self, operation, **payload):
        return dispatch(self.db, operation, {'roll': 'silver', 'job': 'review', **payload})

    def source(self):
        self.op('ingest', tiles=sources())

    def correct(self):
        self.op('ingest', tiles=correction())

    def setup_stage(self):
        self.source()
        self.op('freeze')
        return self.op('open-stage', x=0, y=0, stroke=7)

    def take(self, x, token=None):
        name = token or f'photo-{x}'
        stage = self.op('stage')
        self.op('nominate', ticket=name, x=x, y=0)
        east = stage['direction'] == 'east'
        self.op('pulse', **pulse(name, x * 20 + (0 if east else 6), stage['direction'], stage['turn']))
        return self.op('ack', ticket=name, pulse=name)
