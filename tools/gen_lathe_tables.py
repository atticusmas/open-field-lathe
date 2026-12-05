#!/usr/bin/env python3
"""gen_lathe_tables.py: lathe_tables.h from the network (tools/pultec_net.py).

lathe 2: two joint groups of two trapezoidal-SVF sections each, LC (low boost, low atten, high atten) and PK (the high
peak given the high atten), tabulated over the knobs (see "lathe 2" below) from the network's exact poles and zeros.
The sound interpolates the coefficients between the grid's points; the page computes its curve from the same
coefficients (lathe_mag.h). The tables are held to the whole network over random settings (worst under 1 dB).

  python3 -I tools/gen_lathe_tables.py      writes lathe_tables.h, tests/tables.npz and fit-errors.json (8 processes)
Needs numpy (a Python with numpy and PIL).
"""
import sys, os, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pultec_net as P, vfit

FS = 44100.0
MS = 8                                                     # m0..m2 in Q(31 - MS)
GRID = 21                                                  # knob values 0, 5 .. 100
WIDTHS = 11                                                # bandwidth 0 .. 10
K = 61                                                     # the page's curve: x = 8 i, 20 Hz .. 20 kHz
FIT_F = np.geomspace(8, 21000, 260)
CHECK_F = np.geomspace(20, 20000, 240)
CURVE_F = 20.0 * 1000.0 ** (np.arange(K) * 8 / 480.0)
PASS = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)                      # a section that passes (a's of g = 0)
ONE31 = 2 ** 31


def db(h):
    return 20 * np.log10(np.maximum(np.abs(h), 1e-12))


REF_F = np.geomspace(15, 20500, 160)                       # where the digital sections are held to the network


def h_ref(h):
    """the response at FIT_F taken to REF_F (log-frequency interpolation of dB and phase is enough: dB only is used)"""
    return 10 ** (np.interp(np.log(REF_F), np.log(FIT_F), db(h)) / 20)


def sections_of(h, order, n_sec):
    """a response h at FIT_F fitted with `order` poles, as n_sec SVF sections (padded with passes), low w0 first"""
    if np.max(np.abs(db(h))) < 1e-4:
        return [PASS] * n_sec, 0.0
    s = 2j * np.pi * FIT_F
    w = 1.0 / np.maximum(np.abs(h), 1e-3)                  # relative error
    z, p, g = vfit.fit(s, h, order, iters=40, weight=w)
    zq, pq = vfit.pair_roots(z), vfit.pair_roots(p)
    if len(zq) < len(pq):
        zq += [np.array([0.0, 0.0, 1.0])] * (len(pq) - len(zq))
    secs = []
    pq_sorted = sorted(range(len(pq)), key=lambda i: abs(pq[i][-1]) if pq[i][0] else pq[i][-1] ** 2)
    zq_sorted = sorted(range(len(zq)), key=lambda i: abs(zq[i][-1]) if zq[i][0] else zq[i][-1] ** 2)
    for n, (ip, iz) in enumerate(zip(pq_sorted, zq_sorted)):
        num = np.array(zq[iz], float) * (g if n == 0 else 1.0)
        co, w0, k = vfit.svf_from_analog(num, pq[ip], FS)
        secs.append(tuple(co))
    while len(secs) < n_sec:
        secs.append(PASS)
    ref = db(h_ref(h))
    if np.max(np.abs(db(np.prod([vfit.svf_response(c, REF_F, FS) for c in secs], axis=0)) - ref)) > 0.05:
        secs = vfit.refine(secs, REF_F, ref, FS)
    return balance(secs), None


def cancel(a, b, tol=1e-6):
    """the roots of a and of b with the ones they share taken out of both"""
    a, b = list(a), list(b)
    for x in list(a):
        k = [i for i, y in enumerate(b) if abs(x - y) <= tol * max(1.0, abs(x))]
        if k:
            a.remove(x); b.pop(k[0])
    return np.array(a), np.array(b)


