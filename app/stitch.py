"""Vertical image registration. All frames are uint8 RGB, in physical pixels."""
from __future__ import annotations

import dataclasses
import os
from pathlib import Path
import struct
import tempfile
import zlib

import numpy as np


@dataclasses.dataclass(frozen=True)
class Match:
    shift: int = 0
    ok: bool = False
    top: int = 0
    bottom: int = 0
    score: float = 0.
    still: bool = False
    seam: int | None = None


def gray(img):
    """Sample across the page. Leave the scrollbar out of the registration."""
    w = img.shape[1]
    right = min(26, max(2, w // 18))
    stride = max(1, (w - right + 249) // 250)
    rgb = img[:, :w - right:stride]
    g = np.add(rgb[...,0], rgb[...,1], dtype=np.float32)
    g += rgb[...,2]
    g *= 1/3
    return g


def static_rows(delta):
    moving = np.flatnonzero(delta > .65)
    return min(int(moving[0]), len(delta) // 3) if len(moving) else 0


def _moving_columns(diff):
    # A stationary sidebar can contain far more edges than the scrolling text.
    # Work in strips so isolated blank columns inside words stay represented.
    h, w = diff.shape
    step = max(4, (w + 27) // 28)
    groups = np.arange(0, w, step)
    sums = np.add.reduceat((diff > 4).sum(axis=0), groups)
    counts = h * np.diff(np.r_[groups, w])
    moving = np.repeat(sums >= np.maximum(3, counts * .002), np.diff(np.r_[groups, w]))
    if moving.sum() < 5:
        return np.ones(w, dtype=bool)
    return moving


def _peaks(a, b, limit):
    """Cross-correlate signed edges along y, with per-overlap normalization.

    Both odd and even offsets compete in the same score array. Pad the FFT
    so that content leaving the top never wraps around at the bottom.
    """
    x = np.clip(np.diff(a, axis=0), -50, 50)
    y = np.clip(np.diff(b, axis=0), -50, 50)
    x[np.abs(x) < 2.5] = 0
    y[np.abs(y) < 2.5] = 0
    nx = np.r_[0., np.cumsum(np.sum(x*x, axis=1), dtype=np.float64)]
    ny = np.r_[0., np.cumsum(np.sum(y*y, axis=1), dtype=np.float64)]
    length = 1 << (2 * len(x) - 1).bit_length()
    fx = np.fft.rfft(x.T.copy(), n=length)
    fy = np.fft.rfft(y.T.copy(), n=length)
    numer = np.fft.irfft(np.sum(fx * fy.conj(), axis=0), n=length)[:limit+1]
    d = np.arange(limit + 1)
    energy = nx[-1] - nx[d] + ny[len(y)-d]
    return 2 * numer / np.maximum(energy, 1.)


def _gradient_shift(a, b, limit):
    """Fallback for genuinely smooth images, independent of any edge peak."""
    h, w = a.shape
    # Fixed sample size lets every displacement compete on equal terms.
    xx = np.linspace(0, w-1, min(24, w), dtype=int)
    yy = np.linspace(0, h-limit-1, min(32, h-limit), dtype=int)
    ref = b[yy][:, xx]
    if np.mean(np.ptp(ref, axis=0)) < 4:
        return 0, False, 0.
    costs = []
    for start in range(0, limit+1, 128):
        k = np.arange(start, min(limit+1, start+128))
        v = a[(k[:, None] + yy)[..., None], xx]
        costs.extend(np.abs(v-ref).mean(axis=(1, 2)))
    costs = np.asarray(costs)
    d = int(costs.argmin())
    other = costs[np.abs(np.arange(len(costs))-d) >= 5]
    residual = float(np.mean(np.abs(a[d:]-b[:h-d])))
    good = (d > 0 and residual <= .8 and len(other) > 0
            and float(other.min()-costs[d]) >= 1.0)
    return d, bool(good), 1./(1.+residual)


def _score_shifts(a, b, shifts):
    # Original three-pixel consistency check, now divided by edge support
    # from BOTH frames. This prevents short shifts winning on overlap alone.
    h = len(a)
    ea = np.abs(np.diff(a, axis=0)) > 2.5
    eb = np.abs(np.diff(b, axis=0)) > 2.5
    scores = []
    for d in shifts:
        left, right = ea[d:, 1:-1], eb[:h-d-1, 1:-1]
        support = int(left.sum() + right.sum())
        if support < 36:
            continue
        ok = np.abs(a[d:]-b[:h-d]) <= 8
        ok3 = ok[:, :-2] & ok[:, 1:-1] & ok[:, 2:]
        hit = (left & right & ok3[1:] & ok3[:-1]).sum(axis=1)
        if (hit >= 2).sum() < 4 or hit.sum() < 18:
            continue
        scores.append((2.*float(hit.sum())/support, int(d)))
    return sorted(scores, reverse=True)


def register(prev, cur):
    """Match two sampled gray frames. Uncertain and motionless are different."""
    if prev.shape != cur.shape:
        raise ValueError('截图尺寸发生变化')
    diff = np.abs(prev-cur)
    changed = int((diff > 4).sum())
    if changed <= max(2, int(diff.size * .00004)) and float(diff.mean()) < .12:
        return Match(still=True)
    keep = _moving_columns(diff)
    rows = diff[:, keep].mean(axis=1)
    top, bottom = static_rows(rows), static_rows(rows[::-1])
    end = len(prev)-bottom
    a = np.ascontiguousarray(prev[top:end, keep], dtype=np.float32)
    b = np.ascontiguousarray(cur[top:end, keep], dtype=np.float32)
    h, w = a.shape
    limit = h - max(h//5, 40)
    if limit < 1 or w < 5:
        return Match()
    if max(float(np.mean(np.abs(np.diff(z, axis=0)) > 2.5)) for z in (a,b)) < .001:
        d, good, sc = _gradient_shift(a, b, limit)
        return Match(d, good, top, bottom, sc)

    peaks = _peaks(a, b, limit)
    # Retain multiple local maxima, even far away from the strongest one.
    choices = {0}
    for k in np.argsort(-peaks):
        d = int(k)
        if peaks[d] < .08 or len(choices) >= 9:
            break
        if d == int(peaks.argmax()) or all(abs(i-d) > 2 for i in choices):
            choices.add(d)
    # +/-1 pixel refinement around the primary candidate.
    peak = int(peaks.argmax())
    choices.update(range(max(0, peak-1), min(limit, peak+1)+1))
    scores = _score_shifts(a, b, choices)
    if not scores:
        return Match()
    sc, d = scores[0]
    other = max((v for v, k in scores[1:] if abs(k-d) > 1), default=0.)
    # Do not guess how many identical cards passed through the viewport.
    good = d > 0 and sc >= .48 and peaks[d] > .25 and sc-other >= .055
    seam = None
    if good:
        # When a sticky footer changes height, equal-position differencing
        # misses it. Put the splice in a locally consistent run of aligned rows.
        mismatch = np.mean(np.abs(a[d:] - b[:-d]) > 8, axis=1)
        n = len(mismatch)
        band = np.convolve(mismatch, np.ones(9)/9., mode='valid')
        offsets = np.arange(len(band)) + 4
        pivot = int(offsets[np.argmin(band + .025 * np.abs(offsets/n - .68))])
        seam = top + d + pivot
    return Match(d, bool(good), top, bottom, sc, seam=seam)


def find_shift(prev, cur):
    """Compatibility wrapper for the original script's gray-frame interface."""
    hit = register(prev, cur)
    return hit.shift, hit.ok or hit.still


def _chunk(fp, kind, data):
    fp.write(struct.pack('>I', len(data)))
    fp.write(kind)
    fp.write(data)
    fp.write(struct.pack('>I', zlib.crc32(data, zlib.crc32(kind)) & 0xffffffff))


class Strip:
    """Own just the stitched rows. No stored slice keeps an old grab alive."""
    def __init__(self, frame):
        self.height, self.width = frame.shape[:2]
        self.parts = [frame if frame.flags.owndata and frame.flags.c_contiguous
                      else frame.copy()]
        self.count = 1

    def extend(self, frame, hit, up=False):
        h, w = frame.shape[:2]
        d = hit.shift
        if not hit.ok or not 0 < d <= h-hit.bottom-hit.top or w != self.width:
            raise ValueError('本次拼接缺少可靠的重叠区域')
        # Replace the footer instead of duplicating it. Re-estimate per pair.
        cut = h-hit.bottom if hit.seam is None else hit.seam
        if not d <= cut <= h:
            raise ValueError('无效的接缝位置')
        # An upward match is measured from the bottom. Keep the stored
        # chunks in natural reading order so saving never flips any text.
        new = (frame[:h-cut+d] if up else frame[cut-d:]).copy()
        n = h-cut
        side = 0 if up else -1
        # Prepare edits before committing; allocation failure preserves the
        # last valid screenshot. Only one old chunk can require a trim.
        parts = self.parts.copy()
        while n and n >= len(parts[side]):
            n -= len(parts.pop(side))
        if n:
            parts[side] = (parts[side][n:] if up else parts[side][:-n]).copy()
        parts.insert(0 if up else len(parts),new)
        self.parts = parts
        self.height += d
        self.count += 1

    @property
    def pixels(self):
        return self.width * self.height

    def preview(self, max_width=720, max_height=13500, tail=False, head=False):
        # Index all parts on a shared pixel grid: individual small increments
        # must not vanish through independent thumbnail rounding.
        zoom = min(1., max_width/self.width, max_height/self.height if not (head or tail) else 1.)
        w = max(1, round(self.width*zoom))
        h = max(1, round(self.height*zoom))
        x = np.minimum((np.arange(w)/zoom).astype(int), self.width-1)
        if head:
            h = min(h, max_height)
        y = np.minimum((np.arange(max(0, h-max_height), h)/zoom).astype(int), self.height-1)
        out = np.empty((len(y), w, 3), dtype=np.uint8)
        offset = 0
        for p in self.parts:
            lo, hi = np.searchsorted(y, [offset, offset+len(p)])
            if hi > lo:
                out[lo:hi] = p[(y[lo:hi]-offset)[:, None], x]
            offset += len(p)
        return out

    def save(self, path):
        """Write a lossless PNG incrementally. Never expose a half-written file."""
        path = Path(path)
        path.parent.mkdir(exist_ok=True, parents=True)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix='.tmp') as f:
                temp = Path(f.name)
                f.write(b'\x89PNG\r\n\x1a\n')
                _chunk(f, b'IHDR', struct.pack('>2I5B', self.width, self.height, 8, 2, 0, 0, 0))
                enc = zlib.compressobj(1)
                for p in self.parts:
                    for start in range(0, len(p), 64):
                        payload = b''.join(b'\0' + row.tobytes() for row in p[start:start+64])
                        block = enc.compress(payload)
                        if block:
                            _chunk(f, b'IDAT', block)
                _chunk(f, b'IDAT', enc.flush())
                _chunk(f, b'IEND', b'')
            os.replace(temp, path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        return path


class Page:
    """Track the viewport relative to frame zero across both scroll directions.

    lo and hi are the extreme viewport origins already stitched. Crossing old
    content moves pos, not the image frontier. Only previously unseen rows
    extend the image, even if a step straddles a frontier.
    """
    def __init__(self, frame):
        self.strip = Strip(frame)
        self.h = len(frame)
        self.lo = self.hi = self.pos = 0
        self.last = gray(frame)

    def match(self, current, direction):
        if direction < 0:
            return register(self.last[::-1], current[::-1])
        return register(self.last, current)

    def added(self, hit, direction):
        origin = self.pos + direction * hit.shift
        return max(0, self.lo-origin, origin-self.hi)

    def accept(self, frame, current, hit, direction):
        if not hit.ok or direction not in (-1, 1) or len(frame) != self.h:
            raise ValueError('画面无法对齐')
        net = self.added(hit, direction)
        if net:
            seam = hit.seam if hit.seam is not None else self.h-hit.bottom
            adjusted = dataclasses.replace(hit, shift=net, seam=seam-hit.shift+net)
            self.strip.extend(frame, adjusted, up=direction < 0)
        self.pos += direction * hit.shift
        self.lo = min(self.lo, self.pos)
        self.hi = max(self.hi, self.pos)
        self.last = current
        return net
