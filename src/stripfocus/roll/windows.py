"""Partition a raster into disjoint cores with overlapping read-only halos."""
from .contracts import Box


def partition(bounds, width, height):
    for top in range(bounds.y, bounds.bottom, height):
        for left in range(bounds.x, bounds.right, width):
            yield Box(left, top, min(width, bounds.right - left), min(height, bounds.bottom - top))


def plan(bounds, width, height):
    blocks = []
    for core in partition(bounds, width, height):
        apron = core.halo(1).clipped(bounds)
        blocks.append({'core': core.payload(), 'apron': apron.payload(),
                       'apron_cells': apron.width * apron.height - core.width * core.height})
    return blocks


def affected_cores(changed, bounds, scheduled):
    """Associate an acquired range with compute blocks whose halo sees it."""
    relevant = []
    for index, core in enumerate(scheduled):
        overlap = core.halo(1).clipped(bounds).clipped(changed)
        if overlap is not None:
            candidate_window = changed.halo(1).clipped(core)
            relevant.append({'index': index, 'core': core.payload(), 'sample_overlap': overlap.payload(),
                             'affected_centers': candidate_window.payload()})
    return relevant


def alignment_window(bounds, cell, guard):
    center = Box(cell.x, cell.y, 1, 1)
    requested = center.halo(guard)
    real = requested.clipped(bounds)
    return {'center': cell.payload(), 'requested': requested.payload(), 'visible': real.payload(),
            'clipped_cells': requested.width * requested.height - real.width * real.height}
