from fractions import Fraction
import random

from stripfocus.scenario import pattern, plan, split, tile
from support import StripCase


class TestStencil(StripCase):
    def test_empty_mask_has_no_contrast_or_candidate(self):
        self.op('ingest', tiles=[tile(0,0,7,1,[10**12]*7,valid=[False]*7)])
        data = self.op('preview')
        self.assertEqual(data['candidate_count'], 0)
        self.assertTrue(all(pixel['weight'] == 0 and pixel['contrast'] is None for pixel in data['pixels']))

    def test_right_halo_valid_zero_changes_left_worker_candidate(self):
        self.source()
        before = self.op('trace', x=1, y=0)
        self.assertEqual((before['weight'], before['contrast'], before['candidate']), (6, '4/3', False))
        self.correct()
        after = self.op('trace', x=1, y=0)
        self.assertEqual((after['weight'], after['contrast'], after['candidate']), (8, '7/2', True))
        self.assertEqual(after['support'][-1]['revision'], 2)

    def test_single_normalization_after_both_axes(self):
        self.op('register', **plan('square', 3, 3))
        masked = [False, True, False, True, True, True, False, False, False]
        self.op('ingest', roll='square', tiles=[tile(0,0,3,3,[0,1,0,5,10,7,0,0,0],valid=masked)])
        score = self.op('trace', roll='square', x=1, y=1)
        self.assertEqual((score['weight'], score['weighted_sum'], score['contrast']), (10, 66, '17/5'))

    def test_ragged_2d_splits_agree_with_full_grid(self):
        self.op('register', **plan('grid', 7, 5))
        values, mask = pattern(7, 5)
        self.op('ingest', roll='grid', tiles=list(reversed(split(7, 5, values, mask, 3, 2))))
        whole = self.op('preview', roll='grid')
        self.assertEqual(whole, self.op('preview', roll='grid', block_width=1, block_height=2))
        self.assertEqual(self.op('cut-check', roll='grid', block_width=4, block_height=3)['different_centers'], [])

    def test_high_offset_does_not_erase_fractional_contrast(self):
        raw = 2**53 - 8
        self.op('ingest', tiles=[tile(0,0,3,1,[raw-2,raw+3,raw])])
        score = self.op('trace', x=1, y=0)
        self.assertEqual(score['contrast'], '2')
        self.assertFalse(score['candidate'])

    def test_cropped_preview_retains_neighbor_outside_requested_range(self):
        self.source()
        self.correct()
        cropped = self.op('preview', x=1, y=0, width=1, height=1)
        self.assertEqual(cropped['pixels'][0], self.op('preview')['pixels'][1])

    def test_seam_report_counts_each_side_once(self):
        self.source()
        self.correct()
        result = self.op('seam', split=2)['crossing_pixels']
        self.assertEqual([(p['x'],p['west_weight'],p['east_weight']) for p in result], [(1,6,2),(2,2,6)])

    def test_threshold_uses_exact_equality(self):
        self.op('ingest', tiles=[tile(0,0,3,1,[0,6,0])])
        score = self.op('trace', x=1, y=0)
        self.assertEqual(score['contrast'], '3')
        self.assertTrue(score['candidate'])

    def test_late_diagonal_sample_reaches_across_both_worker_boundaries(self):
        self.op('register', **plan('grid', 3, 3))
        base = [2, 1, 2, 1, 8, 1, 2, 1, 24]
        self.op('ingest', roll='grid', tiles=[
            tile(0, 0, 3, 3, base, valid=[True] * 8 + [False])])
        original = self.op('trace', roll='grid', x=1, y=1)
        self.op('ingest', roll='grid', tiles=[tile(2, 2, 1, 1, [24], revision=2)])
        restored = self.op('trace', roll='grid', x=1, y=1)
        self.assertEqual((original['weight'], original['contrast']), (15, '74/15'))
        self.assertEqual((restored['weight'], restored['contrast']), (16, '29/8'))
        self.assertEqual(self.op('cut-check', roll='grid', block_width=2,
                                 block_height=2)['different_centers'], [])

    def test_shuffled_revision_grid_matches_scalar_convolution(self):
        width, height = 7, 5
        self.op('register', **plan('oracle', width, height))
        values, initial_mask = pattern(width, height)
        chunks = split(width, height, values, initial_mask, 3, 4)
        revisions = {}
        for x, y, value, valid in [(0, 0, 0, True), (3, 3, 999, False),
                                    (2, 4, 0, True), (6, 1, 19, True)]:
            revisions[x, y] = value, valid
            chunks.append(tile(x, y, 1, 1, [value], revision=2, valid=[valid]))
        chunks.extend(chunks[-2:])
        random.Random(1746).shuffle(chunks)
        for chunk in chunks:
            self.op('ingest', roll='oracle', tiles=[chunk])
        chart = self.op('preview', roll='oracle', block_width=3, block_height=2)
        raster = {(x, y): revisions.get((x, y), (value, initial_mask[y * width + x]))
                  for y in range(height) for x, value in enumerate(values[y * width:(y + 1) * width])}
        matrix = ((1, 2, 1), (2, 4, 2), (1, 2, 1))
        for pixel in chart['pixels']:
            x, y = pixel['x'], pixel['y']
            total, weight, count = 0, 0, 0
            for row, coefficients in enumerate(matrix):
                for col, coefficient in enumerate(coefficients):
                    value, valid = raster.get((x + col - 1, y + row - 1), (0, False))
                    if valid:
                        total += coefficient * value
                        weight += coefficient
                        count += 1
            center, valid = raster[x, y]
            contrast = center - Fraction(total, weight) if valid else None
            message = f'column {x}, row {y}'
            self.assertEqual((total, weight, count),
                             (pixel['weighted_sum'], pixel['weight'], pixel['support_count']), message)
            self.assertEqual(str(contrast) if valid else None, pixel['contrast'], message)
            self.assertEqual(valid and contrast >= 3, pixel['candidate'], message)
