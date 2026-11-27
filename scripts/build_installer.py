"""Build the Windows installer: build/JobSearchKit-Setup-<version>.exe.

python scripts/build_installer.py                  version from the latest git tag (or 0.0.0-dev)
python scripts/build_installer.py --version 1.2.0

The payload is exactly what git would ship (tracked files plus new files that are not ignored), copied
from the working tree, so a build on a release tag ships that tag. It needs Windows: the launcher is
compiled with the C# compiler that ships with Windows, and the installer with Inno Setup 6 (ISCC.exe).
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
PAYLOAD = BUILD / "payload"
LAUNCHER = "Job Search Kit.exe"

# Files the user's own setup edits in place (/setup and the profile build write her details into them,
# the Settings page switches job sites in SKILL.md). An upgrade must not overwrite them and an uninstall
# must not delete them.
PERSONALISED = (
    "CLAUDE.md",
    ".claude/skills/job-application-assistant/*.md",
    ".claude/skills/job-scraper/search-queries.md",
    "cv/main_example.tex",
    "cover_letters/cover_example.tex",
    ".agents/skills/*/SKILL.md",
)

# Never in a payload: personal data, run output and local-only files. Allowed exceptions follow.
FORBIDDEN = ("profile/*", "documents/*", "runs/*", "artifacts/*", "build/*", ".claude/launch.json", ".env")
FORBIDDEN_EXCEPT = ("profile/README.md", "documents/README.md", "documents/*/.gitkeep", "documents/.gitkeep")


def _matches(path: str, patterns: tuple[str, ...]) -> bool:
    # fnmatch's * also crosses "/", so "documents/*" covers the whole folder.
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)


def shipped_files(root: Path = ROOT) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],  # noqa: S607 - git on PATH
        cwd=root,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    return sorted(p for p in out.split("\0") if p and (root / p).is_file())


def forbidden(paths: list[str]) -> list[str]:
    return [p for p in paths if _matches(p, FORBIDDEN) and not _matches(p, FORBIDDEN_EXCEPT)]


def is_personalised(path: str) -> bool:
    return _matches(path, PERSONALISED)


def _iss(text: str) -> str:
    """Inno Setup reads {...} as a constant, so literal braces are doubled."""
    return text.replace("{", "{{")


def files_section(paths: list[str]) -> str:
    """The [Files] entries for the payload, one per file. Sources are relative to packaging/ (the .iss)."""
    lines = []
    for path in paths:
        posix = PurePosixPath(path)
        source = "..\\build\\payload\\" + str(posix).replace("/", "\\")
        dest = "{app}" + ("\\" + str(posix.parent).replace("/", "\\") if str(posix.parent) != "." else "")
        flags = "ignoreversion"
        if is_personalised(path):
            flags += " onlyifdoesntexist uninsneveruninstall"
        lines.append(f'Source: "{_iss(source)}"; DestDir: "{dest}"; Flags: {flags}')
    return "\n".join(lines) + "\n"


def default_version() -> str:
    result = subprocess.run(
        ["git", "describe", "--tags", "--abbrev=0"],  # noqa: S607 - git on PATH
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    tag = result.stdout.strip()
    return tag.removeprefix("v") if result.returncode == 0 and tag else "0.0.0-dev"


def find_iscc() -> Path:
    candidates = [os.environ.get("ISCC", "")]
    for base in (
        os.environ.get("LOCALAPPDATA", ""),
        os.environ.get("PROGRAMFILES(X86)", ""),
        os.environ.get("PROGRAMFILES", ""),
    ):
        if base:
            candidates.append(str(Path(base) / "Programs" / "Inno Setup 6" / "ISCC.exe"))
            candidates.append(str(Path(base) / "Inno Setup 6" / "ISCC.exe"))
    candidates.append(shutil.which("iscc") or "")
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    raise SystemExit("Inno Setup 6 (ISCC.exe) was not found. Install it, or set ISCC to its path.")


def csc() -> Path:
    path = (
        Path(os.environ.get("WINDIR", r"C:\Windows"))
        / "Microsoft.NET"
        / "Framework64"
        / "v4.0.30319"
        / "csc.exe"
    )
    if not path.is_file():
        raise SystemExit(f"The C# compiler that ships with Windows was not found at {path}.")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--version", default="")
    args = parser.parse_args(argv)
    version = args.version or default_version()

    paths = shipped_files()
    leaks = forbidden(paths)
    if leaks:
        print("Refusing to build: these files must never ship:\n  " + "\n  ".join(leaks))
        return 1

    if PAYLOAD.exists():
        shutil.rmtree(PAYLOAD)
    for path in paths:
        target = PAYLOAD / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / path, target)

    subprocess.run(
        [
            str(csc()),
            "/nologo",
            "/target:winexe",
            "/optimize+",
            f"/win32icon:{ROOT / 'packaging' / 'icon.ico'}",
            "/r:System.Windows.Forms.dll",
            f"/out:{PAYLOAD / LAUNCHER}",
            str(ROOT / "packaging" / "launcher" / "JobSearchKit.cs"),
        ],
        check=True,
    )
    # The installed app reads its version here, to tell the user when a newer one is out.
    (PAYLOAD / "VERSION").write_text(version + "\n", encoding="utf-8")
    shipped = [*paths, LAUNCHER, "VERSION"]
    (BUILD / "files.iss").write_text(files_section(shipped), encoding="utf-8")

    try:
        subprocess.run(
            [str(find_iscc()), "/Q", f"/DAppVersion={version}", str(ROOT / "packaging" / "JobSearchKit.iss")],
            check=True,
        )
    finally:
        # The staged copy includes the kit's .gitignore files, which tools/security_guards.py would
        # then read as extra, unreviewed ignore rules.
        shutil.rmtree(PAYLOAD)
    setup = BUILD / f"JobSearchKit-Setup-{version}.exe"
    personalised = sum(1 for p in shipped if is_personalised(p))
    print(f"built {setup.relative_to(ROOT)}: {len(shipped)} files, {personalised} kept on upgrade")
    return 0


if __name__ == "__main__":
    sys.exit(main())
