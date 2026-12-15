"""Which project files a run created, changed or deleted (Security.md §7).

Training scripts write checkpoints and logs as the user. Neural Observatory
cannot prevent that, so it lists what changed. Listing reads only directory
metadata (names, sizes, modification times), never file contents.
"""

import os
from pathlib import Path

from observatory_scanner.scanner import DEFAULT_EXCLUDED_DIRS

MAX_FILES = 200_000
MAX_LISTED = 500

Snapshot = tuple[dict[str, tuple[int, int]], bool]
"""(relative path -> (size, mtime_ns), truncated)."""


def snapshot_files(root: str) -> Snapshot:
    files: dict[str, tuple[int, int]] = {}
    base = Path(root)
    stack = [base]
    while stack:
        directory = stack.pop()
        try:
            entries = list(os.scandir(directory))
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink():
                continue
            if entry.is_dir(follow_symlinks=False):
                if entry.name not in DEFAULT_EXCLUDED_DIRS:
                    stack.append(Path(entry.path))
                continue
            if len(files) >= MAX_FILES:
                return files, True
            try:
                stat = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            rel = Path(entry.path).relative_to(base).as_posix()
            files[rel] = (stat.st_size, stat.st_mtime_ns)
    return files, False


def diff_files(before: Snapshot, root: str) -> dict:
    old, old_truncated = before
    new, new_truncated = snapshot_files(root)
    created = sorted(set(new) - set(old))
    deleted = sorted(set(old) - set(new))
    modified = sorted(p for p in set(old) & set(new) if old[p] != new[p])
    return {
        "created": created[:MAX_LISTED],
        "modified": modified[:MAX_LISTED],
        "deleted": deleted[:MAX_LISTED],
        "counts": {"created": len(created), "modified": len(modified), "deleted": len(deleted)},
        "excluded_directories": sorted(DEFAULT_EXCLUDED_DIRS),
        "truncated": old_truncated or new_truncated,
    }