def low_sections(lf, lb, la, z0, p0):
    if lb == 0 and la == 0:
        return [PASS, PASS]
    z, p = P.poles_zeros(lb=lb, la=la, lf=lf)
    num = np.concatenate([z, p0]); den = np.concatenate([p, z0])
    num, den = cancel(num, den)
    # roots far above the band (a pole and a zero that nearly cancel, from the near-shorts of a pot at its end) act in
    # the band as a constant, which the gain at 1 kHz below takes in: left out, in pairs
    far = 2 * np.pi * 60000.0
    num = num[np.abs(num) < far]; den = den[np.abs(den) < far]
    num = num[np.argsort(np.abs(num))]; den = den[np.argsort(np.abs(den))]
    assert len(num) == len(den) and len(num) <= 4, (lf, lb, la, num, den)
    secs = []
    for k in range(0, len(num), 2):
        zz, pp = num[k:k + 2], den[k:k + 2]
        nq, dq = np.real(np.poly(zz)), np.real(np.poly(pp))
        if len(pp) == 1:
            nq, dq = np.array([0.0, nq[0], nq[1]]), np.array([0.0, 1.0, dq[1]])
        co, w0, kk = vfit.svf_from_analog(nq, dq, FS)
        secs.append(tuple(co))
    # the constant: the cascade held to the ratio at 1 kHz
    h = np.prod([vfit.svf_response(c, [1000.0], FS) for c in secs], axis=0)[0]
    g = abs(P.ratio([1000.0], lb=lb, la=la, lf=lf)[0]) / abs(h)
    secs[0] = secs[0][:3] + tuple(x * g for x in secs[0][3:])
    while len(secs) < 2:
        secs.append(PASS)
    return balance(secs)


def fit_mix(co, ref_db):
    """one section's m0..m2 least-squared to ref_db at REF_F, its filter (a1..a3) kept"""
    from scipy.optimize import least_squares
    a1, a2, a3 = co[:3]
    r = least_squares(lambda m: db(vfit.svf_response((a1, a2, a3, m[0], m[1], m[2]), REF_F, FS)) - ref_db,
                      np.array(co[3:], float), method='lm')
    return (a1, a2, a3) + tuple(r.x)


def balance(secs):
    """two live sections: their constant gain shared so that each section's largest gain is the same. The cascade is
    unchanged, and no section runs far louder than the sound inside. With the low table fitted by continuation the
    sections' shapes, and so this split, change smoothly from one entry to the next (the split is held to that by the
    midpoint check)"""
    live = [i for i, c in enumerate(secs) if c[1] != 0]
    if len(live) < 2:
        return secs
    f = np.geomspace(5, 22000, 300)
    g = [np.max(np.abs(vfit.svf_response(secs[i], f, FS))) for i in live]
    c = np.sqrt(g[1] / g[0])
    out = list(secs)
    a, b = out[live[0]], out[live[1]]
    out[live[0]] = a[:3] + tuple(x * c for x in a[3:])
    out[live[1]] = b[:3] + tuple(x / c for x in b[3:])
    return out


SECTION_GAIN_MOST = 40.0                                   # 32 dB: inside LT_HEAD's 36 dB of head room


def quant(co):
    a1, a2, a3, m0, m1, m2 = co
    if a2 != 0:
        gm = np.max(np.abs(vfit.svf_response(co, np.geomspace(5, 22000, 300), FS)))
        assert gm <= SECTION_GAIN_MOST, ('a section louder than the head room', gm, co)
    q = lambda x, sh: int(np.clip(np.round(x * 2 ** (31 - sh)), -ONE31, ONE31 - 1))
    for m in (m0, m1, m2):
        assert abs(m) < 2 ** MS - 1, ('m out of range', co)
    return [q(a1, 0), q(a2, 0), q(a3, 0), q(m0, MS), q(m1, MS), q(m2, MS)]


def unquant(c):
    return (c[0] / ONE31, c[1] / ONE31, c[2] / ONE31, c[3] / 2 ** (31 - MS), c[4] / 2 ** (31 - MS), c[5] / 2 ** (31 - MS))


def resp(qsecs, f):
    h = np.ones(len(f), complex)
    for c in qsecs:
        h *= vfit.svf_response(unquant(c), f, FS)
    return h


def knob(i):
    return i * 5 / 100.0


