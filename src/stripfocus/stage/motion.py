"""Evaluate physical reach without spending motor stroke on reservations."""
from ..storage import InvalidOperation


def movement(carriage, x):
    amount = x - carriage.head
    if (amount < 0 and carriage.direction == 'east') or (amount > 0 and carriage.direction == 'west'):
        raise InvalidOperation('target is behind the approach direction', 409)
    cost = abs(amount)
    if cost > carriage.remaining:
        raise InvalidOperation('remaining motor stroke cannot reach the target', 409)
    return cost


def envelope(carriage, width):
    if carriage.direction == 'east':
        first, last = carriage.head, carriage.head + carriage.remaining
    else:
        first, last = carriage.head - carriage.remaining, carriage.head
    return {'start': max(0, first), 'stop': min(width, last + 1)}


def estimate(carriage, columns):
    result = []
    previous = carriage.head
    remaining = carriage.remaining
    for column in columns:
        signed = column - previous
        direction = 'west' if signed < 0 else 'east' if signed > 0 else carriage.direction
        remaining -= abs(signed)
        result.append({'x': column, 'cost': abs(signed), 'direction': direction,
                       'remaining': remaining, 'within_stroke': remaining >= 0})
        previous = column
    return result


def compare_orders(carriage, columns):
    """Diagnose both monotone paths for an unordered set of proposed cells."""
    choices = []
    for label, order in [('increasing', sorted(set(columns))), ('decreasing', sorted(set(columns), reverse=True))]:
        measures = estimate(carriage, order)
        total = sum(item['cost'] for item in measures)
        choices.append({'order': label, 'columns': order, 'stroke': total,
                        'fits': total <= carriage.remaining, 'steps': measures})
    return sorted(choices, key=lambda item: (item['stroke'], item['order']))


def plan_round(carriage, columns):
    """Schedule one round from the actual head, direction, and remaining stroke.

    The approach side is visited in approach order. The opposite side is
    appended as a single reversal leg only when it can be covered completely;
    the reversal starts counting from the pivot cell. Otherwise the whole
    opposite side is deferred to a later round.
    """
    ahead = 1 if carriage.direction == 'east' else -1
    reverse = 'west' if carriage.direction == 'east' else 'east'
    forward, behind, deferred = [], [], []
    for x in sorted(set(columns)):
        distance = abs(x - carriage.head)
        if distance > carriage.remaining:
            deferred.append({'x': x, 'reason': 'remaining motor stroke cannot reach the target'})
        elif (x - carriage.head) * ahead >= 0:
            forward.append(x)
        else:
            behind.append(x)
    forward.sort(key=lambda column: abs(column - carriage.head))
    behind.sort(key=lambda column: abs(column - carriage.head))
    steps = []
    spent = 0
    pivot = carriage.head
    for x in forward:
        segment = abs(x - pivot)
        spent += segment
        steps.append({'x': x, 'leg': 0, 'direction': carriage.direction,
                      'cost': segment, 'cumulative': spent})
        pivot = x
    if behind:
        if spent + abs(pivot - behind[-1]) <= carriage.remaining:
            for x in behind:
                segment = abs(x - pivot)
                spent += segment
                steps.append({'x': x, 'leg': 1, 'direction': reverse,
                              'cost': segment, 'cumulative': spent})
                pivot = x
        else:
            deferred.extend({'x': x, 'reason': 'target is behind the approach direction'}
                            for x in behind)
    deferred.sort(key=lambda item: item['x'])
    return steps, deferred


def consumption(origin, positions):
    history = []
    head = origin
    total = 0
    for position in positions:
        distance = abs(position - head)
        total += distance
        history.append({'previous': head, 'column': position, 'distance': distance, 'cumulative': total})
        head = position
    return total, head, history


def breakdown(carriage, columns):
    points = sorted(set(columns))
    if not points:
        return {'west': [], 'at_head': [], 'east': []}
    result = {'west': [], 'at_head': [], 'east': []}
    for point in points:
        distance = abs(point - carriage.head)
        side = 'west' if point < carriage.head else 'east' if point > carriage.head else 'at_head'
        result[side].append({'x': point, 'distance': distance, 'fits': distance <= carriage.remaining})
    result['west'].reverse()
    return result
