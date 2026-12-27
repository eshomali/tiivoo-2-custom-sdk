"""Six normally open contacts. Pure logic for CircuitPython and desktop replay."""

SETTLE_MS = 20
TICK_MASK = (1 << 29) - 1


class Presses:
    def __init__(self):
        self.raw = None
        self.since = 0
        self.ready = False  # A held switch at startup must first be released.
        self.seq = 0

    def sample(self, mask, now):
        if mask != self.raw:
            self.raw = mask
            self.since = now
            if mask not in (0, 1, 2, 4, 8, 16, 32):
                self.ready = False  # Ignore chords until a full release.
            return None
        if ((now - self.since) & TICK_MASK) < SETTLE_MS:
            return None
        if not mask:
            self.ready = True
            return None
        if not self.ready:
            return None
        self.ready = False
        self.seq = (self.seq + 1) & 255
        return bytes((0x54, 0x32, 1, self.seq, mask, 255 ^ mask))
