"""Dedicated binary physical-cell sidecars, with no resident history cache."""

import json
import os
import struct
import tempfile
import zlib
from pathlib import Path

from ..engine.hybrid.constants import (
    CELL_CACHE_DISK_BYTES,
    CELL_CACHE_VERSION,
    CELL_SECONDS,
)
from ..engine.hybrid.digest import DayDigest, PartialCoverage, _pieces
from ..engine.hybrid.physical_index import PhysicalRows
from . import summary_cache

_MAGIC = b"LD24CELL1"
_HEADER = struct.Struct("<9sBqIII")
_PIECE = struct.Struct("<Idd")
_SIZE = struct.Struct("<I")


def _identity(path, identity):
    return summary_cache.stamp(path) == tuple(identity[:2])


def _read(stream, size):
    raw = stream.read(size)
    if len(raw) != size:
        raise ValueError("Truncated cell cache")
    return raw


def _checksum(stream, size):
    stream.seek(0)
    crc = 0
    while size:
        chunk = _read(stream, min(65536, size))
        crc = zlib.crc32(chunk, crc)
        size -= len(chunk)
    return crc


def _mask(channels):
    return sum(1 << c for c in set(channels))


def _header(stream, identity, channels):
    magic, version, k0, n, mask, size = _HEADER.unpack(_read(stream, _HEADER.size))
    if magic != _MAGIC or version != CELL_CACHE_VERSION or mask != _mask(channels):
        raise ValueError("Stale cell cache")
    if not 0 < n <= 14401 or size > 4096:
        raise ValueError("Invalid cell shape")
    if json.loads(_read(stream, size)) != json.loads(json.dumps(identity[:2])):
        raise ValueError("Stale cell source")
    return k0, n


def _validate_piece(cell, lo, hi, cov, k0, previous):
    if cell >= len(cov) or cov[cell] != 2:
        raise ValueError("Invalid partial cell")
    edge = (k0 + cell) * CELL_SECONDS
    if not edge <= lo < hi <= edge + CELL_SECONDS:
        raise ValueError("Invalid partial geometry")
    if cell < previous[0] or (cell == previous[0] and lo <= previous[1]):
        raise ValueError("Unordered partial geometry")


def _partial(stream, finish, cov, k0):
    partial = PartialCoverage()
    previous = (-1, float("-inf"))
    try:
        while stream.tell() < finish:
            cell, lo, hi = _PIECE.unpack(_read(stream, _PIECE.size))
            _validate_piece(cell, lo, hi, cov, k0, previous)
            partial.append(cell, lo, hi)
            previous = cell, hi
        if set(partial) != {i for i, value in enumerate(cov) if value == 2}:
            raise ValueError("Missing partial geometry")
        return partial
    except BaseException:
        partial.close()
        raise


def _load(stream, size, identity, channels):
    expected = struct.unpack("<I", _read_at(stream, size - 4, 4))[0]
    if _checksum(stream, size - 4) != expected:
        raise ValueError("Corrupt cell checksum")
    stream.seek(0)
    k0, n = _header(stream, identity, channels)
    columns = tuple(_read(stream, n) for _ in range(18))
    cov = _read(stream, n)
    if any(v > 2 for v in cov):
        raise ValueError("Invalid cell coverage")
    physical = _physical(stream, size - 4, channels)
    partial = _partial(stream, size - 4, cov, k0)
    return DayDigest(CELL_SECONDS, k0, n, columns, cov, partial, physical=physical)


def _load_physical(stream, size, identity, channels):
    """Read replay rows without the day's cell columns."""
    expected = struct.unpack("<I", _read_at(stream, size - 4, 4))[0]
    if _checksum(stream, size - 4) != expected:
        raise ValueError("Corrupt cell checksum")
    stream.seek(0)
    _, n = _header(stream, identity, channels)
    offset = stream.tell() + 19 * n  # 18 energy columns and coverage.
    if offset > size - 4:
        raise ValueError("Truncated cell cache")
    stream.seek(offset)
    return _physical(stream, size - 4, channels)


def _load_columns(stream, size, identity, channels):
    """The day's checked energy columns only: no physical rows or partial cells."""
    expected = struct.unpack("<I", _read_at(stream, size - 4, 4))[0]
    if _checksum(stream, size - 4) != expected:
        raise ValueError("Corrupt cell checksum")
    stream.seek(0)
    _, n = _header(stream, identity, channels)
    return tuple(_read(stream, n) for _ in range(18))


