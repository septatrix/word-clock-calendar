"""Estimate the touch signal of one key with a small electrostatic field solver (needs numpy and scipy).

Model: one 12 mm cell, repeated in all directions. Front: floating gold pad and rings, grounded copper around them.
Back: transmitter and receiver half behind the pad. The LED board is a grounded plane 3 mm behind.
A finger is modelled as a ground connection of the pad and its rings.

usage: python3 simulate_key.py [board thickness in mm ...]
"""
import sys

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sl

from design import BANDS, ELECTRODE, GAP, HALF_GAP, OUTER, PAD_EDGE, PITCH, hexagon

EPS0, ER = 8.854e-3, 4.5                                       # pF/mm
H = 0.1                                                        # grid, mm


def inside(X, Y, a):
    h, (w, _) = hexagon(0, 0, a)[1][1], hexagon(0, 0, a)[0]
    return (abs(Y) <= h + 1e-9) & (abs(X) <= w - abs(Y) * np.tan(np.radians(30)) + 1e-9)


def solve(thick, electrode, touched):
    n = round(PITCH / H)
    x = (np.arange(n) + 0.5) * H - PITCH / 2
    X, Y = np.meshgrid(x, x, indexing="ij")
    k = max(5, round(thick / 0.12))
    below = -np.cumsum([0.1, 0.15, 0.25, 0.4, 0.5, 0.5, 0.5, GAP - 2.4])[::-1]
    above = thick + np.cumsum([0.1, 0.15, 0.25, 0.4, 0.6, 1.0, 1.5, 2.0])
    z = np.concatenate([below, np.linspace(0, thick, k + 1), above])
    nz, back, front = len(z), len(below), len(below) + k
    # 0 = free; 1 ground, 2 transmitter, 3 receiver, 4 pad, 5... rings
    mark = np.zeros((n, n, nz), int)
    mark[:, :, 0] = 1
    e = inside(X, Y, electrode)
    mark[:, :, back][e & (X < -HALF_GAP / 2)] = 2
    mark[:, :, back][e & (X > HALF_GAP / 2)] = 3
    f = np.where(inside(X, Y, OUTER + 0.15), 0, 1)
    f[inside(X, Y, PAD_EDGE)] = 4
    a = PAD_EDGE
    for kind, w in BANDS:
        if kind == "gold":
            mid = a + w / 2                                    # at least one grid cell wide
            f[inside(X, Y, mid + max(w, H) / 2) & ~inside(X, Y, mid - max(w, H) / 2)] = 5      # joined at the tips
        a += w
    if touched:
        f[f >= 4] = 1
    mark[:, :, front] = f
    # every floating conductor is a single unknown
    dof = -np.ones(mark.shape, int)
    free = mark == 0
    dof[free] = np.arange(free.sum())
    m = free.sum()
    for c in (4, 5):
        if (mark == c).any():
            dof[mark == c] = m
            m += 1
    fixed = np.zeros(mark.shape)
    fixed[mark == 2] = 1.0
    idx = np.arange(mark.size).reshape(mark.shape)
    dz = np.diff(z)
    er = np.where((z[:-1] >= -1e-9) & (z[1:] <= thick + 1e-9), ER, 1.0)
    A, B, G = [], [], []
    A.append(idx[:, :, :-1].ravel()), B.append(idx[:, :, 1:].ravel())
    G.append(np.broadcast_to(er * H * H / dz, (n, n, nz - 1)).ravel())
    side = np.zeros(nz)
    side[:-1] += er * dz / 2
    side[1:] += er * dz / 2
    for ax in (0, 1):
        A.append(idx.ravel()), B.append(np.roll(idx, -1, ax).ravel()), G.append(np.broadcast_to(side, mark.shape).ravel())
    A, B, G = map(np.concatenate, (A, B, G))
    d, v = dof.ravel(), fixed.ravel()
    rows, cols, vals, rhs = [], [], [], np.zeros(m)
    for p, q in ((A, B), (B, A)):
        i = d[p] >= 0
        rows.append(d[p][i]), cols.append(d[p][i]), vals.append(G[i])
        j = i & (d[q] >= 0)
        rows.append(d[p][j]), cols.append(d[q][j]), vals.append(-G[j])
        j = i & (d[q] < 0)
        np.add.at(rhs, d[p][j], G[j] * v[q][j])
    M = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(m, m))
    D = 1 / M.diagonal()
    u, info = sl.cg(M, rhs, rtol=1e-7, maxiter=5000, M=sp.diags(D))
    assert info == 0
    pot = np.where(d >= 0, u[np.maximum(d, 0)], v)
    rx, tx = mark.ravel() == 3, mark.ravel() == 2
    flow = G * (pot[A] - pot[B])
    return (EPS0 * (flow[rx[B]].sum() - flow[rx[A]].sum()), EPS0 * (flow[tx[A]].sum() - flow[tx[B]].sum()))


if __name__ == "__main__":
    print("board    electrode  untouched   touched   change   electrode to everything")
    for t in [float(a) for a in sys.argv[1:]] or [0.8]:
        for e in (ELECTRODE,):
            c0, own = solve(t - 0.07, e, False)
            c1, _ = solve(t - 0.07, e, True)
            print(f"{t:.1f} mm   {e:.2f} mm    {c0:.3f} pF   {c1:.3f} pF   {100 * (c1 / c0 - 1):+.0f} %    {own:.2f} pF")
