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
