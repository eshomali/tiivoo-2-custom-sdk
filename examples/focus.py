"""Offline PNG by default. Use --tile for Studio or --live for a direct connection."""

import argparse
import asyncio
import math
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from tiivoo2 import fit
from tiivoo2.apps import publish, run


def render(remaining: float, total: float) -> Image.Image:
    """A one-glance countdown. This function has no I/O."""
    image = Image.new("RGB", (128, 128), "#09131b")
    pen = ImageDraw.Draw(image)
    accent = "#65e7bd" if remaining > 0 else "#ffce68"
    fraction = max(0, min(1, remaining / total))
    pen.ellipse((8, 8, 119, 119), fill="#13242e", outline="#253e4a", width=6)
    if fraction:
        pen.arc((8, 8, 119, 119), -90, round(360 * fraction) - 90, fill=accent, width=6)
    for i in range(12):
        rad = math.pi * i / 6
        pen.point(
            (round(64 + 46 * math.cos(rad)), round(64 + 46 * math.sin(rad))),
            fill=accent,
        )

    def label(y, text, size, color):
        pen.text(
            (64, y),
            text,
            font=ImageFont.load_default(size=size),
            anchor="mm",
            fill=color,
        )

    label(39, "FOCUS" if remaining > 0 else "BREAK", 11, accent)
    m, s = divmod(math.ceil(remaining), 60)
    label(64, f"{m:02}:{s:02}", 28, "#f4f9fd")
    for i in range(10):
        x = 36 + 6 * i
        pen.rectangle(
            (x, 87, x + 3, 90), fill=accent if i < round(10 * fraction) else "#304958"
        )
    return fit(image)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    outputs = parser.add_mutually_exclusive_group()
    outputs.add_argument("--tile", type=Path, help="Replace this PNG every second")
    outputs.add_argument(
        "--live", action="store_true", help="Stream directly to a speaker"
    )
    outputs.add_argument("--preview", type=Path, help="Save one example PNG")
    parser.add_argument("--seconds", type=int, default=1500)
    parser.add_argument("--address", help="Address from tiivoo2 scan for direct output")
    args = parser.parse_args()
    if not 1 <= args.seconds <= 5999:
        parser.error("Choose 1 to 5999 seconds")

    def draw(elapsed):
        return render(max(0, args.seconds - elapsed), args.seconds)

    if args.live:
        print("Starting direct display. Ctrl+C ends the timer.")
        print(
            asyncio.run(
                run(draw, address=args.address, fps=1, duration=args.seconds + 2)
            ),
            "acknowledged frames",
        )
    elif args.tile:
        start = time.monotonic()
        while True:
            elapsed = time.monotonic() - start
            publish(args.tile, draw(elapsed))
            if elapsed >= args.seconds:
                break
            time.sleep(min(1, args.seconds - elapsed))
    else:
        target = args.preview or Path("focus-preview.png")
        with target.open("xb") as out:
            draw(args.seconds * 0.32).save(out, format="PNG")
        print(target)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
