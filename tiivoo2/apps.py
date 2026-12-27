"""Helpers for apps that draw with Pillow or submit a frame to Studio."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic, sleep

from PIL import Image

from .codec import SIZE
from .display import connect


def publish(path: str | Path, image: Image.Image) -> None:
    """Atomically replace a local Studio tile PNG. No Bluetooth or account access."""
    target = Path(path)
    if target.suffix.lower() != ".png" or image.size != SIZE:
        raise ValueError("A tile needs a .png destination and a 128 x 128 image")
    with NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False) as f:
        temp = Path(f.name)
    try:
        image.convert("RGB").save(temp, format="PNG")
        # Windows may briefly hold the destination open while Studio reads it.
        for attempt in range(5):
            try:
                temp.replace(target)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                sleep(0.01)
    finally:
        temp.unlink(missing_ok=True)


async def run(
    draw: Callable[[float], Image.Image],
    *,
    fps: float = 4,
    duration: float | None = None,
    address: str | None = None,
) -> int:
    """Call draw(elapsed_seconds), awaiting each display reply before drawing again.

    The first frame is immediate. Slow transfers skip missed ticks. Return the
    count of acknowledged frames. SourcePaused or a lost link stops the app.
    """
    if not 0.1 <= fps <= 10 or (
        duration is not None and (not isfinite(duration) or duration <= 0)
    ):
        raise ValueError("Choose 0.1..10 fps and a positive duration")
    async with connect(address) as device:
        start = monotonic()
        count = 0
        while duration is None or monotonic() - start < duration:
            now = monotonic()
            await device.show(draw(now - start))
            count += 1
            deadline = now + 1 / fps
            if duration is not None:
                deadline = min(deadline, start + duration)
            await asyncio.sleep(max(0, deadline - monotonic()))
        return count