# ---- lathe 2: two joint groups, each a fourth-order "tap" structure
#
#   LC  the low boost, the low atten and the high atten together: H(lb, la, ha) / H(flat)
#   PK  the high peak given the high atten: H(hb, bw, ha) / H(ha)
# The sound is LC x PK. Each group is two trapezoidal SVFs in a row, the second fed by the first's low-pass output,
# and five taps: y = c0 x + c1 v1a + c2 v2a + c3 v1b + c4 v2b. Its poles are the network's own (the exact poles of
# the ratio from the MNA pencil, matched to z = e^(pT)), the higher pair in the first SVF; its zeros are never
# grouped at all: the taps make the whole numerator, found by a linear least-squares on the response (complex) and
# then polished in dB. So neighbouring entries differ only as the network's poles and response move, and their
# words interpolate. (Sections that each held two of the zeros swapped them between neighbours wherever two roots
# passed each other: tables of that kind were up to 38 dB wrong between entries, lathe 2's first tries.)
# A pot at 0 takes away a pole; an entry with a knob at 0 keeps the poles of the entry one step up and fits its
# taps, so the structure is the same across the cell.

GL = [0, 5, 10, 15, 20, 30, 40, 50, 60, 70, 80, 90, 100]   # the boosts' and the low atten's grid (finer near 0)
GH = [0, 10, 20, 40, 60, 80, 100]                          # the high atten's grid
WAYS = {w: [int(round(r * 65536 / w)) for r in range(w + 1)] for w in (5, 10, 20)}
TAPS = 5
WORDS = 11                                                 # a1 a2 a3 b1 b2 b3 c0 c1 c2 c3 c4
FIT2 = np.geomspace(15, 20500, 200)
ZINV = np.exp(-2j * np.pi * FIT2 / FS)
PASS_GROUP = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0)


def _groups(roots):
    """poles into groups of two: a complex pair always one group; the real ones by size, two by two; the groups in
    order of their smallest pole"""
    roots = list(roots)
    pairs, reals, used = [], [], [False] * len(roots)
    for i, r in enumerate(roots):
        if used[i]:
            continue
        used[i] = True
        if abs(r.imag) > 1e-9 * max(1.0, abs(r)):
            j = min((k for k in range(len(roots)) if not used[k]), key=lambda k: abs(roots[k] - np.conj(r)))
            used[j] = True
            pairs.append([r, roots[j]])
        else:
            reals.append(r)
    reals.sort(key=abs)
    groups = pairs + [reals[k:k + 2] for k in range(0, len(reals), 2)]
    groups.sort(key=lambda g: min(abs(x) for x in g))
    return groups


def _svf_of_roots(r):
    al1 = -(r[0] + r[1]).real; al2 = (r[0] * r[1]).real   # z^2 + al1 z + al2
    a3 = (al1 + al2 + 1) / 4; a1 = (al2 + 1 - al1) / 4
    return (a1, float(np.sqrt(max(a1 * a3, 0.0))), a3)


def group_basis(a, b, zinv=ZINV):
    a1, a2, a3 = a; b1, b2, b3 = b
    Aa = 1 + (2 * a3 - 2 * a1) * zinv + (2 * a1 + 2 * a3 - 1) * zinv ** 2
    Ab = 1 + (2 * b3 - 2 * b1) * zinv + (2 * b1 + 2 * b3 - 1) * zinv ** 2
    BPa = a2 * (1 - zinv ** 2) / Aa; LPa = a3 * (1 + zinv) ** 2 / Aa
    BPb = b2 * (1 - zinv ** 2) / Ab; LPb = b3 * (1 + zinv) ** 2 / Ab
    return np.stack([np.ones_like(zinv), BPa, LPa, LPa * BPb, LPa * LPb], 1)


def group_resp(w, f):
    zinv = np.exp(-2j * np.pi * np.asarray(f, float) / FS)
    return group_basis(tuple(w[0:3]), tuple(w[3:6]), zinv) @ np.asarray(w[6:11], float)


