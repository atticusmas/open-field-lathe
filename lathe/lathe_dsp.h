// lathe's sound: a passive program equaliser after the 1950s tube program EQs (a passive LC network and a tube
// make-up stage), in integers only, the same code on the Mac and on the unit (the Mac's tests run this file; the
// unit runs it compiled). No floating point, no division, no library, nothing that waits.
//
// The chain, each side apart:
//   in >> LT_HEAD (six bits of head room: 36 dB for the boosts and the sections' insides)
//   LC                 a fourth-order group (two SVFs in a row and five taps): the low boost and low atten at their switch frequency and the high
//                      atten at its own, together, with what each does to the others, as the network does it
//   PK                 a fourth-order group: the high peak (frequency, bandwidth, boost) as the high atten
//                      leaves it (tables of both groups: tools/gen_lathe_tables.py, from the network's exact poles
//                      and zeros; lathe 1 ran the three parts apart and missed up to 5 dB of their interaction)
//   the tube stage     one table: x 64 back to the sound's level, a faint second harmonic, a soft limit at the top
//   a DC trap          a one-pole high pass at about 0.43 Hz for what the second harmonic adds as DC
// Each SVF is Andrew Simper's trapezoidal state-variable filter (Cytomic, "SvfLinearTrapOptimised2", 2013); a group's
// two SVFs carry the network's own poles, and its five taps (y = c0 x + c1 v1a + c2 v2a + c3 v1b + c4 v2b, the second
// SVF fed by the first's low-pass) make the whole numerator, so no zero is ever assigned to one SVF or the other. Its
// coefficients come from the tables, interpolated between the table's points once a block, so a value moved by a
// knob or an LFO glides with no zipper and no state is thrown away. A section whose coefficients say "pass" (the
// tables' flat entry) is skipped, so at all four values 0 the filters are not run and the sound is passed bit for
// bit to the tube stage.
#pragma once
#include "lathe_tables.h"

