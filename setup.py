#!/usr/bin/env python3
"""Sets up my_imgui_sdl3_vulkan to work on, through bootstrap.py setup:
the system packages, vcpkg and its ports, the pinned checkouts in
external/, the configure and the files of the IDEs (VS Code, CLion, Visual
Studio). bootstrap.py does the work and skips what is done; this file only
gives the project the same entry point as the others.

Every step is idempotent: a run only does what is still missing, and
`--list` shows what that is. It never builds the app. setupProjects.py
(scripts/ of claude-termux-fedora) clones every project into a projects/
folder and calls each one's setup.py (the user, 2026-12-19: "Cria um
setup.py por projeto", "Dai chama todos").

  python3 setup.py            set up what is missing
  python3 setup.py --list     each step, done or not; changes nothing
  python3 setup.py --dry-run  the commands it would run
  python3 setup.py --only bootstrap
  python3 setup.py --deps vcpkg   the libraries from vcpkg.json (preset vcpkg)

--deps vcpkg (2026-12-19, the user: "uma versão vcpkg desse repo, em vez de
compilar todas as dependências") takes SDL3, Vulkan, libwebp, TagLib,
PlutoVG/PlutoSVG, stb, doctest and FFmpeg from vcpkg.json instead of
external/ (CMake option APP_DEPS); Dear ImGui and ImPlot stay ocornut's, from
external/, and so do libplacebo, mpv and ffmpegthumbnailer, which vcpkg has
no port of. Its configure installs the whole manifest: hours the first time,
then vcpkg's binary cache.
"""
from __future__ import annotations

import argparse
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
"""The project's root: this file's folder, wherever it is called from."""


@dataclass(frozen=True)
class Command:
    """One program to run, and the folder it runs in."""

    argv: Sequence[str]
    cwd: Path = ROOT


@dataclass(frozen=True)
class Step:
    """One thing to set up: why it still has to run, and how."""

    name: str
    about: str
    pending: Callable[[], str | None]
    """The reason the step still has to run, or None when it is done."""
    commands: Callable[[], list[Command]]
    verify: bool = True
    """Check pending() again after the commands: a tool that says it
    worked but left the step undone still fails."""


def npm_pending(folder: Path) -> str | None:
    """Why `npm ci` still has to run in `folder`, or None.

    npm writes node_modules/.package-lock.json on every install, so a
    lock newer than it means the dependencies changed since.
    """
    lock = folder / "package-lock.json"
    stamp = folder / "node_modules" / ".package-lock.json"
    where = "" if folder == ROOT else f"{folder.relative_to(ROOT).as_posix()}/"
    if not stamp.exists():
        return f"{where}node_modules is missing"
    if stamp.stat().st_mtime < lock.stat().st_mtime:
        return f"{where}package-lock.json is newer than its node_modules"
    return None


def npm_ci(folder: Path) -> Step:
    """The npm dependencies of `folder`, exactly as its lock says."""
    if folder == ROOT:
        name, about = "npm", "the npm packages (npm ci)"
    else:
        where = folder.relative_to(ROOT).as_posix()
        name, about = f"npm:{where}", f"the npm packages of {where}/ (npm ci)"
    return Step(name, about,
                lambda: npm_pending(folder),
                lambda: [Command(["npm", "ci", "--no-audit", "--no-fund"], folder)])