def group_design(kw, base, poles_kw=None):
    """one group's 11 words: H(kw) / H(base) (base None: flat), with the poles of poles_kw's ratio when given"""
    from scipy.optimize import least_squares
    flat = {k: kw[k] for k in ('lf', 'hf', 'cf') if k in kw}
    pk = poles_kw or kw
    pb = (base if base is not None else flat) if poles_kw is None else \
        ({k: poles_kw[k] for k in ('ha', 'hf', 'cf') if k in poles_kw} if base is not None else flat)
    z, p = P.poles_zeros(**pk)
    z0, p0 = P.poles_zeros(**pb)
    num, den = cancel(np.concatenate([z, p0]), np.concatenate([p, z0]))
    den = den[np.abs(den) < 2 * np.pi * 60000.0]
    groups = _groups(den)[::-1]                          # the higher poles first
    assert len(groups) <= 2, (kw, den)
    while len(groups) < 2:
        groups.append([])
    secs = []
    for g in groups:
        if not g:
            secs.append((1.0, 0.0, 0.0)); continue
        r = np.exp(np.array(g) / FS)
        if len(g) == 1:
            r = np.array([r[0], np.exp(-2 * np.pi * 20000.0 / FS)])
        secs.append(_svf_of_roots(r))
    tgt = P.ratio(FIT2, **kw) / (P.ratio(FIT2, **base) if base is not None else 1.0)
    B = group_basis(secs[0], secs[1]); wgt = 1 / np.abs(tgt)
    A = np.vstack([(B * wgt[:, None]).real, (B * wgt[:, None]).imag]); y = np.concatenate([(tgt * wgt).real, (tgt * wgt).imag])
    c, *_ = np.linalg.lstsq(A, y, rcond=None)
    td = db(tgt)
    r = least_squares(lambda x: db(B @ x) - td, c, method='lm')
    return tuple(secs[0]) + tuple(secs[1]) + tuple(r.x)


def qgroup(w):
    q31 = lambda x: int(np.clip(np.round(x * 2 ** 31), -ONE31, ONE31 - 1))
    qm = lambda x: int(np.clip(np.round(x * 2 ** (31 - MS)), -ONE31, ONE31 - 1))
    for x in w[6:]:
        assert abs(x) < 2 ** MS - 1, ('a tap out of range', w)
    return [q31(x) for x in w[:6]] + [qm(x) for x in w[6:]]


def unq(q):
    return [x / 2 ** 31 for x in q[:6]] + [x / 2 ** (31 - MS) for x in q[6:]]


def lc_entry(args):
    lf, cf, i, j, k = args
    kw = dict(lb=GL[i] / 100, la=GL[j] / 100, ha=GH[k] / 100, lf=lf, cf=cf)
    if i == j == k == 0:
        return None
    pk = None
    if min(i, j, k) == 0:
        pk = dict(lb=GL[max(i, 1)] / 100, la=GL[max(j, 1)] / 100, ha=GH[max(k, 1)] / 100, lf=lf, cf=cf)
    return group_design(kw, None, pk)


def pk_entry(args):
    hf, b, cf, i, k = args
    if i == 0:
        return None
    kw = dict(hb=GL[i] / 100, bw=b / 10, ha=GH[k] / 100, hf=hf, cf=cf)
    pk = dict(hb=GL[i] / 100, bw=b / 10, ha=GH[1] / 100, hf=hf, cf=cf) if k == 0 else None
    return group_design(kw, dict(ha=GH[k] / 100, hf=hf, cf=cf), pk)


# ---- the sound's interpolation, as lathe_dsp.h does it, in Python's integers (the random check runs this)

def mulf_i(a, b):
    return (a * b) >> 31


def lerp_i(a, b, t):
    if t == 0:
        return a
    if t >= 65536:
        return b
    return a + mulf_i(b - a, t << 15)


def grid_i(v, pts):
    v = min(max(int(v), 0), 100)
    i = 0
    while i < len(pts) - 2 and v >= pts[i + 1]:
        i += 1
    w = pts[i + 1] - pts[i]
    return i, WAYS[w][v - pts[i]]


def lerp_w(x, y, t):
    return [lerp_i(a, b, t) for a, b in zip(x, y)]


def coefs_i(LC, PK, v, lf, hf, bw, cf):
    """both groups' integer words for knob values v (0..100 each) and switch indices"""
    ib, tb = grid_i(v[0], GL); ic, tc = grid_i(v[1], GL); ia, ta = grid_i(v[3], GH); ih, th = grid_i(v[2], GL)
    L = lambda i, j, k: LC[lf][cf][i][j][k].tolist()
    c = lambda di, dj: lerp_w(L(ib + di, ic + dj, ia), L(ib + di, ic + dj, ia + 1), ta)
    lc = lerp_w(lerp_w(c(0, 0), c(0, 1), tc), lerp_w(c(1, 0), c(1, 1), tc), tb)
    K = lambda i, k: PK[hf][bw][cf][i][k].tolist()
    pk = lerp_w(lerp_w(K(ih, ia), K(ih, ia + 1), ta), lerp_w(K(ih + 1, ia), K(ih + 1, ia + 1), ta), th)
    return lc, pk


