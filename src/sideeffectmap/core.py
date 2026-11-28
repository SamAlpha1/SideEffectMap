"""Measure filesystem effects around an arbitrary command without shell parsing."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from fnmatch import fnmatchcase
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import stat
import subprocess
import time
from typing import Any, Iterable


DEFAULT_EXCLUDES = (".git", ".venv", "venv", "node_modules", "__pycache__")


@dataclass(frozen=True, slots=True)
class FileState:
    size: int
    mode: str
    sha256: str | None


def _excluded(relative: Path, patterns: Iterable[str]) -> bool:
    posix = relative.as_posix()
    return any(
        fnmatchcase(posix, pattern)
        or any(fnmatchcase(part, pattern) for part in relative.parts)
        for pattern in patterns
    )


def snapshot(
    root: str | Path,
    *,
    excludes: Iterable[str] = DEFAULT_EXCLUDES,
    max_hash_bytes: int = 16 * 1024 * 1024,
) -> dict[str, FileState]:
    if isinstance(max_hash_bytes, bool) or not isinstance(max_hash_bytes, int) or max_hash_bytes < 0:
        raise ValueError("max_hash_bytes must be a non-negative integer")
    patterns = tuple(excludes)
    if any(not isinstance(pattern, str) or not pattern for pattern in patterns):
        raise ValueError("exclude patterns must be non-empty strings")
    base = Path(root).resolve()
    if not base.is_dir():
        raise ValueError(f"root must be an existing directory: {base}")
    states: dict[str, FileState] = {}
    for path in base.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(base)
        if _excluded(relative, patterns):
            continue
        info = path.stat()
        digest = sha256(path.read_bytes()).hexdigest() if info.st_size <= max_hash_bytes else None
        states[relative.as_posix()] = FileState(
            size=info.st_size,
            mode=stat.filemode(info.st_mode),
            sha256=digest,
        )
    return dict(sorted(states.items()))


def diff_snapshots(before: dict[str, FileState], after: dict[str, FileState]) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {"created": [], "modified": [], "deleted": []}
    for path in sorted(before.keys() | after.keys()):
        if path not in before:
            result["created"].append({"path": path, "after": asdict(after[path])})
        elif path not in after:
            result["deleted"].append({"path": path, "before": asdict(before[path])})
        elif before[path] != after[path]:
            result["modified"].append({
                "path": path,
                "before": asdict(before[path]),
                "after": asdict(after[path]),
            })
    return result


def _effect_hash(effects: dict[str, Any]) -> str:
    canonical = json.dumps(effects, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(canonical).hexdigest()


def _read_bounded_output(handle: Any, limit: int) -> str:
    if limit == 0:
        return ""
    handle.seek(0, os.SEEK_END)
    size = handle.tell()
    handle.seek(max(0, size - limit), os.SEEK_SET)
    return handle.read(limit).decode("utf-8", errors="replace")


def run_and_measure(
    root: str | Path,
    command: list[str],
    *,
    excludes: Iterable[str] = DEFAULT_EXCLUDES,
    timeout: float = 60.0,
    output_limit: int = 20_000,
) -> dict[str, Any]:
    if not isinstance(command, list) or not command or any(not isinstance(part, str) or not part for part in command):
        raise ValueError("command must be a non-empty list of non-empty strings")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite positive number")
    if isinstance(output_limit, bool) or not isinstance(output_limit, int) or output_limit < 0:
        raise ValueError("output_limit must be a non-negative integer")
    patterns = tuple(excludes)
    if any(not isinstance(pattern, str) or not pattern for pattern in patterns):
        raise ValueError("exclude patterns must be non-empty strings")
    base = Path(root).resolve()
    if not base.is_dir():
        raise ValueError(f"root must be an existing directory: {base}")
    before = snapshot(base, excludes=patterns)
    started = time.monotonic()
    timed_out = False
    import tempfile

    with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
        try:
            completed = subprocess.run(
                command,
                cwd=base,
                stdout=stdout_file,
                stderr=stderr_file,
                timeout=timeout,
                shell=False,
                env=os.environ.copy(),
                check=False,
            )
            exit_code = completed.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            exit_code = 124
        stdout = _read_bounded_output(stdout_file, output_limit)
        stderr = _read_bounded_output(stderr_file, output_limit)
    duration_ms = round((time.monotonic() - started) * 1000, 3)
    after = snapshot(base, excludes=patterns)
    effects = diff_snapshots(before, after)
    return {
        "schema": "sideeffectmap-report-v1",
        "command": command,
        "root": str(base),
        "exit_code": exit_code,
        "timed_out": timed_out,
        "duration_ms": duration_ms,
        "stdout": stdout,
        "stderr": stderr,
        "summary": {name: len(items) for name, items in effects.items()},
        "effects": effects,
        "effects_sha256": _effect_hash(effects),
    }

