"""Read a single explicit local PNG. No module imports or code from the producer."""

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from tiivoo2 import SIZE


class Tile:
    def __init__(self, path):
        self.path = Path(path)
        self.waiting = Image.new("RGB", SIZE, "#101f26")
        draw = ImageDraw.Draw(self.waiting)
        draw.rounded_rectangle((16, 16, 112, 76), 8, fill="#203744")
        draw.rectangle((38, 30, 90, 62), outline="#66e7bc", width=3)
        draw.line((48, 52, 62, 40, 72, 49, 80, 44), fill="#66e7bc", width=2)
        draw.text((64, 94), "Waiting for PNG", fill="white", anchor="mm")
        self.stamp = None
        self.frame = self.waiting

    def current(self):
        try:
            stat = self.path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
            if stamp == self.stamp:
                return self.frame
            if stat.st_size > 128 * 1024:
                raise ValueError("Frame too large")
            with self.path.open("rb") as src:
                data = src.read(128 * 1024 + 1)
            with Image.open(BytesIO(data), formats=["PNG"]) as image:
                if len(data) > 128 * 1024 or image.size != SIZE or image.is_animated:
                    raise ValueError("Expected a single 128 x 128 frame")
                self.frame = image.convert("RGB")
            self.stamp = stamp
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            self.frame = self.waiting
            self.stamp = None
        return self.frame
