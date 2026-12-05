"""vfit.py: rational fits of a frequency response, and second-order sections for the trapezoidal SVF.

fit(s, h, n): vector fitting (B. Gustavsen and A. Semlyen, "Rational approximation of frequency domain responses by
vector fitting", IEEE Trans. Power Delivery 14(3), 1999), real-valued, with a constant term: h(s) ~ d + sum r_k/(s-p_k).
Answers (zeros, poles, gain) of the fitted rational function, numerator and denominator of the same degree n.

svf_sections(zeros, poles, gain, fs): the function as a cascade of second-order sections, each in the form of
Andrew Simper's trapezoidal SVF (g = tan(w0 / 2 fs), k = 1 / Q, outputs mixed m0 v0 + m1 v1 + m2 v2): exactly the
bilinear transform of each analog section, prewarped at its own w0.
"""
import numpy as np


def _poles_start(s, n):
    w = np.abs(s.imag)
    lo, hi = max(w.min(), 1.0), w.max()
    ws = np.geomspace(lo, hi, max(n // 2, 1))
    p = []
    for x in ws:
        p += [complex(-x / 100, x), complex(-x / 100, -x)]
    if n % 2:
        p.append(complex(-np.sqrt(lo * hi), 0))
    return np.array(p[:n])


def _basis(s, poles):
    """real basis functions over the poles (complex pairs taken as two real functions)"""
    cols, i = [], 0
    kinds = []
    while i < len(poles):
        p = poles[i]
        if abs(p.imag) < 1e-9 * max(1.0, abs(p)):
            cols.append(1 / (s - p.real)); kinds.append(('r', p.real)); i += 1
        else:
            cols.append(1 / (s - p) + 1 / (s - np.conj(p)))
            cols.append(1j / (s - p) - 1j / (s - np.conj(p)))
            kinds.append(('c', p)); i += 2
    return np.array(cols).T, kinds


def fit(s, h, n, iters=30, weight=None):
    s = np.asarray(s); h = np.asarray(h)
    w = np.ones(len(s)) if weight is None else weight
    poles = _poles_start(s, n)
    for _ in range(iters):
        phi, kinds = _basis(s, poles)
        m = phi.shape[1]
        A = np.hstack([phi, np.ones((len(s), 1)), -h[:, None] * phi]) * w[:, None]
        b = h * w
        A2 = np.vstack([A.real, A.imag]); b2 = np.concatenate([b.real, b.imag])
        x, *_ = np.linalg.lstsq(A2, b2, rcond=None)
        c = x[m + 1:]
        # the new poles: the zeros of sigma(s) = 1 + sum c phi, as eigenvalues of A - b c^T in the real form
        Am = np.zeros((m, m)); bv = np.zeros(m)
        i = 0
        for kind in kinds:
            if kind[0] == 'r':
                Am[i, i] = kind[1]; bv[i] = 1; i += 1
            else:
                p = kind[1]
                Am[i:i + 2, i:i + 2] = [[p.real, p.imag], [-p.imag, p.real]]
                bv[i] = 2; i += 2
        H = Am - np.outer(bv, c)
        poles = np.linalg.eigvals(H)
        poles = np.where(poles.real > 0, -poles.real + 1j * poles.imag, poles)   # flipped into the left half
        poles = _sorted_pairs(poles)
    # the residues with the final poles
    phi, kinds = _basis(s, poles)
    A = np.hstack([phi, np.ones((len(s), 1))]) * w[:, None]
    A2 = np.vstack([A.real, A.imag]); b2 = np.concatenate([(h * w).real, (h * w).imag])
    x, *_ = np.linalg.lstsq(A2, b2, rcond=None)
    num, den = _to_poly(x, kinds)
    zeros = np.roots(num) if len(num) > 1 else np.array([])
    return zeros, np.roots(den), num[0] / den[0]


def _sorted_pairs(p):
    out, used = [], np.zeros(len(p), bool)
    for i in range(len(p)):
        if used[i]:
            continue
        used[i] = True
        if abs(p[i].imag) < 1e-9 * max(1.0, abs(p[i])):
            out.append(complex(p[i].real, 0))
        else:
            q = p[i] if p[i].imag > 0 else np.conj(p[i])
            j = np.argmin(np.where(used, np.inf, np.abs(p - np.conj(p[i]))))
            used[j] = True
            out += [q, np.conj(q)]
    return np.array(out)


def _to_poly(x, kinds):
    den = np.array([1.0])
    for k in kinds:
        den = np.polymul(den, [1, -k[1]] if k[0] == 'r' else [1, -2 * k[1].real, abs(k[1]) ** 2])
    num = x[-1] * den
    i = 0
    for j, k in enumerate(kinds):
        rest = np.array([1.0])
        for jj, kk in enumerate(kinds):
            if jj != j:
                rest = np.polymul(rest, [1, -kk[1]] if kk[0] == 'r' else [1, -2 * kk[1].real, abs(kk[1]) ** 2])
        if k[0] == 'r':
            term = np.polymul([x[i]], rest); i += 1
        else:
            p = k[1]; a, b = x[i], x[i + 1]; i += 2
            # a (1/(s-p) + 1/(s-p*)) + b (j/(s-p) - j/(s-p*)) = (2a s - 2a Re p - 2b Im p) / |s - p|^2 ... over (s^2 - 2 Re p s + |p|^2)
            term = np.polymul([2 * a, -2 * a * p.real - 2 * b * p.imag], rest)
        num = np.polyadd(num, term)
    return np.real(num), np.real(den)


def evaluate(zeros, poles, gain, s):
    h = gain * np.ones(len(s), complex)
    for z in zeros:
        h *= (s - z)
    for p in poles:
        h /= (s - p)
    return h


def pair_roots(r):
    """roots as second-order factors [1, a1, a0]; a lone real root becomes [0, 1, -r] (first order)"""
    r = list(_sorted_pairs(np.asarray(r, complex))) if len(r) else []
    quads, reals = [], []
    i = 0
    while i < len(r):
        if abs(r[i].imag) > 0:
            quads.append(np.real(np.poly([r[i], r[i + 1]]))); i += 2
        else:
            reals.append(r[i].real); i += 1
    reals.sort()
    while len(reals) >= 2:
        a, b = reals.pop(0), reals.pop(0)
        quads.append(np.real(np.poly([a, b])))
    if reals:
        quads.append(np.array([0.0, 1.0, -reals[0]]))
    return quads


def svf_from_analog(num, den, fs):
    """one analog section num(s)/den(s), each [c2, c1, c0], den monic second order (or first order [0, 1, p0])
    -> (a1, a2, a3, m0, m1, m2), the trapezoidal SVF that is its bilinear transform prewarped at its w0"""
    num = np.array(num, float); den = np.array(den, float)
    if den[0] == 0:                                     # first order: times (s + p)/(s + p), a double pole
        p = den[2]
        den = np.polymul([1, p], [1, p]); num = np.polymul(num[1:], [1, p])
        num = np.concatenate([np.zeros(3 - len(num)), num])[-3:]
    w0 = np.sqrt(den[2]); k = den[1] / w0
    b2, c1, c0 = num[0], num[1] / w0, num[2] / w0 ** 2
    g = np.tan(min(w0 / (2 * fs), 1.5))                 # a w0 past the band is held under Nyquist (refined after)
    a1 = 1 / (1 + g * (g + k)); a2 = g * a1; a3 = g * a2
    m0 = b2; m1 = c1 - k * b2; m2 = c0 - b2
    return (a1, a2, a3, m0, m1, m2), w0, k


def svf_response(co, f, fs):
    """the SVF's response (its exact z-domain form) at f"""
    a1, a2, a3, m0, m1, m2 = co
    if a2 == 0:                                          # a section that passes: m0 alone
        return m0 * np.ones(len(np.atleast_1d(f)), complex)
    g = a2 / a1; k = (1 / a1 - 1 - g * g) / g
    z = np.exp(2j * np.pi * np.asarray(f) / fs)
    s = (z - 1) / (z + 1) / g                            # the bilinear map, normalised to w0
    hp = s * s / (s * s + k * s + 1); bp = s / (s * s + k * s + 1); lp = 1 / (s * s + k * s + 1)
    v0, v1, v2 = 1, bp, lp
    return m0 * v0 + m1 * v1 + m2 * v2


def params_of(co):
    a1, a2, a3, m0, m1, m2 = co
    g = a2 / a1; k = (1 / a1 - 1 - g * g) / g
    return [np.log(g), np.log(max(k, 1e-4)), m0, m1, m2]


def co_of(x):
    g, k = np.exp(x[0]), np.exp(x[1])
    a1 = 1 / (1 + g * (g + k)); a2 = g * a1; a3 = g * a2
    return (a1, a2, a3, x[2], x[3], x[4])


def refine(secs, f, ref_db, fs):
    """the sections' digital response least-squares fitted (in dB) to ref_db at f; passes kept as they are"""
    from scipy.optimize import least_squares
    live = [i for i, c in enumerate(secs) if c[1] != 0]
    if not live:
        return secs
    x0 = np.concatenate([params_of(secs[i]) for i in live])
    fixed = np.ones(len(f), complex)
    for i, c in enumerate(secs):
        if i not in live:
            fixed *= svf_response(c, f, fs)
    def res(x):
        h = fixed.copy()
        for n in range(len(live)):
            h *= svf_response(co_of(x[5 * n:5 * n + 5]), f, fs)
        return 20 * np.log10(np.maximum(np.abs(h), 1e-12)) - ref_db
    lo = np.tile([np.log(np.tan(np.pi * 3 / fs)), np.log(0.03), -100, -100, -100], len(live))
    hi = np.tile([np.log(np.tan(1.5)), np.log(30.0), 100, 100, 100], len(live))
    x0 = np.clip(x0, lo + 1e-9, hi - 1e-9)
    r = least_squares(res, x0, method='trf', bounds=(lo, hi), max_nfev=3000)
    out = list(secs)
    for n, i in enumerate(live):
        out[i] = co_of(r.x[5 * n:5 * n + 5])
    return out
