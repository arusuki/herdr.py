"""Check command lookup against the writable roots of a Codex session."""

import argparse
import os
import sys
from pathlib import Path


def protected_path(path, roots, links=0):
    """Check every directory entry used in lookup, including intermediate symlinks."""
    if not path.is_absolute():
        raise ValueError(f"relative PATH entry {str(path)!r} depends on the working directory")
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current.parent if part == ".." else current / part
        if any(current.is_relative_to(root) for root in roots):
            raise ValueError(f"{current} is in a writable root")
        if current.is_symlink():
            if links >= 40:
                raise ValueError(f"too many symlinks resolving {path}")
            current = protected_path(current.parent / current.readlink(), roots, links + 1)
    return current


def check_install(installed, search_path, roots):
    commands = ("herdr.py", "python3", "codex")
    found = {}
    for directory in search_path.split(os.pathsep):
        bindir = protected_path(Path(directory), roots)
        for name in commands:
            if name in found:
                continue
            candidate = bindir / name
            # Even a dangling symlink can acquire a target in a writable root.
            target = protected_path(candidate, roots)
            if target.is_file() and os.access(target, os.X_OK):
                if name == "herdr.py" and (candidate.is_symlink() or target != installed.resolve(strict=True)):
                    raise ValueError(f"{candidate} must be the installed copy at {installed}")
                found[name] = target
        if len(found) == len(commands):
            break
    for name in commands:
        if name not in found:
            raise ValueError(f"{name} is missing from PATH")
    if installed.is_symlink() or installed.stat().st_nlink != 1:
        raise ValueError(f"{installed} must be an independent copy")
    with installed.open("rb") as script:
        if script.readline() != b"#!/usr/bin/env -S python3 -I\n":
            raise ValueError(f"{installed} needs the isolated Python shebang from this release")
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("writable_root", nargs="+", type=Path, help="project, worktree or other agent-writable root")
    parser.add_argument("--installed", type=Path, default=Path.home() / ".local/bin/herdr.py")
    args = parser.parse_args()
    try:
        found = check_install(args.installed, os.environ.get("PATH", ""), [p.resolve() for p in args.writable_root])
    except (OSError, RuntimeError, ValueError) as exc:
        sys.exit(str(exc))
    for name, path in found.items():
        print(f"{name} -> {path}")


if __name__ == "__main__":
    main()
