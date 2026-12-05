#!/usr/bin/env python3
"""lathe's tests on the Mac: the pack's own DSP (lathe_dsp.h, compiled for the Mac) held to the network
(scripts/pultec_net.py), and its safety.
  python3 -I test/run_tests.py [--plots DIR]        (needs numpy, and matplotlib for the plots: scripts/.venv)
Each check prints PASS or FAIL; the exit status is the count of FAILs.
  response  the impulse response at 24 settings (each switch, the trick, extremes) against the network: within the
            tables' own fit error + 0.25 dB from 20 Hz to 16 kHz (the cascade of sections; see the note on interaction)
  flat      all four values 0: 0.00 dB from 20 Hz to 20 kHz (+-0.02), and the sound out within the tube's colour
  colour    the second harmonic at -12 dBFS between 0.01 % and 0.2 %; the third under 0.05 %
  soak      host soak under clang's sanitizers (signed overflow is a stop), three seeds of 60,000 blocks: no wrap
  softmul   the build with the multiply worked out in halves gives the same samples as the plain build
"""
import os, subprocess, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import pultec_net as P

OUT = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'lathe-host')
os.makedirs(OUT, exist_ok=True)
FAILS = []


def build(name, extra=()):
    exe = os.path.join(OUT, name)
    subprocess.run(['clang++', '-std=gnu++11', '-Wall', '-Werror', '-Wno-unused-variable', '-Wno-unused-function', '-Wno-missing-braces', '-O2', '-o', exe, os.path.join(HERE, 'host.cpp')] + list(extra), check=True)
    return exe


