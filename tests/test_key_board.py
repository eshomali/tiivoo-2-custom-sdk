"""Exercise all proposed switch closures independently of USB and Bluetooth."""

import unittest
from itertools import combinations_with_replacement

from tiivoo2.key_board import BUTTONS, INVALID, contact_mask


class ContactMap(unittest.TestCase):
    def test_every_pair_and_polarity(self):
        expected = {
            frozenset(("outer_bottom", "inner_top")): "up",
            frozenset(("outer_bottom", "inner_middle")): "left",
            frozenset(("outer_bottom", "inner_bottom")): "down",
            frozenset(("outer_bottom", "outer_top")): "select",
            frozenset(("outer_bottom", "outer_middle")): "right",
            frozenset(("b_left", "b_right")): "back",
        }
        pads = set().union(*expected)
        for a, b in combinations_with_replacement(pads, 2):
            with self.subTest(a=a, b=b):
                mask = contact_mask([(a, b)])
                self.assertEqual(mask, contact_mask([[b, a]]))
                action = expected.get(frozenset((a, b)))
                if action is None:
                    self.assertEqual(mask, INVALID)
                else:
                    self.assertEqual(BUTTONS[mask], action)

    def test_only_empty_snapshots_release(self):
        back = ("b_left", "b_right")
        self.assertEqual(contact_mask([]), 0)
        self.assertEqual(contact_mask(()), 0)
        for sample in (
            None,
            {},
            "",
            False,
            [None],
            [()],
            ["ab"],
            back,
            [("unknown", "b_left")],
            [("b_right", [])],
            [("b_right",)],
            [back, back],
            [back, ("outer_bottom", "outer_top")],
            [back, None],
        ):
            with self.subTest(sample=sample):
                self.assertEqual(contact_mask(sample), INVALID)
