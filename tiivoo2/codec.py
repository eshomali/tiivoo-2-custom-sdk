"""Frame encoding and incremental notification parsing for temporary images."""

from struct import pack

import zstandard as zstd
from PIL import Image, ImageOps

SIZE = (128, 128)
NAME = "Divoom Tiivoo 2-Light"
SERVICE = "49535343-fe7d-4ae5-8fa9-9fafd205e455"
TX = "49535343-8841-43f4-a8d4-ecbe34729bb3"
RX = "49535343-1e4d-4bd9-ba61-23c647249616"
SOURCES = {0: "Bluetooth", 1: "FM radio", 2: "Line in", 3: "TF card", 7: "USB audio"}
MEDIA = bytes.fromhex("04 8b 55")
READY = MEDIA + b"\x00\x01"


def fit(image: Image.Image, *, colors: int = 16, background="#09131b") -> Image.Image:
    """Contain the source in 128 x 128, center and flatten alpha, then quantize."""
    if not 2 <= colors <= 256:
        raise ValueError("colors must be 2..256")
    image = ImageOps.contain(
        ImageOps.exif_transpose(image).convert("RGBA"), SIZE, Image.Resampling.LANCZOS
    )
    frame = Image.new("RGB", SIZE, background)
    frame.paste(image, ((128 - image.width) // 2, (128 - image.height) // 2), image)
    return frame.quantize(colors=colors, dither=Image.Dither.NONE).convert("RGB")


def _frame(body: bytes) -> bytes:
    if body not in (b"\x09", b"\x13") and not body.startswith(
        (b"\x8b\x00", b"\x8b\x01")
    ):
        raise ValueError("Command not used by the companion")
    data = pack("<HB", len(body) + 3, 0) + body
    return b"\xfe\xef\xaa\x55" + data + pack("<HB", sum(data) & 65535, 2)


def replies(buf: bytearray):
    """Each notification may contain a partial reply or several replies."""
    pos = 0
    partial = None
    while True:
        start = buf.find(1, pos)
        if start < 0:
            del buf[: partial if partial is not None else len(buf)]
            return
        pos = start + 1
        if len(buf) - start < 3:
            if partial is None:
                partial = start
            continue
        n = int.from_bytes(buf[start + 1 : start + 3], "little") + 4
        if not 7 <= n <= 4096:
            continue
        if len(buf) - start < n:
            # An earlier broken reply can contain a spurious 0x01. Keep the
            # first partial candidate but allow a later complete reply to win.
            if partial is None:
                partial = start
            continue
        msg = buf[start : start + n]
        if msg[-1] != 2 or sum(msg[1:-3]) & 65535 != int.from_bytes(
            msg[-3:-1], "little"
        ):
            continue
        del buf[: start + n]
        pos = 0
        partial = None
        yield bytes(msg[3:-3])


def encode(image: Image.Image) -> bytes:
    if image.size != (128, 128):
        raise ValueError("Expected a 128 by 128 image")
    params = zstd.ZstdCompressionParameters.from_level(
        20, window_log=17, write_content_size=True
    )
    data = zstd.ZstdCompressor(compression_params=params).compress(
        image.convert("RGB").tobytes()
    )
    return pack(">BBHBBI", 0x25, 1, 1000, 8, 8, len(data)) + data