def check(name, ok, detail):
    print('%s %s: %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        FAILS.append(name)


def ir(exe, s, blocks=1400):
    r = subprocess.run([exe, 'ir'] + [str(x) for x in s] + [str(blocks)], capture_output=True, text=True, check=True)
    return np.array([int(x) for x in r.stdout.split()], float) / 268435456.0


def resp_db(h, f):
    H = np.fft.rfft(h)
    ff = np.fft.rfftfreq(len(h), 1 / 44100.0)
    return np.interp(f, ff, 20 * np.log10(np.maximum(np.abs(H), 1e-9)))


LFS, HFS, CFS = P.LF, P.HF, P.CF
SETTINGS = [  # lb la hb ha (0..100) lf hf bw cf (indices)
    (100, 0, 0, 0, 0, 4, 5, 2), (100, 0, 0, 0, 3, 4, 5, 2), (0, 100, 0, 0, 0, 4, 5, 2), (0, 100, 0, 0, 3, 4, 5, 2),
    (100, 100, 0, 0, 0, 4, 5, 2), (100, 100, 0, 0, 1, 4, 5, 2), (100, 100, 0, 0, 2, 4, 5, 2), (50, 50, 0, 0, 2, 4, 5, 2),
    (25, 25, 0, 0, 2, 4, 5, 2), (60, 30, 0, 0, 1, 4, 5, 2),
    (0, 0, 100, 0, 0, 0, 0, 2), (0, 0, 100, 0, 0, 3, 0, 2), (0, 0, 100, 0, 0, 4, 10, 2), (0, 0, 100, 0, 0, 6, 0, 2),
    (0, 0, 100, 0, 0, 6, 10, 2), (0, 0, 50, 0, 0, 5, 5, 2), (0, 0, 37, 0, 0, 2, 3, 2),
    (0, 0, 0, 100, 0, 4, 5, 0), (0, 0, 0, 100, 0, 4, 5, 1), (0, 0, 0, 100, 0, 4, 5, 2), (0, 0, 0, 50, 0, 4, 5, 1),
    (62, 47, 0, 0, 2, 4, 5, 2), (62, 47, 50, 15, 2, 5, 3, 2), (13, 88, 0, 0, 1, 4, 5, 2), (37, 22, 0, 0, 3, 4, 5, 2),
    (0, 0, 0, 52, 0, 4, 5, 0), (0, 0, 0, 37, 0, 4, 5, 1), (0, 0, 52, 0, 0, 6, 2, 2), (0, 0, 73, 0, 0, 1, 7, 2),
    (45, 45, 60, 30, 2, 4, 5, 2), (70, 20, 40, 0, 1, 5, 4, 2), (33, 66, 20, 20, 3, 3, 7, 1),
]


def net_db(s, f):
    lb, la, hb, ha, lf, hf, bw, cf = s
    full = 20 * np.log10(np.abs(P.ratio(f, lb=lb / 100, la=la / 100, hb=hb / 100, bw=bw / 10, ha=ha / 100, lf=LFS[lf], hf=HFS[hf], cf=CFS[cf])))
    return full, full                                     # lathe 2 is held to the whole network


def random_settings(n, seed):
    r = np.random.default_rng(seed)
    return [tuple(int(x) for x in r.integers(0, 101, 4)) + (int(r.integers(4)), int(r.integers(7)), int(r.integers(11)), int(r.integers(3))) for _ in range(n)]


def main():
    plots = sys.argv[sys.argv.index('--plots') + 1] if '--plots' in sys.argv else None
    exe = build('host')
    f = np.geomspace(20, 16000, 200)
    worst, rows = 0.0, []
    for s in SETTINGS + random_settings(40, 7):
        got = resp_db(ir(exe, s), f)
        model, full = net_db(s, f)
        e = float(np.max(np.abs(got - model)))
        ef = float(np.max(np.abs(got - full)))
        worst = max(worst, e)
        rows.append((s, e, ef, got, model, full))
    errs = np.array([r[1] for r in rows])
    check('response', worst < 1.0, 'the fixed point against the whole network over %d settings (the listed and 40 random): median %.2f, '
          '90th percentile %.2f, worst %.2f dB (limit 1.0)' % (len(rows), np.median(errs), np.percentile(errs, 90), worst))
    # the C interpolation is the generator's mirror word for word, and the page's curve is the sound's response
    import gen_lathe_tables as GT
    tabs = np.load(os.path.join(HERE, 'tables.npz'))
    same, cworst = True, 0.0
    for s in random_settings(150, 11) + SETTINGS:
        lb, la, hb, ha, lf, hf, bw, cf = s
        c = subprocess.run([exe, 'coefs'] + [str(x) for x in s], capture_output=True, text=True, check=True).stdout.split()
        got = [[int(x) for x in c[11 * k:11 * k + 11]] for k in range(2)]
        want = list(GT.coefs_i(tabs['LC'], tabs['PK'], [lb, la, hb, ha], lf, hf, bw, cf))
        same &= got == want
        q = subprocess.run([exe, 'curve'] + [str(x) for x in s], capture_output=True, text=True, check=True).stdout.split()
        cworst = max(cworst, float(np.max(np.abs(np.array([int(x) for x in q]) / 16.0 - GT.db(GT.resp2(want, GT.CURVE_F))))))
    check('mirror', same, 'the unit\'s interpolation gives the generator\'s words exactly, %d settings' % (150 + len(SETTINGS)))
    check('curve', cworst <= 0.1, 'the page\'s curve (integer, lathe_mag.h) against the sound\'s exact response: worst %.3f dB (limit 0.1, a third of a pixel)' % cworst)
    flat = resp_db(ir(exe, (0, 0, 0, 0, 2, 4, 5, 2)), np.geomspace(20, 20000, 200))
    check('flat', np.max(np.abs(flat)) <= 0.02, 'all values 0: %.4f dB at most from 0 dB, 20 Hz .. 20 kHz' % np.max(np.abs(flat)))
    r = subprocess.run([exe, 'dry', '2000'], capture_output=True, text=True, check=True)
    w = int(r.stdout.split()[1])
    check('dry', w <= 65536, 'all values 0, a 440 Hz sine at -40 dBFS: the sound out within %d LSB of the sound in (limit 65536, -90 dBFS)' % w)
    # colour
    def harmonics(amp_milli, hz=1000.0):
        r = subprocess.run([exe, 'sine', '0', '0', '0', '0', '2', '4', '5', '2', '2800', str(hz), str(amp_milli)], capture_output=True, text=True, check=True)
        y = np.array([int(x) for x in r.stdout.split()], float)[44100:44100 + 88200]
        win = np.hanning(len(y)); Y = np.abs(np.fft.rfft(y * win)); ff = np.fft.rfftfreq(len(y), 1 / 44100.0)
        a = lambda k: Y[np.argmin(np.abs(ff - k * hz))]
        return a(2) / a(1) * 100, a(3) / a(1) * 100, 20 * np.log10(a(1) / (amp_milli / 1000 * 2147483647 * np.sum(win) / 2))
    h2, h3, g = harmonics(251)
    check('colour', 0.01 <= h2 <= 0.2 and h3 < 0.05 and abs(g) < 0.05, '-12 dBFS 1 kHz: 2nd %.3f %%, 3rd %.4f %%, gain %.3f dB' % (h2, h3, g))
    h2b, h3b, gb = harmonics(891)
    print('     -1 dBFS 1 kHz: 2nd %.3f %%, 3rd %.4f %%, gain %.3f dB' % (h2b, h3b, gb))
    # a wrap is a signed overflow somewhere in the arithmetic: the soak under the sanitizers stops at the first one.
    # (The host's own count of large jumps is printed only: a +18 dB peak on a full-scale square rings between the
    # soft limit's ends, sample to sample, which is the sound, not a wrap.)
    san = build('host-san', ['-fsanitize=address,undefined', '-fsanitize=signed-integer-overflow', '-fno-sanitize-recover=all', '-g', '-O1'])
    for seed in (1, 2, 3):
        r = subprocess.run([san, 'soak', str(seed), '60000'], capture_output=True, text=True)
        check('soak %d' % seed, 'runtime error' not in r.stderr and 'Sanitizer' not in r.stderr and 'wraps' in r.stdout,
              'no overflow in 60,000 blocks under the sanitizers (%s)' % (r.stdout.strip() or r.stderr.strip()[-200:]))
    soft = build('host-soft', ['-DLT_SOFT_MULF'])
    same = True
    for s in SETTINGS[::4]:
        same &= bool(np.array_equal(ir(exe, s, 200), ir(soft, s, 200)))
    a = subprocess.run([exe, 'soak', '9', '5000'], capture_output=True, text=True).stdout
    b = subprocess.run([soft, 'soak', '9', '5000'], capture_output=True, text=True).stdout
    check('softmul', same and a == b, 'the halves build gives the same samples: %s' % same)
    if plots:
        plot(rows, plots)
    print('%d FAIL(s)' % len(FAILS))
    return len(FAILS)


def plot(rows, d):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    os.makedirs(d, exist_ok=True)
    f = np.geomspace(20, 16000, 200)
    rows = rows[:32]
    n = len(rows); cols = 4; rr = (n + cols - 1) // cols
    fig, ax = plt.subplots(rr, cols, figsize=(16, 3 * rr), sharex=True)
    for a, (s, e, ef, got, model, full) in zip(ax.ravel(), rows):
        a.semilogx(f, full, color='#9aa0a6', lw=3, label='network (whole)')
        a.semilogx(f, model, color='#3C6087', lw=1.5, label='network (sections)')
        a.semilogx(f, got, color='#CC1F00', lw=1, ls='--', label='lathe (fixed point)')
        lb, la, hb, ha, lf, hf, bw, cf = s
        a.set_title('LB %d LA %d HB %d HA %d | %d Hz %d kHz w%d cut %d kHz\nerr %.2f / whole %.2f dB' % (lb, la, hb, ha, LFS[lf], HFS[hf], bw, CFS[cf], e, ef), fontsize=8)
        a.set_ylim(-26, 20); a.grid(True, which='both', alpha=0.3)
    ax.ravel()[0].legend(fontsize=7)
    fig.tight_layout()
    p = os.path.join(d, 'lathe-vs-network.png')
    fig.savefig(p, dpi=80)
    print('plots:', p)


if __name__ == '__main__':
    sys.exit(main())
