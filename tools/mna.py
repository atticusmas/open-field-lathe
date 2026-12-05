"""mna.py: a small modified-nodal-analysis solver for passive R, L, C networks driven by one voltage source.

A netlist is a list of (kind, node_a, node_b, value): kind 'R' (ohm), 'L' (henry), 'C' (farad). Node 0 is ground.
The source: an ideal voltage source between `src` and ground. `response(netlist, src, out, f)` answers the complex
transfer V(out) / V(src) at the frequencies f (Hz). `poles(...)` answers the network's natural frequencies (rad/s)
as the generalized eigenvalues of the MNA pencil (G + sC), used to check the order of a section.
"""
import numpy as np


def _index(netlist, src, out):
    nodes = sorted({n for _, a, b, _ in netlist for n in (a, b)} | {src, out})
    nodes = [n for n in nodes if n != 0]
    return {n: i for i, n in enumerate(nodes)}


def matrices(netlist, src, out):
    """G and C of the MNA system (with one extra row for the source and one per inductor), and the vector b"""
    idx = _index(netlist, src, out)
    n = len(idx)
    inductors = [e for e in netlist if e[0] == 'L']
    m = n + 1 + len(inductors)
    G = np.zeros((m, m)); C = np.zeros((m, m)); b = np.zeros(m)
    def stamp_g(a, bb, g, M):
        ia, ib = idx.get(a), idx.get(bb)
        if ia is not None: M[ia, ia] += g
        if ib is not None: M[ib, ib] += g
        if ia is not None and ib is not None: M[ia, ib] -= g; M[ib, ia] -= g
    k = n + 1
    for kind, a, bb, v in netlist:
        if kind == 'R': stamp_g(a, bb, 1.0 / v, G)
        elif kind == 'C': stamp_g(a, bb, v, C)
        elif kind == 'L':
            ia, ib = idx.get(a), idx.get(bb)
            if ia is not None: G[ia, k] += 1; G[k, ia] += 1
            if ib is not None: G[ib, k] -= 1; G[k, ib] -= 1
            C[k, k] -= v                                  # V(a) - V(b) - s L I = 0
            k += 1
        else: raise ValueError(kind)
    s = idx[src]                                          # the source: V(src) = 1, its current the unknown n
    G[s, n] += 1; G[n, s] += 1; b[n] = 1.0
    return G, C, b, idx


def response(netlist, src, out, f):
    G, C, b, idx = matrices(netlist, src, out)
    o = idx[out]
    h = np.empty(len(f), complex)
    for i, fi in enumerate(np.atleast_1d(f)):
        x = np.linalg.solve(G + 2j * np.pi * fi * C, b)
        h[i] = x[o]
    return h


def poles(netlist, src, out):
    import scipy.linalg
    G, C, b, idx = matrices(netlist, src, out)
    w = scipy.linalg.eigvals(G, -C)
    return np.sort_complex(w[np.isfinite(w)])
