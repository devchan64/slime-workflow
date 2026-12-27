import unittest

from generators.animation.review_standing_anchors import centers_from_endpoints, rounded_points


class StandingContactTests(unittest.TestCase):
    def test_centers_round_half_up(self):
        points = [{'x': 2.5, 'y': 3.49}, {'x': 5.5, 'y': 6}]
        self.assertEqual(rounded_points(points), [{'x': 3, 'y': 3}, {'x': 6, 'y': 6}])

    def test_midpoints_use_saved_integer_endpoints_in_screen_order(self):
        points = [
            {'x': 1.1, 'y': 5}, {'x': 1.6, 'y': 6},
            {'x': 8, 'y': 7}, {'x': 10, 'y': 7},
        ]
        self.assertEqual(centers_from_endpoints(rounded_points(points)), [{'x': 2, 'y': 6}, {'x': 9, 'y': 7}])
