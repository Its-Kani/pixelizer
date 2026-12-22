# SPDX-License-Identifier: GPL-3.0-or-later
"""Pixelizer core: plain numpy, no bpy. Images are (H, W, C) float32 with row 0 at the bottom (v = 0)."""

import numpy as np

# ---------------------------------------------------------------- colour (sRGB <-> OKLab)
_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                [0.2119034982, 0.6806995451, 0.1073969566],
                [0.0883024619, 0.2817188376, 0.6299787005]])
_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                [1.9779984951, -2.4285922050, 0.4505937099],
                [0.0259040371, 0.7827717662, -0.8086757660]])
_M1I, _M2I = np.linalg.inv(_M1), np.linalg.inv(_M2)


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0.0) + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


_LUT = srgb_to_linear(np.arange(256) / 255.0).astype(np.float32)


def srgb_to_oklab(rgb):
    lin = _LUT[np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)]
    lms = np.cbrt(lin @ _M1.T.astype(np.float32))
    return lms @ _M2.T.astype(np.float32)


def oklab_to_srgb(lab):
    lms = (np.asarray(lab, np.float64) @ _M2I.T) ** 3
    return linear_to_srgb(lms @ _M1I.T)


# ---------------------------------------------------------------- UV triangles -> pixels
def raster(tri_uv, W, H, budget=2_500_000):
    """Yields (flat pixel index, triangle index, x, y) for every pixel centre inside a UV triangle.
    Islands outside 0..1 are wrapped back the way a repeating texture shows them."""
    if len(tri_uv) == 0:
        return
    uv = tri_uv.astype(np.float64)
    uv = uv - np.floor(uv.mean(1))[:, None]
    p = uv * (W, H)
    lo = np.ceil(p.min(1) - 0.5).astype(np.int64)
    n = np.floor(p.max(1) - 0.5).astype(np.int64) - lo + 1
    n = np.minimum(n, (2 * W, 2 * H))
    a, b, c = p[:, 0], p[:, 1], p[:, 2]
    den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    good = np.nonzero((n > 0).all(1) & (np.abs(den) > 1e-9))[0]
    cls = np.ceil(np.log2(n[good])).astype(np.int64)
    key = cls[:, 0] * 64 + cls[:, 1]
    for k in np.unique(key):
        idx = good[key == k]
        sx, sy = 1 << int(k // 64), 1 << int(k % 64)
        oy, ox = np.divmod(np.arange(sx * sy), sx)
        step = max(1, budget // (sx * sy))
        for s in range(0, len(idx), step):
            i = idx[s:s + step]
            x = lo[i, 0][:, None] + ox
            y = lo[i, 1][:, None] + oy
            dx = x + 0.5 - c[i, 0][:, None]
            dy = y + 0.5 - c[i, 1][:, None]
            d = den[i][:, None]
            w0 = ((b[i, 1] - c[i, 1])[:, None] * dx + (c[i, 0] - b[i, 0])[:, None] * dy) / d
            w1 = ((c[i, 1] - a[i, 1])[:, None] * dx + (a[i, 0] - c[i, 0])[:, None] * dy) / d
            ins = (w0 >= -1e-6) & (w1 >= -1e-6) & (w0 + w1 <= 1 + 1e-6)
            t, q = np.nonzero(ins)
            xx, yy = x[t, q], y[t, q]
            yield (yy % H) * W + xx % W, i[t], np.stack([1 - w0[t, q] - w1[t, q], w0[t, q], w1[t, q]], 1)


def coverage(tri_uv, W, H):
    m = np.zeros(W * H, bool)
    for flat, _t, _w in raster(tri_uv, W, H):
        m[flat] = True
    return m.reshape(H, W)


def attributes(tri_uv, values, W, H):
    """Interpolates per-corner values (n, 3, k) into a (H, W, k) map; also returns the filled mask."""
    out = np.zeros((W * H, values.shape[2]), np.float32)
    m = np.zeros(W * H, bool)
    for flat, t, w in raster(tri_uv, W, H):
        # raster() returns the weights as (corner c, corner a, corner b)
        out[flat] = (values[t, 2] * w[:, :1] + values[t, 0] * w[:, 1:2] + values[t, 1] * w[:, 2:3])
        m[flat] = True
    return out.reshape(H, W, -1), m.reshape(H, W)


# ---------------------------------------------------------------- small helpers
def _starts(n, r):
    return (np.arange(r) * n) // r


def cell_sum(a, H2, W2):
    """Sum over the source texels of every target pixel (any ratio, target not larger than source)."""
    return np.add.reduceat(np.add.reduceat(a, _starts(a.shape[0], H2), 0), _starts(a.shape[1], W2), 1)


def _spread(a, H, W):
    """Target map -> source resolution (nearest)."""
    H2, W2 = a.shape[:2]
    iy = np.repeat(np.arange(H2), np.diff(np.append(_starts(H, H2), H)))
    ix = np.repeat(np.arange(W2), np.diff(np.append(_starts(W, W2), W)))
    return a[iy][:, ix]


def _shift(a, dy, dx, fill):
    out = np.full_like(a, fill)
    H, W = a.shape[:2]
    out[max(dy, 0):H + min(dy, 0), max(dx, 0):W + min(dx, 0)] = a[max(-dy, 0):H + min(-dy, 0), max(-dx, 0):W + min(-dx, 0)]
    return out


def box3(a):
    s = a.copy()
    for ax in (0, 1):
        n = s.shape[ax]
        up = np.take(s, np.minimum(np.arange(n) + 1, n - 1), ax)
        dn = np.take(s, np.maximum(np.arange(n) - 1, 0), ax)
        s = (s + up + dn) / 3.0
    return s


# ---------------------------------------------------------------- 1. downscale that keeps drawn lines
def reduce_cells(lab, cov, W2, H2, sens=0.20):
    """Slow part, depends only on the size: sums of paint and of ink for every target pixel."""
    H, W = cov.shape
    if W2 > W or H2 > H:                                      # source is smaller than the target: plain nearest
        iy, ix = np.arange(H2) * H // H2, np.arange(W2) * W // W2
        n = cov[iy][:, ix].astype(np.float32)
        return n, lab[iy][:, ix] * n[..., None], np.zeros_like(n), np.zeros((H2, W2, 3), np.float32)
    w = cov.astype(np.float32)
    n = cell_sum(w, H2, W2)
    total = cell_sum(lab * w[..., None], H2, W2)
    v = (n > 0).astype(np.float32)
    level = box3(box3(total[..., 0] / np.maximum(n, 1))) / np.maximum(box3(box3(v)), 1e-4)
    ink = (cov & (lab[..., 0] < _spread(level, H, W) * (1.0 - sens))).astype(np.float32)
    return n, total, cell_sum(ink, H2, W2), cell_sum(lab * ink[..., None], H2, W2)


def compose(cells, lines=0.5, clean=False):
    """Fast part: averages only texels that belong to the model and keeps thin dark lines as solid pixels.
    Returns (lab map, valid mask, line mask)."""
    n, total, ni, ti = cells
    valid = n > 0
    mean = total / np.maximum(n, 1)[..., None]
    if lines <= 0:
        return mean, valid, np.zeros(valid.shape, bool)
    k = np.clip((ni / np.maximum(n, 1) - 0.34 * (1.0 - lines)) / 0.20, 0, 1) * min(1.0, lines * 2.0)
    line = (k > 0.5) & valid
    if clean:
        keep = thin_corners(line)
        drop = line & ~keep & (n - ni > 0)
        plain = (total - ti) / np.maximum(n - ni, 1)[..., None]
        mean = np.where(drop[..., None], plain, mean)
        k = np.where(drop, 0.0, k)
        line = line & ~drop
    dark = ti / np.maximum(ni, 1)[..., None]
    return mean * (1 - k[..., None]) + dark * k[..., None], valid, line


def thin_corners(line):
    """'Pixel perfect' strokes: drops the corner pixel of every L step so diagonal lines are one pixel wide."""
    keep = line.copy()
    ys, xs = np.nonzero(line)
    H, W = line.shape
    pad = np.zeros((H + 2, W + 2), bool)
    pad[1:-1, 1:-1] = line
    # two checkerboard passes: neighbouring pixels are never dropped together
    for parity in (0, 1):
        s = ((ys + xs) & 1) == parity
        y, x = ys[s] + 1, xs[s] + 1
        u, d, l, r = pad[y + 1, x], pad[y - 1, x], pad[y, x - 1], pad[y, x + 1]
        ul, ur, dl, dr = pad[y + 1, x - 1], pad[y + 1, x + 1], pad[y - 1, x - 1], pad[y - 1, x + 1]
        corner = ((u & l & ~d & ~r & ~ul & ~dr) | (u & r & ~d & ~l & ~ur & ~dl)
                  | (d & l & ~u & ~r & ~dl & ~ur) | (d & r & ~u & ~l & ~dr & ~ul))
        pad[y[corner], x[corner]] = False
    keep[:] = pad[1:-1, 1:-1]
    return keep


# ---------------------------------------------------------------- 2. colour tweaks and shading
def adjust(lab, valid, brightness=0.0, contrast=1.0, saturation=1.0, shade=None):
    out = lab.astype(np.float32).copy()
    if shade is not None:
        out[..., 0] *= shade
        out[..., 1:] *= (0.5 + 0.5 * shade)[..., None]
    if valid.any():
        mid = float(out[..., 0][valid].mean())
        out[..., 0] = (out[..., 0] - mid) * contrast + mid + brightness * 0.35
    out[..., 0] = np.clip(out[..., 0], 0.0, 1.0)
    out[..., 1:] *= saturation
    return out


# ---------------------------------------------------------------- 3. palette
def _rescue(Y, cnt, w, C, rare):
    """Small spots that look nothing like the palette get their own slot; the two most similar slots merge for it."""
    limit = 0.20 - 0.14 * rare
    least = max(6.0, cnt.sum() * 0.0004) * (1.5 - rare)
    skip = np.zeros(len(Y), bool)
    changed = False
    for _ in range(2 * len(C)):
        dist = (Y ** 2).sum(1)[:, None] - 2 * Y @ C.T + (C ** 2).sum(1)
        err = np.sqrt(np.maximum(dist.min(1), 0.0))
        bad = (err > limit) & ~skip
        if cnt[bad].sum() < least:
            break
        seed = np.argmax(np.where(bad, err * np.sqrt(cnt), 0.0))
        group = bad & (((Y - Y[seed]) ** 2).sum(1) < limit ** 2)
        if cnt[group].sum() < least:                          # a few stray pixels are not worth a colour
            skip |= group
            continue
        size = np.bincount(dist.argmin(1), w, len(C)) + 1e-9
        gap = ((C[:, None] - C[None]) ** 2).sum(2)
        cost = gap * size[:, None] * size[None] / (size[:, None] + size[None])
        np.fill_diagonal(cost, np.inf)
        i, j = np.unravel_index(np.argmin(cost), cost.shape)
        if gap[i, j] >= err[seed] ** 2:                       # the palette is already spread wider than that
            break
        C[i] = (C[i] * size[i] + C[j] * size[j]) / (size[i] + size[j])
        C[j] = np.average(Y[group], 0, cnt[group])
        changed = True
    return changed


def build_palette(colors, K, rare=0.5, iters=16):
    """Weighted k-means in OKLab. `rare` gives small but different colours (blood, eyes, trims) their own slots."""
    K = int(K)
    step = np.array([0.006, 0.004, 0.004])
    q = np.round(colors / step).astype(np.int64)
    q -= q.min(0)
    m = q.max(0) + 1
    _u, inv, cnt = np.unique((q[:, 0] * m[1] + q[:, 1]) * m[2] + q[:, 2], return_inverse=True, return_counts=True)
    inv = inv.ravel()
    X = np.stack([np.bincount(inv, colors[:, i].astype(np.float64)) for i in range(3)], 1) / cnt[:, None]
    if len(X) <= K:
        return X[np.argsort(X[:, 0])]
    w = cnt.astype(np.float64) ** (1.0 - 0.55 * rare)
    scale = np.array([1.0, 1.0 + 1.6 * rare, 1.0 + 1.6 * rare])
    Y = X * scale
    C = np.empty((K, 3))
    C[0] = Y[np.argmin(((Y - np.average(Y, 0, w)) ** 2).sum(1))]
    d2 = ((Y - C[0]) ** 2).sum(1)
    for i in range(1, K):                                     # deterministic spread-out start: no flicker between runs
        C[i] = Y[np.argmax(d2 * w)]
        d2 = np.minimum(d2, ((Y - C[i]) ** 2).sum(1))
    for _ in range(iters):
        dist = (Y ** 2).sum(1)[:, None] - 2 * Y @ C.T + (C ** 2).sum(1)
        lab_ = dist.argmin(1)
        ws = np.bincount(lab_, w, K)
        new = np.stack([np.bincount(lab_, w * Y[:, i], K) for i in range(3)], 1) / np.maximum(ws, 1e-12)[:, None]
        empty = ws <= 0
        if empty.any():                                       # reuse idle slots where the error is largest
            err = dist.min(1) * w
            new[empty] = Y[np.argsort(-err)[:empty.sum()]]
        if np.abs(new - C).max() < 1e-5:
            C = new
            break
        C = new
    if rare > 0 and K >= 4 and _rescue(Y, cnt.astype(np.float64), w, C, rare):
        for _ in range(3):                                    # let the neighbours settle around the new colours
            near = ((Y ** 2).sum(1)[:, None] - 2 * Y @ C.T + (C ** 2).sum(1)).argmin(1)
            ws = np.bincount(near, w, K)
            new = np.stack([np.bincount(near, w * Y[:, i], K) for i in range(3)], 1)
            C = np.where(ws[:, None] > 0, new / np.maximum(ws, 1e-12)[:, None], C)
    C = C / scale
    return C[np.argsort(C[:, 0])]


def snap_15bit(srgb):
    """PlayStation colours: 5 bits per channel."""
    return np.round(np.clip(srgb, 0, 1) * 31.0) / 31.0


# ---------------------------------------------------------------- 4. pixels -> palette
def bayer(n):
    m = np.array([[0]])
    while m.shape[0] < n:
        m = np.block([[4 * m, 4 * m + 2], [4 * m + 3, 4 * m + 1]])
    return (m + 0.5) / m.size


def quantize(lab, valid, pal, dither=0, amount=0.6, solid=None):
    """Nearest palette colour, or an ordered-dither mix of the two palette colours that fit best."""
    H, W = valid.shape
    idx = np.zeros((H, W), np.int32)
    X = lab[valid].astype(np.float32)
    C = np.asarray(pal, np.float32)
    if len(X) == 0:
        return idx
    cc = (C ** 2).sum(1)
    near = np.empty(len(X), np.int32)
    for s in range(0, len(X), 200_000):
        near[s:s + 200_000] = (cc - 2 * X[s:s + 200_000] @ C.T).argmin(1)
    res = near.copy()
    if dither and amount > 0 and len(C) > 1:
        ys, xs = np.nonzero(valid)
        B = bayer(int(dither))[ys % dither, xs % dither]
        flat = np.zeros(len(X), bool) if solid is None else solid[valid]
        order = np.argsort(near, kind='stable')
        edges = np.searchsorted(near[order], np.arange(len(C) + 1))
        for c in range(len(C)):
            g = order[edges[c]:edges[c + 1]]
            if len(g) == 0:
                continue
            D = C - C[c]
            dd = (D ** 2).sum(1)
            dd[c] = 1.0
            proj = (X[g] - C[c]) @ D.T
            t = np.clip(proj / dd, 0.0, 0.5)
            err = -2 * t * proj + t * t * dd + 0.12 * t * dd   # the last term avoids mixing very different colours
            err[:, c] = 0.0
            o = err.argmin(1)
            tt = t[np.arange(len(g)), o]
            tt = 0.5 - (0.5 - tt) / max(amount, 1e-3)
            pick = (o != c) & (B[g] < tt) & ~flat[g]
            res[g[pick]] = o[pick]
    idx[valid] = res
    return idx


def remove_orphans(idx, valid, pal, limit=0.06):
    """Single pixels that match none of their neighbours take the neighbours' colour, unless they stand out on purpose."""
    H, W = idx.shape
    nb = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
    N = np.stack([_shift(np.where(valid, idx, -1), dy, dx, -1) for dy, dx in nb])
    lone = valid & ~((N == idx) & (N >= 0)).any(0) & ((N[:4] >= 0).sum(0) >= 3)
    ys, xs = np.nonzero(lone)
    if len(ys) == 0:
        return idx
    out = idx.copy()
    M = N[:, ys, xs].T
    votes = ((M[:, :, None] == M[:, None, :]).sum(2)) * (M >= 0)
    best = M[np.arange(len(M)), votes.argmax(1)]
    close = np.sqrt(((pal[best] - pal[idx[ys, xs]]) ** 2).sum(1)) < limit
    out[ys[close], xs[close]] = best[close]
    return out


def pad(idx, valid, n):
    """Repeats the border pixels outwards, so seams never show the background."""
    out, known = idx.copy(), valid.copy()
    for _ in range(int(n)):
        if known.all():
            break
        fresh = np.zeros_like(known)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            k = _shift(known, dy, dx, False) & ~known & ~fresh
            if k.any():
                out[k] = _shift(out, dy, dx, 0)[k]
                fresh |= k
        known |= fresh
    if valid.any() and not known.all():
        out[~known] = np.bincount(idx[valid]).argmax()
    return out


def as_8bit(srgb, psx=False):
    c = np.clip(np.asarray(srgb, np.float64), 0, 1)
    return np.round((snap_15bit(c) if psx else c) * 255.0) / 255.0


def auto_colors(colors, K, rare, psx):
    """K different 8-bit colours: near duplicates merge after rounding, so ask for a few more until the count fits."""
    best, ask = None, K
    for _ in range(4):
        c = np.unique(as_8bit(oklab_to_srgb(build_palette(colors, ask, rare)), psx), axis=0)
        if best is None or len(best) < len(c) <= K:
            best = c
        if len(best) >= K or len(c) > K:
            break
        ask += K - len(c)
    lab = srgb_to_oklab(best.astype(np.float32))
    return best[np.argsort(lab[:, 0])]


# ---------------------------------------------------------------- everything together
def pixelize(cells, colors=32, lines=0.5, clean=False, rare=0.5, dither=0, amount=0.6, orphans=False,
             brightness=0.0, contrast=1.0, saturation=1.0, shade=None, palette=None, match=None, psx=False, padding=8):
    """`cells` comes from reduce_cells(). Returns (rgb (H, W, 3) sRGB 0..1, used colours sRGB, valid mask).
    With a fixed `palette`, `match` holds the colours its entries were made from: pixels are matched to those,
    so editing a palette entry recolours exactly the pixels that had it."""
    low, valid, line = compose(cells, lines, clean)
    if not valid.any():
        return np.zeros(low.shape, np.float32), np.zeros((1, 3)), valid
    low = adjust(low, valid, brightness, contrast, saturation, shade)
    if palette is None:
        rgb = auto_colors(low[valid], int(colors), rare, psx)
        match = rgb
    else:
        rgb = as_8bit(palette, psx)
        match = rgb if match is None or len(match) != len(rgb) else np.clip(np.asarray(match, np.float64), 0, 1)
    pal = srgb_to_oklab(match.astype(np.float32)).astype(np.float64)
    idx = quantize(low, valid, pal, dither, amount, line)
    if orphans and not dither:
        idx = remove_orphans(idx, valid, pal)
    used = rgb[np.unique(idx[valid])]
    return rgb[pad(idx, valid, padding)].astype(np.float32), np.unique(used, axis=0), valid
