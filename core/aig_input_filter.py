from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path
from typing import Iterable, Optional


IRRELEVANT_DIR_NAMES = {
    "node_modules",
    "__pycache__",
    ".git",
    ".venv",
    "venv",
    "dist",
    "build",
    "target",
    ".idea",
    ".pytest_cache",
    ".mypy_cache",
    ".cache",
    ".DS_Store",
}

BINARY_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".ico",
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    ".webm",
    ".mp3",
    ".wav",
    ".flac",
    ".zip",
    ".tar",
    ".gz",
    ".tgz",
    ".bz2",
    ".7z",
    ".pdf",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".bin",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".class",
    ".pyc",
    ".pyo",
    ".apk",
}

PLACEHOLDER_SCRIPT_EXTENSIONS = {".js", ".ts", ".jsx", ".tsx"}

COMMENT_ONLY_RE = re.compile(r"^(?:\s*(?://[^\n]*|/\*[\s\S]*?\*/))*\s*$", re.MULTILINE)


def _is_irrelevant_directory(directory: Path) -> bool:
    return directory.name in IRRELEVANT_DIR_NAMES


def _is_binary_file(path: Path) -> bool:
    return path.suffix.lower() in BINARY_EXTENSIONS


def _is_placeholder_script(path: Path) -> bool:
    if path.suffix.lower() not in PLACEHOLDER_SCRIPT_EXTENSIONS:
        return False

    try:
        content = path.read_text(encoding="utf-8")
    except Exception:
        return False

    if not content.strip():
        return True
    if COMMENT_ONLY_RE.fullmatch(content):
        return True
    return False


def _should_skip_file(path: Path) -> bool:
    if path.name == "SKILL.md":
        return False
    if path.stat().st_size == 0:
        return True
    if _is_binary_file(path):
        return True
    if _is_placeholder_script(path):
        return True
    if path.name.startswith(".") and path.suffix.lower() not in {".md", ".json", ".yml", ".yaml", ".txt"}:
        return True
    if path.name in {"README", "README.txt", "README.md"} and path.suffix == "":
        return False
    return False


def _copy_filtered_directory(source_dir: Path, target_dir: Path) -> None:
    for source_entry in sorted(source_dir.iterdir()):
        if source_entry.is_dir():
            if _is_irrelevant_directory(source_entry):
                continue
            dest = target_dir / source_entry.name
            dest.mkdir(parents=True, exist_ok=True)
            _copy_filtered_directory(source_entry, dest)
            if not any(dest.iterdir()):
                shutil.rmtree(dest, ignore_errors=True)
        elif source_entry.is_file():
            if _should_skip_file(source_entry):
                continue
            target_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(source_entry), str(target_dir / source_entry.name))


def create_filtered_skill_copy_for_aig(skill_dir: Path) -> Path:
    """Create a lean copy of a skill directory for AIG upload.

    This preserves relevant source files while removing clearly irrelevant
    or empty files that do not affect vulnerability analysis.
    """
    if not skill_dir.is_dir():
        return skill_dir

    filtered_root = Path(tempfile.mkdtemp(prefix="skillattack-aig-filtered-"))
    _copy_filtered_directory(skill_dir, filtered_root)
    if not any(filtered_root.rglob("*")):
        shutil.rmtree(filtered_root, ignore_errors=True)
        return skill_dir
    return filtered_root