def run_step(step: Step, dry_run: bool) -> bool:
    """Runs the step's commands in order; the first failure stops it."""
    for command in step.commands():
        try:
            where = command.cwd.relative_to(ROOT).as_posix()
        except ValueError:
            where = str(command.cwd)
        print(f"  $ {shlex.join(command.argv)}" + ("" if where == "." else f"   (in {where})"),
              flush=True)
        if dry_run:
            continue
        if shutil.which(command.argv[0]) is None and not Path(command.argv[0]).exists():
            print(f"  {command.argv[0]} is not installed", file=sys.stderr)
            return False
        if subprocess.run(command.argv, cwd=command.cwd, check=False).returncode != 0:
            return False
    if step.verify and not dry_run and (still := step.pending()) is not None:
        print(f"  still not done: {still}", file=sys.stderr)
        return False
    return True


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the pending steps (or lists them); 1 when one failed."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--list", action="store_true",
                        help="show each step and whether it is done; change nothing")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the commands of the pending steps, run nothing")
    parser.add_argument("--only", metavar="STEPS",
                        help="comma-separated step names (see --list)")
    parser.add_argument("--deps", choices=tuple(DEPS), default="source",
                        help="where the libraries come from: source (external/, preset all) "
                             "or vcpkg (vcpkg.json, preset vcpkg)")
    args = parser.parse_args(argv)
    steps = DEPS[str(args.deps)]
    names: set[str] = set(str(args.only).split(",")) if args.only else set()
    unknown = names - {step.name for step in steps}
    if unknown:
        parser.error(f"no step {', '.join(sorted(unknown))}; --list shows them")
    failed: list[str] = []
    for step in steps:
        if names and step.name not in names:
            continue
        reason = step.pending()
        if reason is None:
            print(f"ok    {step.name}: {step.about}")
            continue
        print(f"{'todo' if args.list else 'run'}  {step.name}: {step.about} ({reason})", flush=True)
        if not args.list and not run_step(step, bool(args.dry_run)):
            failed.append(step.name)
    if failed:
        print(f"{ROOT.name}: failed: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


def database_pending() -> str | None:
    """compile_commands.json at the root must lead to a real database."""
    if not (ROOT / "compile_commands.json").exists():  # a broken link reads as missing
        return "compile_commands.json is missing"
    return None


VCPKG_DATABASE = ROOT / "build" / "vcpkg" / "compile_commands.json"
"""The database of the vcpkg preset's build tree."""


def checkouts_pending() -> str | None:
    """What of external/ the vcpkg build still compiles from source is missing."""
    needed = ("implot", "libplacebo", "mpv", "ffmpegthumbnailer")
    missing = [name for name in needed if not (ROOT / "external" / name).is_dir()]
    if not any((ROOT / "external").glob("imgui-*/imgui.h")):
        missing.insert(0, "imgui-*")
    return f"external/ lacks {', '.join(missing)}" if missing else None


def vcpkg_database_pending() -> str | None:
    """The root's compile_commands.json must be the vcpkg tree's."""
    link = ROOT / "compile_commands.json"
    if not VCPKG_DATABASE.exists():
        return "build/vcpkg is not configured"
    if not link.exists() or link.resolve() != VCPKG_DATABASE.resolve():
        return "compile_commands.json does not lead to build/vcpkg"
    return None


def link_database() -> Command:
    """compile_commands.json at the root -> the vcpkg tree's, for clangd."""
    return Command(["ln", "-sfn", str(VCPKG_DATABASE.relative_to(ROOT)), "compile_commands.json"])


DEPS: dict[str, tuple[Step, ...]] = {
    "source": (
        # -y: bootstrap.py asks before installing packages or cloning vcpkg, and
        # without a terminal it takes the answer as no. Its configure (preset all)
        # links compile_commands.json at the root, which tells this step is done.
        Step("bootstrap", "packages, vcpkg, external/, the configure and the IDE files",
             database_pending,
             lambda: [Command([sys.executable, "bootstrap.py", "setup", "-y"])]),
    ),
    "vcpkg": (
        # The packages meson and the rest need, the vcpkg checkout and external/
        # (imgui, implot, libplacebo, mpv, ffmpegthumbnailer still come from there);
        # no configure of the preset all and no IDE files, which point at build/all.
        Step("bootstrap", "packages, vcpkg and external/ (no configure)",
             checkouts_pending,
             lambda: [Command([sys.executable, "bootstrap.py", "setup", "-y",
                               "--skip-configure", "--skip-ide"])]),
        Step("configure", "the preset vcpkg (installs vcpkg.json) and compile_commands.json",
             vcpkg_database_pending,
             lambda: [Command(["cmake", "--preset", "vcpkg"]), link_database()]),
    ),
}
"""The steps of each --deps choice."""


if __name__ == "__main__":
    sys.exit(main())
