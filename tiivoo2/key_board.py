"""Candidate Key REV1-1 switch model. No I/O, GPIO or ribbon assignments.

Names describe the component side with the sockets above the controls.
Use only for replay or with an independent source of isolated contact pairs.
"""

# These are the six logical controls defined by the Studio adapter protocol.
BUTTONS = {1: "left", 2: "right", 4: "up", 8: "down", 16: "select", 32: "back"}

# Proposed contact closures from adapter/CONTACTS.md. Common does not mean GND.
COMMON = "outer_bottom"
CANDIDATE_PAIRS = {
    1: (COMMON, "inner_middle"),
    2: (COMMON, "outer_middle"),
    4: (COMMON, "inner_top"),
    8: (COMMON, "inner_bottom"),
    16: (COMMON, "outer_top"),
    32: ("b_left", "b_right"),
}
INVALID = 0xFF


def contact_mask(closed_pairs):
    """Turn one full snapshot of switch closures into a Presses.sample mask.

    [] is a known release. A missing, malformed, unknown or ambiguous sample
    disarms the debouncer until a stable release. Never filter bad pairs out.
    """
    if not isinstance(closed_pairs, (tuple, list)):
        return INVALID
    if not closed_pairs:
        return 0
    if len(closed_pairs) != 1:
        return INVALID
    pair = closed_pairs[0]
    if not isinstance(pair, (tuple, list)) or len(pair) != 2:
        return INVALID
    a, b = pair
    if not isinstance(a, str) or not isinstance(b, str):
        return INVALID
    for mask, terminals in CANDIDATE_PAIRS.items():
        if (a, b) == terminals or (b, a) == terminals:
            return mask
    return INVALID
