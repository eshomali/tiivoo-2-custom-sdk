"""Preview locally by default. Only show initiates a display transfer."""

import argparse
import asyncio
import sys
from pathlib import Path

from bleak.exc import BleakError
from PIL import Image

from . import DisplayError, __version__, connect, discover, encode, fit


async def run(args):
    if args.command == "scan":
        devices = await discover()
        for d in devices:
            print(d.address, d.name or "Tiivoo-2")
        if not devices:
            raise DisplayError("No Tiivoo-2 found")
        return
    if args.command in {"preview", "show"}:
        with Image.open(args.image) as source:
            image = fit(source, colors=args.colors)
        if args.command == "preview":
            size = len(encode(image))
            with args.output.open("xb") as output:
                image.save(output, format="PNG")
            print(f"{args.output} | 128 x 128 | {size} encoded bytes")
            return
    async with connect(args.address) as device:
        if args.command == "status":
            state = await device.status(volume=True)
            print(
                f"{state.name} | volume {state.volume} | display {'ready' if state.writable else 'paused'}"
            )
        else:
            receipt = await device.show(image)
            print(
                f"Screen reply | {receipt.size} bytes | {receipt.chunks} chunks | {receipt.resends} resends"
            )


def main():
    parser = argparse.ArgumentParser(prog="tiivoo2", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    cmds = parser.add_subparsers(dest="command", required=True)
    for name, help_text in [
        ("preview", "Fit a PNG or photo locally without Bluetooth"),
        ("scan", "List matching nearby devices"),
        ("status", "Read source and volume"),
        ("show", "Send one temporary image to the speaker"),
    ]:
        cmd = cmds.add_parser(name, help=help_text)
        if name in ("status", "show"):
            cmd.add_argument("--address", help="Exact address returned by scan")
        if name in ("show", "preview"):
            cmd.add_argument("image", type=Path)
            cmd.add_argument("--colors", type=int, default=16)
        if name == "preview":
            cmd.add_argument("output", type=Path, help="New output PNG path")
    try:
        asyncio.run(run(parser.parse_args()))
    except TimeoutError:
        sys.exit("No device reply in time. Check the connection and retry.")
    except (DisplayError, BleakError, OSError, ValueError) as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
