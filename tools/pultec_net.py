"""pultec_net.py: the passive network of the 1950s tube program EQ (EQP-1A form), as read in
research/eq/pultec-references.md (the factory manual, the 1997 redraw of the original filter, the Vintage Windings
wiring guide and coil data), solved by nodal analysis. This is the reference the pack's tables are made from and
the tests hold the pack to.

The knobs are 0 .. 1 of their travel (the panel's 0 .. 10). Tapers (the manual's pot list): LF boost 10k audio,
LF atten 100k audio, HF boost 10k linear, HF atten 1k linear, bandwidth 2.5k linear; the audio taper as
R = (10^(2 x) - 1) / 99 of the whole (1 % at the start, 10 % at the middle). The coil's loss (not published) is taken
as 300 ohm in series, which brings the sharp peak to the manual's 18 dB. The LF atten caps bypass the 100k pot and
the 1k together, as in the original (the reading the research leans to).
"""
import numpy as np

LF = (20, 30, 60, 100)
LF_BOOST_C = {20: 1.83e-6, 30: 1.15e-6, 60: 0.55e-6, 100: 0.33e-6}
LF_ATTEN_C = {20: 68e-9, 30: 39e-9, 60: 20.2e-9, 100: 12e-9}
HF = (3, 4, 5, 8, 10, 12, 16)
HF_LC = {3: (18e-9, 156e-3), 4: (18e-9, 87.9e-3), 5: (15e-9, 67.5e-3), 8: (8.2e-9, 48.2e-3), 10: (8.2e-9, 31.4e-3),
         12: (5.6e-9, 31.4e-3), 16: (3.3e-9, 29.9e-3)}
CF = (5, 10, 20)
HF_ATTEN_C = {5: 288e-9, 10: 136e-9, 20: 68e-9}
COIL_R = 300.0


def audio(x):
    return (10 ** (2 * x) - 1) / 99


# The knobs' tapers: a knob's travel 0..1 to its pot's resistance fraction 0..1. lathe 1 used the manual's pots as
# they are (LF boost and atten audio, as audio() above; HF boost and atten linear): the low knobs then did almost
# nothing in their first half. lathe 2 (the owner, 2026-12-03: every knob does something across its whole travel, a
# full turn still the original's most) gives each knob the taper that makes its own measure move evenly in dB with
# the knob: the low boost's shelf at 20 Hz, the low atten's depth at the switch frequency (60 Hz), up to the manual's 17.5 dB, the high boost's peak
# (10 kHz, bandwidth 5), the high atten's depth at 16 kHz (10 kHz cut). At 0 and at 1 each is the pot's own end.
TAPER_NAME = 'even'
# The LF atten's most. The netlist as read gives -21.6 dB at the switch frequency (both placements of the atten caps
# alike), where the factory manual, and every later source that quotes it, gives 17.5 dB. No source gives more, and the
# research did not settle the netlist's difference (research/eq/lathe-design.md). lathe 2 holds the original's published
# figure: the atten knob's full turn stops at the pot's resistance that gives 17.5 dB at the switch frequency (60 Hz
# switch), which is about half of the 100k.
LA_MOST = 17.5
_EVEN = {}


def _measure(k, r):
    f20 = np.array([20.0])
    if k == 'lb':
        return 20 * np.log10(abs(_ratio_raw(f20, lb=r, lf=60)[0]))
    if k == 'la':
        return -20 * np.log10(abs(_ratio_raw(np.array([60.0]), la=r, lf=60)[0]))
    if k == 'hb':
        return np.max(20 * np.log10(np.abs(_ratio_raw(np.geomspace(7000, 14000, 40), hb=r, bw=0.5, hf=10))))
    return -20 * np.log10(abs(_ratio_raw(np.array([16000.0]), ha=r, cf=10)[0]))


def _even(k):
    if k not in _EVEN:
        rs = np.concatenate([[0.0], np.geomspace(1e-5, 1.0, 400)])
        m = np.array([_measure(k, r) for r in rs])
        m = np.maximum.accumulate(m)                       # monotone
        xs = np.linspace(0, 1, 201)
        top = LA_MOST if k == 'la' else m[-1]
        _EVEN[k] = (xs, np.interp(xs * top, m, rs))
    return _EVEN[k]


def pot(k, x):
    """knob k's travel x (0..1) as its pot's resistance fraction"""
    if TAPER_NAME == 'v1':
        return audio(x) if k in ('lb', 'la') else x
    xs, rs = _even(k)
    return float(np.interp(x, xs, rs))


def response(f, lb=0., la=0., hb=0., bw=0., ha=0., lf=60, hf=10, cf=20):
    """V(out) / V(source) of the network for knob travels 0..1 (through the tapers), at the frequencies f (Hz)"""
    return _response_raw(f, pot('lb', lb), pot('la', la), pot('hb', hb), bw, pot('ha', ha), lf, hf, cf)


