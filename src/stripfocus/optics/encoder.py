"""Projects recorded encoder ticks into the cloth coordinate frame."""


def aligned_column(roll, exposure):
    corrected = exposure.encoder - (roll.backlash if exposure.direction == 'west' else 0)
    x, remainder = divmod(corrected, roll.pitch)
    if remainder or not 0 <= x < roll.raster.width:
        return None
    return x


def nominal_encoder(roll, x, direction):
    return x * roll.pitch + (roll.backlash if direction == 'west' else 0)


def alignment(roll, carriage, exposure):
    x = aligned_column(roll, exposure)
    problems = []
    if exposure.direction != carriage.direction:
        problems.append('approach-mismatch')
    if exposure.turn != carriage.turn:
        problems.append('turn-mismatch')
    if x is None:
        problems.append('off-raster')
    return {'column': x, 'expected_direction': carriage.direction, 'expected_turn': carriage.turn,
            'nominal_at_head': nominal_encoder(roll, carriage.head, carriage.direction),
            'problems': problems}


def pair_measurement(roll, east, west):
    """At one fiducial, evaluate a pair of opposite-direction calibration pulses."""
    delta = west.encoder - east.encoder
    raw_column = aligned_column(roll, east)
    valid = east.direction == 'east' and west.direction == 'west'
    valid = valid and raw_column is not None and aligned_column(roll, west) == raw_column
    return {'column': raw_column, 'configured_backlash': roll.backlash, 'measured_backlash': delta,
            'backlash_error': delta - roll.backlash, 'valid_pair': valid}


def sensor_error(roll, encoder, direction, target):
    expected = nominal_encoder(roll, target, direction)
    offset = encoder - expected
    nearest_step = (2 * abs(offset) + roll.pitch) // (2 * roll.pitch)
    correction = nearest_step if offset >= 0 else -nearest_step
    return {'nominal': expected, 'error': offset, 'closest_grid_offset': correction,
            'subgrid_residue': offset - correction * roll.pitch}
