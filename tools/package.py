"""Prepare Windows and Pico downloads after the native builds. No network access."""

import hashlib
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
UV_SHA256 = "bf2aa77b0798ddc74520593c4a89f37deca603761eec08a792587a934f42ecb3"


def main():
    wheel = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(wheel).hexdigest() != UV_SHA256:
        raise SystemExit("Expected the pinned Windows x64 uv 0.14.0 wheel")
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    with ZipFile(
        out / "Tiivoo-Studio-Windows-x64.zip", "w", compression=ZIP_DEFLATED
    ) as z:

        def add(path, name=None):
            z.write(ROOT / path, "Tiivoo Studio/" + str(name or path))

        add(".work/Tiivoo Studio.exe", "Tiivoo Studio.exe")
        add(".work/ui-build/tiivoo_ui.dll")
        for name in [
            "requirements-studio.txt",
            "LICENSE",
            "run_studio.py",
            "studio/studio.ico",
            "docs/STUDIO.md",
            "docs/studio.png",
            "adapter/README.md",
            "adapter/Tiivoo-2-switch-check.pdf",
            "tools/Launcher.cs",
            "studio/ui.h",
            "studio/ui.c",
        ]:
            add(name)
        for folder in ["tiivoo2", "studio", "examples", "adapter/pico"]:
            for path in sorted((ROOT / folder).glob("*.py")):
                add(path.relative_to(ROOT))
        with ZipFile(BytesIO(wheel)) as uv:
            for path, name in [
                ("data/scripts/uv.exe", "uv.exe"),
                ("dist-info/licenses/LICENSE-MIT", "LICENSE-uv.txt"),
            ]:
                z.writestr("Tiivoo Studio/tools/" + name, uv.read("uv-0.14.0." + path))
    with ZipFile(out / "Pico-controls.zip", "w", compression=ZIP_DEFLATED) as z:
        for name in ("presses.py", "boot.py", "code.py"):
            z.write(ROOT / "adapter/pico" / name, name)


if __name__ == "__main__":
    main()