def _response_raw(f, lb, la, hb, bw, ha, lf, hf, cf):
    """the same with the pots' resistance fractions"""
    f = np.atleast_1d(np.asarray(f, float))
    nodes = ['IN', 'W', 'M', 'N', 'A', 'X', 'O', 'F', 'H', 'K']
    ix = {n: i for i, n in enumerate(nodes)}
    n = len(nodes)
    G = np.zeros((n, n)); C = np.zeros((n, n)); Li = np.zeros((n, n))   # conductances, capacitances, 1/L
    def st(M, a, b, y):
        ia, ib = ix.get(a), ix.get(b)
        if ia is not None: M[ia, ia] += y
        if ib is not None: M[ib, ib] += y
        if ia is not None and ib is not None: M[ia, ib] -= y; M[ib, ia] -= y
    R = lambda a, b, r: st(G, a, b, 1.0 / max(r, 1e-3))
    Cc = lambda a, b, c: st(C, a, b, c)
    L = lambda a, b, l: st(Li, a, b, 1.0 / l)
    rs = 600.0                                          # the source, as a Norton current into IN
    R('IN', '0', rs); R('IN', '0', 620.0)
    R('IN', 'W', max((1 - hb) * 1e4, 1e-3)); R('W', 'A', max(hb * 1e4, 1e-3))
    c, l = HF_LC[hf]
    Cc('W', 'M', c); L('M', 'N', l); R('N', 'A', bw * 2500 + COIL_R)
    R('A', 'X', max(la * 1e5, 1e-3)); R('X', 'O', 1e3); Cc('A', 'O', LF_ATTEN_C[lf])
    R('O', 'F', 1e4)
    R('A', 'H', max((1 - ha) * 1e3, 1e-3)); R('H', 'F', max(ha * 1e3, 1e-3)); R('H', 'K', 75.0); Cc('K', 'F', HF_ATTEN_C[cf])
    R('F', '0', max(lb * 1e4, 1e-3)); Cc('F', '0', LF_BOOST_C[lf])
    R('O', '0', 43e3 / 4); Cc('O', '0', 270e-12 * 4)   # the interstage's secondary load, seen from O
    s = 2j * np.pi * f
    Y = G[None] + s[:, None, None] * C[None] + Li[None] / s[:, None, None]
    b = np.zeros(n, complex); b[ix['IN']] = 1.0 / rs
    v = np.linalg.solve(Y, np.broadcast_to(b, (len(f), n))[..., None])[..., 0]
    return v[:, ix['O']]


def ratio(f, **kw):
    """the network at these settings over the network flat (all knobs 0) with the same switches"""
    flat = {k: kw[k] for k in ('lf', 'hf', 'cf') if k in kw}
    return response(f, **kw) / response(f, **flat)


def _ratio_raw(f, lb=0., la=0., hb=0., bw=0., ha=0., lf=60, hf=10, cf=20):
    return _response_raw(f, lb, la, hb, bw, ha, lf, hf, cf) / _response_raw(f, 0., 0., 0., 0., 0., lf, hf, cf)


def netlist(lb=0., la=0., hb=0., bw=0., ha=0., lf=60, hf=10, cf=20):
    """the same network as `response` (knob travels, through the tapers), as elements for mna.py: node 1 the source's
    open end (600 ohm to IN)"""
    lb, la, hb, ha = pot('lb', lb), pot('la', la), pot('hb', hb), pot('ha', ha)
    S, IN, W, M, N, A, X, O, F, H, K = range(1, 12)
    c, l = HF_LC[hf]
    e = [('R', S, IN, 600.0), ('R', IN, 0, 620.0),
         ('R', IN, W, max((1 - hb) * 1e4, 1e-3)), ('R', W, A, max(hb * 1e4, 1e-3)),
         ('C', W, M, c), ('L', M, N, l), ('R', N, A, bw * 2500 + COIL_R),
         ('R', A, X, max(la * 1e5, 1e-3)), ('R', X, O, 1e3), ('C', A, O, LF_ATTEN_C[lf]),
         ('R', O, F, 1e4),
         ('R', A, H, max((1 - ha) * 1e3, 1e-3)), ('R', H, F, max(ha * 1e3, 1e-3)), ('R', H, K, 75.0), ('C', K, F, HF_ATTEN_C[cf]),
         ('R', F, 0, max(lb * 1e4, 1e-3)), ('C', F, 0, LF_BOOST_C[lf]),
         ('R', O, 0, 43e3 / 4), ('C', O, 0, 270e-12 * 4)]
    return e, S, O


def poles_zeros(**kw):
    """the network's exact poles and zeros (rad/s) of V(O) / V(S), by the MNA pencil"""
    import scipy.linalg, mna
    e, S, O = netlist(**kw)
    G, C, b, idx = mna.matrices(e, S, O)
    p = scipy.linalg.eigvals(G, -C)
    p = p[np.isfinite(p)]
    m = G.shape[0]
    A = np.zeros((m + 1, m + 1)); B = np.zeros((m + 1, m + 1))
    A[:m, :m] = G; A[:m, m] = -b; A[m, idx[O]] = 1.0
    B[:m, :m] = C
    z = scipy.linalg.eigvals(A, -B)
    z = z[np.isfinite(z)]
    return z, p