def load_columns(path, identity, channels):
    """The cached day's 18 six-second energy columns, or None when the cache is unusable."""
    summary_cache.worker_only()
    path = Path(path)
    try:
        if not _identity(path, identity):
            return None
        cache = path.with_suffix(".cell")
        size = cache.stat().st_size
        if not _HEADER.size + 4 <= size <= CELL_CACHE_DISK_BYTES:
            return None
        with cache.open("rb") as stream:
            result = _load_columns(stream, size, identity, channels)
        if _identity(path, identity):
            return result
    except (OSError, ValueError, struct.error):
        pass
    return None


def physical_place(path, identity, channels):
    """Rows a job has checksummed once, and where to read them again; ``None`` when unusable."""
    summary_cache.worker_only()
    cache = Path(path).with_suffix(".cell")
    try:
        if not _identity(path, identity):
            return None
        size = cache.stat().st_size
        if not _HEADER.size + 4 <= size <= CELL_CACHE_DISK_BYTES:
            return None
        with cache.open("rb") as stream:
            rows = _load_physical(stream, size, identity, channels)
            section = _section_start(stream, size, identity, channels)
        try:
            return rows.place(cache, section), rows.encoded_size()
        finally:
            rows.close()
    except (OSError, ValueError, struct.error):
        return None


def _section_start(stream, size, identity, channels):
    stream.seek(0)
    _, n = _header(stream, identity, channels)
    return stream.tell() + 19 * n + _SIZE.size


def _physical(stream, finish, channels):
    """Physical rows stay compressed until exact replay or a row budget reads them."""
    length = _SIZE.unpack(_read(stream, _SIZE.size))[0]
    if stream.tell() + length > finish:
        raise ValueError("Invalid physical rows size")
    return PhysicalRows.read(stream, length, channels)


def _read_at(stream, offset, size):
    stream.seek(offset)
    return _read(stream, size)


def load(path, identity, channels):
    """An auxiliary error is always a miss; physical identity must remain current."""
    summary_cache.worker_only()
    path = Path(path)
    result = None
    try:
        if not _identity(path, identity):
            return None
        cache = path.with_suffix(".cell")
        size = cache.stat().st_size
        if not _HEADER.size + 4 <= size <= CELL_CACHE_DISK_BYTES:
            return None
        with cache.open("rb") as stream:
            result = _load(stream, size, identity, channels)
        if _identity(path, identity):
            return result
    except (OSError, ValueError, struct.error):
        pass
    if result is not None:
        result.partial.close()
    return None


def load_physical(path, identity, channels):
    """Load only the CRC-checked physical section for exact row replay."""
    summary_cache.worker_only()
    path = Path(path)
    try:
        if not _identity(path, identity):
            return None
        cache = path.with_suffix(".cell")
        size = cache.stat().st_size
        if not _HEADER.size + 4 <= size <= CELL_CACHE_DISK_BYTES:
            return None
        with cache.open("rb") as stream:
            result = _load_physical(stream, size, identity, channels)
        if _identity(path, identity):
            return result
    except (OSError, ValueError, struct.error):
        pass
    return None


def _write(stream, identity, channels, digest):
    encoded = json.dumps(identity[:2], separators=(",", ":")).encode()
    stream.write(
        _HEADER.pack(_MAGIC, CELL_CACHE_VERSION, digest.k0, digest.n, _mask(channels), len(encoded))
    )
    stream.write(encoded)
    for column in digest.channels:
        stream.write(column)
    stream.write(digest.cov)
    if digest.physical is None:
        raise ValueError("Digest has no physical rows")
    stream.write(_SIZE.pack(digest.physical.encoded_size()))
    digest.physical.write(stream)
    for cell in digest.partial:
        for lo, hi in _pieces(digest.partial, cell):
            stream.write(_PIECE.pack(cell, lo, hi))
    size = stream.tell()
    crc = _checksum(stream, size)
    stream.seek(size)
    stream.write(struct.pack("<I", crc))


def store(path, root, identity, channels, digest):
    """Publish atomically only for the captured finished source."""
    summary_cache.worker_only()
    path = Path(path)
    temporary = None
    try:
        with summary_cache._lock:
            if not _identity(path, identity):
                return
            with tempfile.NamedTemporaryFile(
                dir=path.parent, suffix=".celltmp", mode="w+b", delete=False
            ) as stream:
                temporary = Path(stream.name)
                _write(stream, identity, channels, digest)
                size = stream.tell()
            if size <= CELL_CACHE_DISK_BYTES and _identity(path, identity):
                os.replace(temporary, path.with_suffix(".cell"))
                summary_cache.prune_after(root, path.with_suffix(".cell"))
    except (OSError, ValueError, struct.error):
        pass
    finally:
        if temporary is not None:
            summary_cache._remove(temporary)