def resp2(groups, f):
    h = np.ones(len(f), complex)
    for g in groups:
        h *= group_resp(unq(g), f)
    return h


def main():
    from multiprocessing import Pool
    import time
    t0 = time.time()
    NL, NH = len(GL), len(GH)
    LC = np.zeros((4, 3, NL, NL, NH, WORDS), np.int64)
    PK = np.zeros((7, WIDTHS, 3, NL, NH, WORDS), np.int64)
    lc_args = [(lf, cf, i, j, k) for lf in P.LF for cf in P.CF for i in range(NL) for j in range(NL) for k in range(NH)]
    pk_args = [(hf, b, cf, i, k) for hf in P.HF for b in range(WIDTHS) for cf in P.CF for i in range(NL) for k in range(NH)]
    with Pool(int(os.environ.get('LATHE_PROCS', '8'))) as pool:
        for a, w in zip(lc_args, pool.map(lc_entry, lc_args, chunksize=32)):
            if w is not None:
                LC[P.LF.index(a[0]), P.CF.index(a[1]), a[2], a[3], a[4]] = qgroup(w)
        print('LC done (%d entries), %.0f s' % (len(lc_args), time.time() - t0), flush=True)
        for a, w in zip(pk_args, pool.map(pk_entry, pk_args, chunksize=32)):
            if w is not None:
                PK[P.HF.index(a[0]), a[1], P.CF.index(a[2]), a[3], a[4]] = qgroup(w)
        print('PK done (%d entries), %.0f s' % (len(pk_args), time.time() - t0), flush=True)
    ONE_M = int(round(2 ** (31 - MS)))
    for x in range(4):
        for y in range(3):
            LC[x, y, 0, 0, 0] = list(LC[x, y, 1, 1, 1, :6]) + [ONE_M, 0, 0, 0, 0]
    for x in range(7):
        for b in range(WIDTHS):
            for y in range(3):
                for k in range(NH):
                    PK[x, b, y, 0, k] = list(PK[x, b, y, 1, k, :6]) + [ONE_M, 0, 0, 0, 0]
    for T in (LC, PK):                                    # a lerp's difference must stay inside a word
        for ax in range(-4, -1):
            assert np.max(np.abs(np.diff(T, axis=ax))) < 2 ** 31
    rng = np.random.default_rng(1203)
    errs = []
    cases = [[int(x) for x in rng.integers(0, 101, 4)] for _ in range(400)] + [[int(x) for x in rng.integers(0, 12, 4)] for _ in range(100)]
    for v in cases:
        lf, hf, cf = int(rng.integers(4)), int(rng.integers(7)), int(rng.integers(3)); bw = int(rng.integers(WIDTHS))
        g = coefs_i(LC, PK, v, lf, hf, bw, cf)
        got = db(resp2(g, CHECK_F))
        full = db(P.ratio(CHECK_F, lb=v[0] / 100, la=v[1] / 100, hb=v[2] / 100, bw=bw / 10, ha=v[3] / 100, lf=P.LF[lf], hf=P.HF[hf], cf=P.CF[cf]))
        errs.append(float(np.max(np.abs(got - full))))
    e = np.array(errs)
    summary = {'whole_network_random': {'settings': len(e), 'median_db': float(np.median(e)), 'p90_db': float(np.percentile(e, 90)),
                                        'worst_db': float(e.max()), 'near_zero_worst_db': float(e[400:].max())},
               'tap_most': float(np.max(np.abs(np.concatenate([LC[..., 6:].ravel(), PK[..., 6:].ravel()]))) / 2 ** (31 - MS)),
               'seconds': time.time() - t0}
    print(json.dumps(summary, indent=1), flush=True)
    np.savez_compressed(os.path.join(HERE, '..', 'test', 'tables.npz'), LC=LC, PK=PK)
    json.dump(summary, open(os.path.join(HERE, '..', 'fit-errors.json'), 'w'), indent=1)
    assert e.max() < 1.0, ('the sound strays from the whole network', e.max())
    tube = tube_table()
    out = ['// Made by tools/gen_lathe_tables.py from tools/pultec_net.py: do not edit.', '#pragma once',
           'enum { LT_MSHIFT = %d, LT_NL = %d, LT_NH = %d, LT_WIDTHS = %d, LT_HEAD = %d, LT_TUBE_BITS = %d };' % (MS, NL, NH, WIDTHS, HEAD, TUBE_BITS)]
    def arr(name, ctype, a, dims):
        flat = ','.join(str(int(x)) for x in np.asarray(a).ravel())
        out.append('static const %s %s%s = {%s};' % (ctype, name, ''.join('[%d]' % d for d in dims), flat))
    arr('LT_GL', 'int', GL, (NL,))
    arr('LT_GH', 'int', GH, (NH,))
    arr('LT_W5', 'int', WAYS[5], (6,))
    arr('LT_W10', 'int', WAYS[10], (11,))
    arr('LT_W20', 'int', WAYS[20], (21,))
    arr('LT_LC', 'int', LC, LC.shape)
    arr('LT_PK', 'int', PK, PK.shape)
    arr('LT_TUBE', 'int', tube, (len(tube),))
    out.append(trig_text())
    open(os.path.join(HERE, '..', 'lathe_tables.h'), 'w').write('\n'.join(out) + '\n')


