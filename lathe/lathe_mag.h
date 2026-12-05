// lathe's response, worked out on the display thread from the very coefficients the sound plays (lathe 2): each
// section's gain at the page's LT_K frequencies, in quarter dB. No floating point and no division: a small number
// form of our own (a 30-bit mantissa and an exponent) carries the tiny values of a low section's z-polynomials at
// 20 Hz (about 1e-5) beside the large ones. Shared by the unit and the Mac's tests.
//
// For a trapezoidal SVF (a1, a2, a3), with z^-1 = e^-jw:
//   A(z) = 1 + (2 a3 - 2 a1) z^-1 + (2 a1 + 2 a3 - 1) z^-2           (its denominator, made monic by a1)
//   its band output a2 (1 - z^-2) / A, its low output a3 (1 + z^-1)^2 / A
// and a group (lathe_dsp.h) is c0 + c1 BPa + c2 LPa + LPa (c3 BPb + c4 LPb): its gain in dB is
// 10 log10(|numerator|^2 / (|Aa|^2 |Ab|^2)), from log2 of each.
// The frequencies' cos w, sin w, cos 2w, sin 2w and the small sums are the generator's table LT_TRIG (Q28).
#pragma once
#include "lathe_dsp.h"

namespace lt {

struct Fl { i32 m, e; };                                  // m 2^(e - 30), |m| in [2^29, 2^30), or m 0

static inline Fl fl_norm(i32 m, i32 e) {
    if (m == 0) { Fl z = { 0, -1000 }; return z; }
    while (m >= (1 << 30) || m < -(1 << 30)) { m >>= 1; ++e; }
    while (m < (1 << 29) && m > -(1 << 29)) { m <<= 1; --e; }
    Fl r = { m, e }; return r;
}
static inline Fl fl_q(i32 x, i32 q) { return fl_norm(x, 30 - q); }      // x 2^-q
static inline Fl fl_mul(Fl a, Fl b) {
    if (a.m == 0 || b.m == 0) { Fl z = { 0, -1000 }; return z; }
    return fl_norm(mulf(a.m, b.m), a.e + b.e + 1);
}
static inline Fl fl_add(Fl a, Fl b) {
    if (a.m == 0) return b;
    if (b.m == 0) return a;
    if (a.e < b.e) { Fl t = a; a = b; b = t; }
    i32 d = a.e - b.e;
    i32 bm = d > 30 ? 0 : (b.m >> 1) >> d;
    return fl_norm((a.m >> 1) + bm, a.e + 1);
}
static inline Fl fl_neg(Fl a) { a.m = -a.m; return a; }

// log2 of a positive number, in 65536ths
static inline i32 fl_log2(Fl a) {
    static const unsigned short L[17] = { 0, 5732, 11136, 16248, 21098, 25711, 30109, 34312, 38336, 42196, 45904,
                                          49472, 52911, 56229, 59434, 62534, 65535 };   // log2(1 + i/16), 65536ths
    if (a.m <= 0) return -(1 << 30);
    u32 f = (u32)a.m - (1u << 29);                        // the mantissa past its leading one, in 2^-29
    u32 i = f >> 25, part = (f >> 9) & 0xffffu;           // sixteenths, and the way to the next
    i32 lo = L[i], hi = L[i + 1];
    i32 frac = lo + (((hi - lo) * (i32)part) >> 16);    // the chord: under the curve by 0.0007 octave at most (0.002 dB)
    return (a.e - 1) * 65536 + frac;
}

struct Cx { Fl re, im; };
static inline Cx cx_mul(Cx a, Cx b) {
    Cx r = { fl_add(fl_mul(a.re, b.re), fl_neg(fl_mul(a.im, b.im))), fl_add(fl_mul(a.re, b.im), fl_mul(a.im, b.re)) };
    return r;
}
static inline Cx cx_add(Cx a, Cx b) { Cx r = { fl_add(a.re, b.re), fl_add(a.im, b.im) }; return r; }
static inline Cx cx_scale(Cx a, Fl k) { Cx r = { fl_mul(a.re, k), fl_mul(a.im, k) }; return r; }
static inline Fl cx_power(Cx a) { return fl_add(fl_mul(a.re, a.re), fl_mul(a.im, a.im)); }

// an SVF's denominator A(z) (made monic by its a1) at frequency T
static inline Cx svf_den(i32 a1, i32 a3, const int* T) {
    Fl two_a1 = fl_q(a1, 30), two_a3 = fl_q(a3, 30);
    Fl al1 = fl_add(two_a3, fl_neg(two_a1));               // 2 a3 - 2 a1
    Fl al2 = fl_add(fl_add(two_a1, two_a3), fl_q(-1, 0));  // 2 a1 + 2 a3 - 1
    Fl c1 = fl_q(T[0], 28), s1 = fl_q(T[1], 28), c2 = fl_q(T[2], 28), s2 = fl_q(T[3], 28);
    Cx r = { fl_add(fl_q(1, 0), fl_add(fl_mul(al1, c1), fl_mul(al2, c2))), fl_neg(fl_add(fl_mul(al1, s1), fl_mul(al2, s2))) };
    return r;
}

// one group's gain at frequency i, in sixteenths of a dB: H = c0 + c1 BPa + c2 LPa + LPa (c3 BPb + c4 LPb), over Aa Ab
//   BP = a2 (1 - z^-2) / A, LP = a3 (1 + z^-1)^2 / A
static inline i32 group_qdb(const Group& g, u32 i) {
    if (passes(g)) return 0;
    const int* T = LT_TRIG[i];                            // c1 s1 c2 s2 (1 - c2) (1 + 2 c1 + c2) (2 s1 + s2), Q28
    Cx bp = { fl_q(T[4], 28), fl_q(T[3], 28) };           // 1 - z^-2
    Cx lp = { fl_q(T[5], 28), fl_neg(fl_q(T[6], 28)) };   // (1 + z^-1)^2
    Cx Aa = svf_den(g.a1, g.a3, T), Ab = svf_den(g.b1, g.b3, T);
    Fl k0 = fl_q(g.c0, 31 - MS), k1 = fl_q(g.c1, 31 - MS), k2 = fl_q(g.c2, 31 - MS), k3 = fl_q(g.c3, 31 - MS), k4 = fl_q(g.c4, 31 - MS);
    Cx Na1 = cx_scale(bp, fl_q(g.a2, 31)), Na2 = cx_scale(lp, fl_q(g.a3, 31));
    Cx Nb1 = cx_scale(bp, fl_q(g.b2, 31)), Nb2 = cx_scale(lp, fl_q(g.b3, 31));
    Cx num = cx_scale(cx_mul(Aa, Ab), k0);
    num = cx_add(num, cx_mul(cx_add(cx_scale(Na1, k1), cx_scale(Na2, k2)), Ab));
    num = cx_add(num, cx_mul(Na2, cx_add(cx_scale(Nb1, k3), cx_scale(Nb2, k4))));
    Fl b = cx_power(num);
    if (b.m == 0) return -1600;
    i32 d = fl_log2(b) - fl_log2(cx_power(Aa)) - fl_log2(cx_power(Ab));   // log2 of the power ratio, 65536ths
    return ((d >> 6) * 3083 + 32768) >> 16;               // x 10 log10(2) x 16 / 65536 = x 3082.5 / 2^22, rounded
}

}  // namespace lt
