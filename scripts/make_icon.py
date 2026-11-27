"""Make the kit's icon from the tour's wizard portrait: packaging/icon.ico (launcher, installer) and
app/static/icon.ico (the app window).

python scripts/make_icon.py

Renders the sizes Windows asks for in the browser the smoke test already uses, so no image library is
needed, and packs them as PNG entries into one .ico file.
"""

from __future__ import annotations

import base64
import struct
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "app" / "static" / "img" / "wizard.png"
TARGETS = (ROOT / "packaging" / "icon.ico", ROOT / "app" / "static" / "icon.ico")
SIZES = (256, 64, 48, 32, 16)
# The square around the staff's light and the wizard's face, in the 512x512 portrait.
CROP = (100, 40, 256)

RENDER = """
async ([src, crop, sizes]) => {
  const img = new Image();
  img.src = src;
  await img.decode();
  return sizes.map((size) => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = size;
    const ctx = canvas.getContext("2d");
    ctx.imageSmoothingEnabled = size < crop[2];
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(img, crop[0], crop[1], crop[2], crop[2], 0, 0, size, size);
    return canvas.toDataURL("image/png").split(",")[1];
  });
}
"""


def pack_ico(images: list[tuple[int, bytes]]) -> bytes:
    """An .ico holding PNG images (supported since Windows Vista): header, directory, then the data."""
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    directory, data = b"", b""
    for size, png in images:
        side = 0 if size >= 256 else size  # 0 means 256 in the directory entry
        directory += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    return header + directory + data


def main() -> int:
    src = "data:image/png;base64," + base64.b64encode(SOURCE.read_bytes()).decode("ascii")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        encoded: list[str] = page.evaluate(RENDER, [src, list(CROP), list(SIZES)])
        browser.close()
    images = [(size, base64.b64decode(png)) for size, png in zip(SIZES, encoded, strict=True)]
    icon = pack_ico(images)
    for target in TARGETS:
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(icon)
        print(f"wrote {target.relative_to(ROOT)} ({', '.join(str(s) for s in SIZES)} px)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
