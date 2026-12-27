"""Read regular files only, without following symbolic links or blocking on FIFOs."""
import os
from pathlib import Path
import stat
import subprocess

from .policy import relative


class FileError(ValueError):
    pass


def root_path(root):
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise FileError("root is not a directory")
    return root


def checked(root, name):
    relative(name)
    path = root
    for part in Path(name).parts:
        path = path / part
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            raise FileError("symbolic links are not supported: " + name)
    return path


def read(root, name, limit=32 * 1024 * 1024):
    path = checked(root, name)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or not before.st_mode & 0o444:
        raise FileError("not a readable regular file: " + name)
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise FileError("file changed before read: " + name)
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    current = checked(root, name).lstat()
    if (after.st_mtime_ns, after.st_size, after.st_ino, after.st_dev) != (before.st_mtime_ns, before.st_size, before.st_ino, before.st_dev) or (current.st_ino, current.st_dev, current.st_mtime_ns, current.st_size) != (after.st_ino, after.st_dev, after.st_mtime_ns, after.st_size):
        raise FileError("file changed during read: " + name)
    if len(data) > limit:
        raise FileError("file exceeds size limit: " + name)
    return data


def collect(root, paths):
    names = set()
    def visit(name):
        path = checked(root, name)
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            for child in sorted(path.iterdir()):
                if child.name == ".git":
                    continue
                visit(child.relative_to(root).as_posix())
        elif stat.S_ISREG(mode):
            names.add(name)
        else:
            raise FileError("unsupported file type: " + name)
    for name in paths:
        visit(name)
    return sorted(names)


def changed(root, base):
    """NUL-delimited Git diff; deletion is evidence, not a missing file."""
    if not base or base.startswith("-"):
        raise FileError("invalid diff base")
    proc = subprocess.run(["git", "diff", "--name-status", "-z", "--no-renames", base, "--"], cwd=root, capture_output=True, timeout=30)
    if proc.returncode:
        raise FileError("git diff failed")
    fields = proc.stdout.decode("utf-8", errors="strict").split("\0")
    names, deleted = [], []
    for index in range(0, len(fields) - 1, 2):
        status, name = fields[index:index + 2]
        relative(name)
        (deleted if status == "D" else names).append(name)
    return names, deleted
