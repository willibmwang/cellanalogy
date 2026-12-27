"""Synthetic checks for matching the same human receiver across animal givers."""

from dataclasses import replace
import unittest

from tools.mts_minjun_cortex import CortexPair, match_cortex_pairs
from tools.mts_minjun_review import contrast_audit, unmatched_reason


def synthetic_pairs():
    pairs = []
    for receiver_number in range(3):
        row_start = 100 * receiver_number
        human_rows = tuple(range(row_start, row_start + 36))
        for giver in ("mtg_marmoset", "mtg_rhesus"):
            pairs.append(
                CortexPair(
                    giver=giver,
                    giver_donor=f"{giver}-toy-{receiver_number}",
                    receiver_donor=f"human-toy-{receiver_number}",
                    anchors=("anchor-a", "anchor-b", "anchor-c"),
                    targets=("x", "y"),
                    b_rows=human_rows[:3],
                    d_rows=(human_rows[20:28], human_rows[28:36]),
                    receiver_features=("gene-a", "gene-b"),
                    requests=(f"{giver}-{receiver_number}-x", f"{giver}-{receiver_number}-y"),
                )
            )
    return pairs


class CortexMatchingTests(unittest.TestCase):
    def test_same_human_rows_support_three_matched_receivers(self):
        pairs = synthetic_pairs()
        matches = match_cortex_pairs(pairs)

        self.assertEqual(len(matches), 3)
        self.assertEqual(
            {marmoset.receiver_donor for marmoset, _ in matches},
            {f"human-toy-{i}" for i in range(3)},
        )
        self.assertEqual(len({request for match in matches for pair in match
                              for request in pair.requests}), 12)
        for marmoset, rhesus in matches:
            self.assertEqual(marmoset.giver, "mtg_marmoset")
            self.assertEqual(rhesus.giver, "mtg_rhesus")
            self.assertEqual(marmoset.receiver_donor, rhesus.receiver_donor)
            self.assertEqual(marmoset.b_rows, rhesus.b_rows)
        self.assertEqual(match_cortex_pairs(reversed(pairs)), matches)

    def test_changing_one_b_row_breaks_match_and_drops_template(self):
        pairs = synthetic_pairs()
        rhesus = pairs[-1]
        pairs[-1] = replace(rhesus, b_rows=(*rhesus.b_rows[:-1], 203))

        provisional_matches = match_cortex_pairs(pairs, minimum_donors=1)
        self.assertEqual(
            {marmoset.receiver_donor for marmoset, _ in provisional_matches},
            {"human-toy-0", "human-toy-1"},
        )
        self.assertEqual(match_cortex_pairs(pairs), [])

    def test_reordered_receiver_features_break_match(self):
        pairs = synthetic_pairs()
        rhesus = pairs[-1]
        pairs[-1] = replace(
            rhesus, receiver_features=tuple(reversed(rhesus.receiver_features))
        )

        provisional = match_cortex_pairs(pairs, minimum_donors=1)
        self.assertEqual(
            [left.receiver_donor for left, _ in provisional],
            ["human-toy-0", "human-toy-1"],
        )
        self.assertEqual(match_cortex_pairs(pairs), [])

    def test_swapped_target_order_breaks_match(self):
        pairs = synthetic_pairs()
        rhesus = pairs[-1]
        x, y = rhesus.targets
        dx, dy = rhesus.d_rows
        first, second = rhesus.requests
        pairs[-1] = replace(
            rhesus, targets=(y, x), d_rows=(dy, dx), requests=(second, first)
        )

        provisional = match_cortex_pairs(pairs, minimum_donors=1)
        self.assertEqual(
            [left.receiver_donor for left, _ in provisional],
            ["human-toy-0", "human-toy-1"],
        )
        self.assertEqual(match_cortex_pairs(pairs), [])

    def test_duplicate_receiver_key_is_rejected(self):
        pairs = synthetic_pairs()
        original = pairs[-1]
        duplicate = replace(original, requests=("duplicate-x", "duplicate-y"))

        with self.assertRaisesRegex(ValueError, "Ambiguous receiver match"):
            match_cortex_pairs([*pairs, duplicate])

    def test_repeated_giver_donor_does_not_count_as_two_donors(self):
        pairs = synthetic_pairs()
        second_rhesus, third_rhesus = pairs[3], pairs[5]
        # The matcher receives donor identities after alias resolution.
        pairs[5] = replace(third_rhesus, giver_donor=second_rhesus.giver_donor)

        self.assertEqual(len(match_cortex_pairs(pairs, minimum_donors=1)), 3)
        self.assertEqual(match_cortex_pairs(pairs), [])

    def test_order_of_d_rows_within_target_does_not_break_match(self):
        pairs = synthetic_pairs()
        rhesus = pairs[-1]
        dx, dy = rhesus.d_rows
        pairs[-1] = replace(
            rhesus, d_rows=(tuple(reversed(dx)), tuple(reversed(dy)))
        )

        self.assertEqual(len(match_cortex_pairs(pairs)), 3)


    def test_audit_distinguishes_unmatched_pairs_from_donor_floor(self):
        pairs = synthetic_pairs()
        rhesus = pairs[-1]
        pairs[-1] = replace(rhesus, b_rows=(*rhesus.b_rows[:-1], 203))
        provisional = match_cortex_pairs(pairs, minimum_donors=1)
        retained = match_cortex_pairs(pairs)
        audit = contrast_audit(pairs, [], provisional, retained)
        row = next(row for row in audit if row["targets"] == ("x", "y"))

        self.assertEqual(row["marmoset_pairs"] + row["rhesus_pairs"], 6)
        self.assertEqual(row["unmatched_reasons"], {"human_b_rows": 2})
        self.assertEqual(row["exact_comparisons"], 2)
        self.assertEqual(row["donor_floor_excluded_comparisons"], 2)
        self.assertEqual(row["donor_floor_excluded_templates"], 1)
        self.assertEqual(row["retained_comparisons"], 0)

    def test_audit_reports_spare_exclusion_and_templates_without_donor_ids(self):
        pairs = synthetic_pairs()
        excluded = replace(pairs[0], targets=("x", "z"))
        matches = match_cortex_pairs(pairs)
        audit = contrast_audit(pairs, [excluded], matches, matches)
        row = next(row for row in audit if row["targets"] == ("x", "y"))
        spare_row = next(row for row in audit if row["targets"] == ("x", "z"))

        self.assertEqual(row["retained_comparisons"], 3)
        (template,) = row["retained_templates"]
        self.assertEqual(template["anchors"], ("anchor-a", "anchor-b", "anchor-c"))
        self.assertEqual(template["human_donors"], 3)
        self.assertEqual(template["marmoset_donors"], 3)
        self.assertEqual(template["rhesus_donors"], 3)
        self.assertNotIn("human-toy-", repr(audit))
        self.assertEqual(spare_row["spare_excluded_pairs"], 1)
        self.assertEqual(spare_row["unmatched_source_pairs"], 0)

    def test_reason_uses_first_check_that_exhausts_all_counterparts(self):
        left, right = synthetic_pairs()[:2]
        wrong_order = replace(right, targets=("y", "x"), b_rows=(99,))
        different_d = replace(right, d_rows=((99,), right.d_rows[1]))
        wrong_receiver = replace(right, receiver_donor="someone-else")

        self.assertEqual(unmatched_reason(left, []), "no_eligible_opposite_pair_for_contrast")
        self.assertEqual(unmatched_reason(left, [wrong_order]), "ordered_targets")
        self.assertEqual(unmatched_reason(left, [wrong_order, different_d, wrong_receiver]),
                         "human_d_sets")
        with self.assertRaisesRegex(ValueError, "exact match"):
            unmatched_reason(left, [right])
