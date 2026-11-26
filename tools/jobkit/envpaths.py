"""Find the programs the kit needs, including where Windows installers put them off PATH."""

from __future__ import annotations

import glob
import os
import shutil
from pathlib import Path

LOCAL = Path(os.environ.get("LOCALAPPDATA", ""))
PROGRAM_FILES = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))

CANDIDATES = {
    "bun": [
        str(Path.home() / ".bun" / "bin" / "bun.exe"),
        str(LOCAL / "Microsoft" / "WinGet" / "Packages" / "Oven-sh.Bun_*" / "bun-windows-x64" / "bun.exe"),
        str(LOCAL / "Microsoft" / "WinGet" / "Links" / "bun.exe"),
    ],
    "lualatex": [
        str(LOCAL / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64" / "lualatex.exe"),
        str(PROGRAM_FILES / "MiKTeX" / "miktex" / "bin" / "x64" / "lualatex.exe"),
        r"C:\texlive\*\bin\windows\lualatex.exe",
    ],
    "xelatex": [
        str(LOCAL / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64" / "xelatex.exe"),
        str(PROGRAM_FILES / "MiKTeX" / "miktex" / "bin" / "x64" / "xelatex.exe"),
        r"C:\texlive\*\bin\windows\xelatex.exe",
    ],
    "claude": [
        str(Path(os.environ.get("APPDATA", "")) / "npm" / "claude.cmd"),
        str(Path.home() / ".local" / "bin" / "claude.exe"),
        str(LOCAL / "Programs" / "claude" / "claude.exe"),
    ],
    "git": [str(PROGRAM_FILES / "Git" / "cmd" / "git.exe")],
}


def find(name: str) -> str | None:
    hit = shutil.which(name)
    if hit:
        return hit
    for pattern in CANDIDATES.get(name, []):
        matches = sorted(glob.glob(pattern))
        if matches:
            return matches[-1]
    return None