namespace lt {

typedef int i32;
typedef unsigned u32;

enum { N = 64, HEAD = LT_HEAD, MS = LT_MSHIFT };

// The freeze rule (research/reports/2026-11-30/freeze-advisory.md): every function here that holds a loop over the
// frames ends with one CSYNC before it returns. It changes no register and no memory.
#ifdef __bfin__
#define LT_SYNC() __asm__ volatile("csync;")
#else
#define LT_SYNC()
#endif

static inline i32 clampv(i32 v, i32 lo, i32 hi) { return v < lo ? lo : v > hi ? hi : v; }
static inline i32 sat_add(i32 a, i32 b) {
#ifdef __bfin__
    return __builtin_bfin_add_fr1x32(a, b);
#else
    long long s = (long long)a + b;
    return s > 0x7fffffffLL ? 0x7fffffff : s < -0x80000000LL ? (i32)0x80000000u : (i32)s;
#endif
}
// a b / 2^31, rounded down: the unit's own fractional multiply that truncates, one instruction
static inline i32 mulf_soft(i32 a, i32 b) {
    if (a == (i32)0x80000000u && b == (i32)0x80000000u) return 0x7fffffff;
    u32 neg = ((u32)a ^ (u32)b) >> 31;
    u32 ua = a < 0 ? 0u - (u32)a : (u32)a, ub = b < 0 ? 0u - (u32)b : (u32)b;
    u32 al = ua & 0xffffu, ah = ua >> 16, bl = ub & 0xffffu, bh = ub >> 16;
    u32 p0 = al * bl, p1 = al * bh, p2 = ah * bl, p3 = ah * bh;
    u32 mid = p1 + p2, carry = mid < p1 ? 0x10000u : 0u;
    u32 lo = p0 + (mid << 16);
    u32 hi = p3 + (mid >> 16) + carry + (lo < p0 ? 1u : 0u);
    if (neg) { lo = 0u - lo; hi = ~hi + (lo == 0u ? 1u : 0u); }
    return (i32)((hi << 1) | (lo >> 31));
}
static inline i32 mulf(i32 a, i32 b) {
#if defined(LT_SOFT_MULF)
    return mulf_soft(a, b);
#elif defined(__bfin__)
    i32 r;
    __asm__("%0 = %1 * %2 (T);" : "=d"(r) : "d"(a), "d"(b));
    return r;
#else
    if (a == (i32)0x80000000u && b == (i32)0x80000000u) return 0x7fffffff;
    long long p = (long long)a * b;
    return (i32)(p >> 31);
#endif
}
// x 2^MS, held at full scale
static inline i32 up_held(i32 x) {
    const i32 top = (i32)(0x7fffffffu >> MS);
    return clampv(x, -top - 1, top) * (1 << MS);
}

// One group's words (the tables' form): its two SVFs' a1 a2 a3 and b1 b2 b3 in Q31, its five taps c0..c4 in
// Q(31 - MS): y = c0 x + c1 v1a + c2 v2a + c3 v1b + c4 v2b, the second SVF fed by the first's low-pass v2a.
enum { WORDS = 11 };
struct Group { i32 a1, a2, a3, b1, b2, b3, c0, c1, c2, c3, c4; };
enum { GROUPS = 2 };                                        // LC, then PK

// a group that passes: c0 = 1, the other taps 0
static inline int passes(const Group& g) { return g.c1 == 0 && g.c2 == 0 && g.c3 == 0 && g.c4 == 0 && g.c0 == (1 << (31 - MS)); }

struct Svf { i32 ic1, ic2; };

// The values as the pack hands them: the four knobs (0 .. 100 each) and the four switches.
struct Values { i32 low_boost, low_cut, high_boost, high_cut; u32 low_f, high_f, width, cut_f; };


struct State {
    u32 magic;
    u32 have;                                             // 1 once the coefficients below were made from `made`
    Values made;
    Group c[GROUPS];
    u32 run;                                              // bit k: group k is run (does not pass)
    Svf s[GROUPS][2][2];                                  // [group][its SVF a or b][side]
    i32 dc[2];                                            // the DC trap's follower, each side
    i32 peak;                                             // the louder side's peak this block, for the page (0 .. 2^31-1)
};
enum { MAGIC = 0x6c617468 };                              // "lath"


static inline int same(const Values& a, const Values& b) {
    return a.low_boost == b.low_boost && a.low_cut == b.low_cut && a.high_boost == b.high_boost && a.high_cut == b.high_cut &&
           a.low_f == b.low_f && a.high_f == b.high_f && a.width == b.width && a.cut_f == b.cut_f;
}

// linear between two coefficient sets, t in 0 .. 65536
static inline i32 lerp(i32 a, i32 b, i32 t) {
    if (t == 0) return a;
    if (t >= 65536) return b;
    return a + mulf(b - a, t << 15);                      // (b - a) t / 65536; |b - a| < 2^31 by the tables' check
}
static inline void lerp_group(Group& o, const Group& a, const Group& b, i32 t) {
    const i32* x = &a.a1; const i32* y = &b.a1; i32* z = &o.a1;
    for (u32 k = 0; k < (u32)WORDS; ++k) z[k] = lerp(x[k], y[k], t);
}
static inline const Group& grp(const int* words) { return *(const Group*)words; }

// a value 0 .. 100 on a grid of points (LT_GL or LT_GH): the point below and the way to the next, in 65536ths, from
// the generator's tables of the ways for widths 5, 10 and 20 (so the Mac's mirror is the same, word for word)
static inline void grid(i32 v, const int* pts, u32 n, u32& i, i32& t) {
    v = clampv(v, 0, 100);
    u32 k = 0;
    while (k < n - 2u && v >= pts[k + 1]) ++k;
    i32 r = v - pts[k], w = pts[k + 1] - pts[k];
    i = k;
    t = w == 5 ? LT_W5[r] : w == 10 ? LT_W10[r] : LT_W20[r];
}

// Both groups from the tables (lathe 2): LC over low boost x low atten (LT_GL) x high atten (LT_GH), for the low and
// cut frequencies; PK over high boost (LT_GL) x high atten (LT_GH), for the high frequency, the bandwidth and the cut
// frequency. Interpolated over the high atten first, then the low atten, then the boosts: the generator's mirror
// (tools/gen_lathe_tables.py, coefs_i) does the same in the same order, word for word.
static void coefs_of(Group* c, const Values& v) {
    u32 lf = v.low_f > 3u ? 3u : v.low_f, hf = v.high_f > 6u ? 6u : v.high_f;
    u32 bw = v.width > (u32)(LT_WIDTHS - 1) ? (u32)(LT_WIDTHS - 1) : v.width, cf = v.cut_f > 2u ? 2u : v.cut_f;
    u32 ib, ic, ia, ih; i32 tb, tc, ta, th;
    grid(v.low_boost, LT_GL, LT_NL, ib, tb);
    grid(v.low_cut, LT_GL, LT_NL, ic, tc);
    grid(v.high_cut, LT_GH, LT_NH, ia, ta);
    grid(v.high_boost, LT_GL, LT_NL, ih, th);
    Group k[4], x0, x1;
    for (u32 di = 0; di < 2u; ++di)
        for (u32 dj = 0; dj < 2u; ++dj)
            lerp_group(k[di * 2u + dj], grp(LT_LC[lf][cf][ib + di][ic + dj][ia]), grp(LT_LC[lf][cf][ib + di][ic + dj][ia + 1]), ta);
    lerp_group(x0, k[0], k[1], tc);
    lerp_group(x1, k[2], k[3], tc);
    lerp_group(c[0], x0, x1, tb);
    lerp_group(x0, grp(LT_PK[hf][bw][cf][ih][ia]), grp(LT_PK[hf][bw][cf][ih][ia + 1]), ta);
    lerp_group(x1, grp(LT_PK[hf][bw][cf][ih + 1][ia]), grp(LT_PK[hf][bw][cf][ih + 1][ia + 1]), ta);
    lerp_group(c[1], x0, x1, th);
}

static void make_coefs(State& s, const Values& v) {
    coefs_of(s.c, v);
    u32 run = 0;
    for (u32 k = 0; k < (u32)GROUPS; ++k) if (!passes(s.c[k])) run |= 1u << k;
    u32 woke = run & ~s.run;                             // a group skipped until now starts from rest, not from
    for (u32 k = 0; k < (u32)GROUPS; ++k)                // what it held when it was last run
        if (woke & (1u << k))
            for (u32 n = 0; n < 4u; ++n) { Svf& f = s.s[k][n >> 1][n & 1u]; f.ic1 = f.ic2 = 0; }
    s.run = run;
}

// one SVF step (Simper's): v1 the band, v2 the low
static inline void svf_step(i32& ic1, i32& ic2, i32 a1, i32 a2, i32 a3, i32 v0, i32& v1, i32& v2) {
    i32 v3 = v0 - ic2;
    v1 = mulf(a1, ic1) + mulf(a2, v3);
    v2 = ic2 + mulf(a2, ic1) + mulf(a3, v3);
    ic1 = 2 * v1 - ic1;
    ic2 = 2 * v2 - ic2;
}

// one side through one group, in place, 64 frames
static void group_run(Svf& fa, Svf& fb, const Group& g, i32* x) {
    i32 a1 = fa.ic1, a2 = fa.ic2, b1 = fb.ic1, b2 = fb.ic2;
    for (u32 i = 0; i < (u32)N; ++i) {
        i32 v0 = x[i], v1a, v2a, v1b, v2b;
        svf_step(a1, a2, g.a1, g.a2, g.a3, v0, v1a, v2a);
        svf_step(b1, b2, g.b1, g.b2, g.b3, v2a, v1b, v2b);
        x[i] = up_held(mulf(g.c0, v0) + mulf(g.c1, v1a) + mulf(g.c2, v2a) + mulf(g.c3, v1b) + mulf(g.c4, v2b));
    }
    fa.ic1 = a1; fa.ic2 = a2; fb.ic1 = b1; fb.ic2 = b2;
}

// The tube stage and the DC trap: w (the sound at 1/64) through the table, then the follower taken off.
static inline i32 tube(i32 w) {
    u32 u = (u32)w + 0x80000000u;
    u32 idx = u >> (32 - LT_TUBE_BITS), frac = (u >> (16 - LT_TUBE_BITS)) & 0xffffu;
    i32 a = LT_TUBE[idx], b = LT_TUBE[idx + 1];
    return a + mulf(b - a, (i32)(frac << 15));
}

static void side_out(i32* x, i32& dc, i32& peak) {
    i32 d = dc, pk = peak;
    for (u32 i = 0; i < (u32)N; ++i) {
        i32 y = tube(x[i]);
        d += (y >> 14) - (d >> 14);                       // the DC follower: about 0.43 Hz
        i32 o = sat_add(y, -d);
        x[i] = o;
        i32 m = o < 0 ? (o == (i32)0x80000000u ? 0x7fffffff : -o) : o;
        pk = m > pk ? m : pk;
    }
    dc = d; peak = pk;
}

// One block of one place. `fresh`: the place started anew (its states forgotten).
static void block(State& s, i32* l, i32* r, const Values& v, int fresh) {
    if (s.magic != (u32)MAGIC || fresh) {
        for (u32 k = 0; k < (u32)GROUPS; ++k)
            for (u32 n = 0; n < 4u; ++n) { Svf& f = s.s[k][n >> 1][n & 1u]; f.ic1 = f.ic2 = 0; }
        s.dc[0] = s.dc[1] = 0;
        s.have = 0;
        s.run = 0;
        s.magic = MAGIC;
    }
    if (!s.have || !same(v, s.made)) { make_coefs(s, v); s.made = v; s.have = 1; }
    i32* side[2] = { l, r };
    for (u32 c = 0; c < 2u; ++c) {
        i32* x = side[c];
        for (u32 i = 0; i < (u32)N; ++i) x[i] >>= HEAD;
        u32 run = s.run;
        for (u32 k = 0; k < (u32)GROUPS; ++k) if (run & (1u << k)) group_run(s.s[k][0][c], s.s[k][1][c], s.c[k], x);
    }
    i32 pk = 0;
    side_out(l, s.dc[0], pk);
    side_out(r, s.dc[1], pk);
    s.peak = pk;
    LT_SYNC();
}

}  // namespace lt