def trig_text():
    """the page's frequencies for lathe_mag.h: cos w, sin w, cos 2w, sin 2w, 1 - cos 2w, 1 + 2 cos w + cos 2w,
    2 sin w + sin 2w, each in Q28 (the small sums worked out here, not by subtraction on the unit)"""
    w = 2 * np.pi * CURVE_F / FS
    rows = np.stack([np.cos(w), np.sin(w), np.cos(2 * w), np.sin(2 * w), 2 * np.sin(w) ** 2, 1 + 2 * np.cos(w) + np.cos(2 * w),
                     2 * np.sin(w) + np.sin(2 * w), np.zeros_like(w)], axis=1)
    q = np.round(rows * 2 ** 28).astype(np.int64)
    return 'enum { LT_K = %d };\nstatic const int LT_TRIG[%d][8] = {%s};' % (K, K, ','.join(str(int(x)) for x in q.ravel()))


# ---- the tube stage: w (the sound at 1/8, Q31) -> the sound (Q31)
COLOUR = 0.004          # the second harmonic's term: 0.2 % at full scale, 0.05 % at -12 dBFS (as the manual's 0.15 % THD)
KNEE = 0.89             # where the soft limit begins, of full scale (about -1 dBFS)


def tube_curve(u):
    """u: the sound at its own level (1.0 full scale), any size; answers the made-up sound, held under 1.0"""
    y = u + COLOUR * (u * u)                             # a faint even colour (its DC is taken off after)
    a = np.abs(y)
    over = np.maximum(a - KNEE, 0)
    room = 1.0 - KNEE
    soft = KNEE + room * np.tanh(over / room)            # a soft knee to the top, slope 1 at the knee
    return np.sign(y) * np.where(a > KNEE, soft, a)


HEAD, TUBE_BITS = 6, 13


def tube_table():
    n = 1 << TUBE_BITS
    w = np.arange(n + 1) / (n / 2.0) - 1.0               # the index's w over -1 .. 1 (one past the end for interpolation)
    y = tube_curve(w * 2 ** HEAD)
    return np.clip(np.round(y * ONE31), -ONE31, ONE31 - 1).astype(np.int64)


def tube_only():
    import re
    p = os.path.join(HERE, '..', 'lathe_tables.h')
    text = open(p).read()
    tube = tube_table()
    text = re.sub(r'static const int LT_TUBE\[\d+\] = \{[^}]*\};', 'static const int LT_TUBE[%d] = {%s};' % (len(tube), ','.join(str(int(x)) for x in tube)), text)
    text = re.sub(r', LT_HEAD = \d+, LT_TUBE_BITS = \d+ \};', ' };', text)
    text = text.replace(' };', ', LT_HEAD = %d, LT_TUBE_BITS = %d };' % (HEAD, TUBE_BITS), 1)
    open(p, 'w').write(text)


if __name__ == '__main__':
    if '--tube-only' in sys.argv:
        tube_only()

    else:
        main()
