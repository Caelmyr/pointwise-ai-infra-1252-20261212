"""Dispatch the same inspection operations from HTTP requests and terminal scripts."""
from .inspection import service as inspection
from .maps import service as maps
from .optics import service as optics
from .roll import service as roll
from .stage import service as stage
from .stencil import service as stencil
from .storage import InvalidOperation, session
from .tiles import service as tiles


def initialize(connection):
    connection.execute('PRAGMA journal_mode = WAL')
    with session(connection, True):
        for target in (roll, tiles, maps, stage, optics, inspection):
            target.install(connection)


def blocks(_connection, current, payload):
    return roll.block_plan(current, payload)


def raw_coverage(connection, current, payload):
    area = current.box(payload) if 'width' in payload else current.raster
    return tiles.source_coverage(connection, current, area)


def state(_connection, _current, carriage, _payload):
    return carriage.payload()


def reach(_connection, current, carriage, payload):
    return stage.reach(carriage, current, payload)


def rotate(connection, _current, carriage, payload):
    return stage.turn(connection, carriage, payload.get('direction')).payload()


def output(connection, _current, carriage, _payload):
    return inspection.applied(connection, carriage.name)


def listed(connection, current, carriage, _payload):
    return inspection.traffic(connection, current, carriage)


def ticket(connection, _current, carriage, payload):
    return inspection.read(connection, carriage, payload).payload()


def block_impact(_connection, current, payload):
    return roll.process_range(current, payload)


def forecast(_connection, current, carriage, payload):
    return stage.forecast(carriage, current, payload)


def nominal(_connection, current, carriage, payload):
    return optics.nominal_line(current, carriage, payload)


def guard(_connection, current, payload):
    return roll.guard_window(current, payload)


def near_stage(connection, current, carriage, _payload):
    return maps.frontier_diff(connection, current, carriage.generation, carriage.y, carriage.head)


def address(_connection, current, payload):
    return roll.grid_address(current, payload)


ROLL = {
    'block-address': (address, False), 'block-impact': (block_impact, False), 'intake-report': (tiles.intake_report, False),
    'block-plan': (blocks, False), 'ingest': (tiles.ingest, True), 'source': (tiles.history, False),
    'source-coverage': (raw_coverage, False), 'preview': (stencil.chart, False), 'trace': (stencil.trace, False),
    'line': (stencil.line_profile, False), 'freeze': (maps.freeze, True), 'map': (maps.retrieve, False),
    'maps': (maps.inventory, False), 'changes': (maps.changes, False), 'open-stage': (stage.open_stage, True),
    'map-proof': (maps.examine, False), 'map-diff': (maps.delta, False), 'seam': (stencil.seam_report, False),
    'stage-list': (stage.stage_list, False), 'guard': (guard, False), 'strip': (tiles.row_strip, False),
    'cut-check': (stencil.compare_cuts, False), 'map-footprint': (maps.footprint, False),
}
JOB = {
    'adopt-map': (inspection.adopt_map, True),
    'stage': (state, False), 'reach': (reach, False), 'turn': (rotate, True), 'pulse': (optics.capture, True),
    'align': (optics.diagnose, False), 'pulses': (optics.history, False), 'nominate': (inspection.nominate, True),
    'ticket': (ticket, False), 'ack': (inspection.acknowledge, True), 'photos': (output, False),
    'queue': (listed, False), 'forecast': (forecast, False), 'nominal': (nominal, False),
    'fiducial': (optics.fiducial, False), 'pulse-coverage': (optics.histogram, False),
    'work-order': (inspection.work_order, False), 'photo-proof': (inspection.reconcile, False),
    'motion-log': (inspection.motion_log, False), 'condition': (inspection.condition_report, False), 'near-stage': (near_stage, False),
    'pulse-residuals': (optics.residual_report, False),
}


def operations():
    return sorted({'register', *ROLL, *JOB})


def dispatch(connection, operation, payload):
    if not isinstance(payload, dict):
        raise InvalidOperation('request must contain a JSON object')
    if operation == 'register':
        with session(connection, True):
            return roll.register(connection, payload)
    handler = ROLL.get(operation) or JOB.get(operation)
    if handler is None:
        raise InvalidOperation('operation does not exist', 404)
    action, modifying = handler
    with session(connection, modifying):
        if operation in JOB:
            carriage = stage.fetch(connection, payload.get('job'))
            return action(connection, roll.get(connection, carriage.roll), carriage, payload)
        return action(connection, roll.get(connection, payload.get('roll')), payload)
