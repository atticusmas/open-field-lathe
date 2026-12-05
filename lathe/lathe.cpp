// lathe: a passive program equaliser in the unit's own lists of effects (level 8 of the base, its values as heard at
// level 10), after the 1950s tube program EQs: a passive LC network (a low boost and a low cut at one switch
// frequency, a high peak with its bandwidth, a high cut shelf) and a tube make-up stage's faint colour. A card only:
// no place of the firmware, no table of changes, nothing of TE's code. Its page is put together on the unit from
// TE's own master EQ page (tools/lathe_face.py), with the response curve painted over it.
//
//   The four knobs (and the LFOs):  low boost (blue), low atten (ochre), high boost (grey), high atten (orange),
//                                   0 .. 100 each (0 .. 10 on the page's scale), all 0 when picked: flat
//   Shift and the four knobs:       the low frequency (20, 30, 60, 100 Hz), the high peak's bandwidth (0 sharp .. 10
//                                   broad), the high frequency (3, 4, 5, 8, 10, 12, 16 kHz), the high cut's frequency
//                                   (5, 10, 20 kHz). Kept with the sound (level 7, `lathe_sw`), with the master in
//                                   the base's store, and with each train wagon (base 44's hosted settings).
//
// Threads: lathe_process on the audio thread (the base's call, once a block, at each place that plays it);
// lathe_reset, lathe_shown, lathe_changed and lathe_frame on the display thread; lathe_input on the key thread.
// The freeze rule (research/reports/2026-11-30/freeze-advisory.md): every function that loops over the frames ends
// with one CSYNC before it returns (LT_SYNC in lathe_dsp.h).
#include "build_r6e_card.h"
#include "lathe_dsp.h"
#include "lathe_mag.h"
#include "lathe_wagon.h"

typedef unsigned u32;
typedef int i32;

extern "C" const Op1fCard op1f_card_lathe OP1F_NAMED("op1f_card_lathe");

enum { ASK = 0, BLOCK_LEVEL_8 = 44, FRAME_LEVEL_4 = 40, INPUT_LEVEL_2 = 36 };
enum { PLACES = 17 + 64 };                              // 0..15 the sounds, 16 the master, 17.. the hosted wagons 0..63
enum { VALID = 1u << 16 };
// the switches as one word: low freq | high freq << 4 | width << 8 | cut freq << 12
enum { LF_MOST = 3, HF_MOST = 6, BW_MOST = 10, CF_MOST = 2 };
enum { SW_START = 2u | 4u << 4 | 5u << 8 | 2u << 12 };   // 60 Hz, 10 kHz, width 5, 20 kHz
static inline u32 sw_lf(u32 w) { return w & 15u; }
static inline u32 sw_hf(u32 w) { return (w >> 4) & 15u; }
static inline u32 sw_bw(u32 w) { return (w >> 8) & 15u; }
static inline u32 sw_cf(u32 w) { return (w >> 12) & 15u; }
static inline u32 sw_make(u32 lf, u32 hf, u32 bw, u32 cf) { return lf | hf << 4 | bw << 8 | cf << 12; }

static_assert(sizeof(lt::State) <= 256u, "the recipe's state_bytes hold a place's state");

static inline u32 place_index(u32 place) {
    if (place <= 16u) return place;
    if (place >= 32u && place < 96u) return 17u + (place - 32u);
    return PLACES;                                      // none of ours
}

// What the frame function hands the audio thread, and back: single words.
static volatile u32 sw[PLACES];                         // each place's switches (VALID once read)
static volatile u32 hosted_seen[2];                     // bit n: hosted instance n has played (written by the audio thread only)

// ---------------------------------------------------------------- the sound, on the audio thread

extern "C" void lathe_process(const Op1fEffectBlock* b) OP1F_NAMED("lathe_process");
extern "C" void lathe_process(const Op1fEffectBlock* b) {
    if (b->bytes < (u32)BLOCK_LEVEL_8 || b->state == 0 || b->frames != 64u) return;
    u32 pi = place_index(b->place);
    u32 w = pi < (u32)PLACES ? sw[pi] : 0u;
    if (pi >= 17u && pi < (u32)PLACES) {
        u32 n = pi - 17u, bit = 1u << (n & 31u);
        if (!(hosted_seen[n >> 5] & bit)) hosted_seen[n >> 5] |= bit;
    }
    if (!(w & (u32)VALID)) w = (u32)SW_START;
    const int* v = b->values;
    lt::Values x = { v[0], v[1], v[2], v[3], sw_lf(w), sw_hf(w), sw_bw(w), sw_cf(w) };
    lt::block(*(lt::State*)b->state, b->left, b->right, x, b->fresh);
}

// ---------------------------------------------------------------- what the base tells the display thread

static volatile u32 shown_where, shown_how;
extern "C" void lathe_shown(unsigned where, unsigned how) OP1F_NAMED("lathe_shown");
extern "C" void lathe_shown(unsigned where, unsigned how) { shown_where = where; shown_how = how; }

static u32 reread_mask;                                 // bit p: place p (0..16) to read again; the display thread's alone
static u32 reread_hosted[2];
extern "C" void lathe_changed(unsigned where, unsigned which, unsigned how) OP1F_NAMED("lathe_changed");
extern "C" void lathe_changed(unsigned where, unsigned which, unsigned how) {
    (void)how;
    if (where == (unsigned)OP1F_KEEP_SYNTH) reread_mask |= 1u << (which & 7u);
    else if (where == (unsigned)OP1F_KEEP_DRUM) reread_mask |= 1u << (8u + (which & 7u));
    else if (where == (unsigned)OP1F_KEEP_MASTER) reread_mask |= 1u << 16;
    else if (where == (unsigned)OP1F_KEEP_HOSTED && which < 64u) reread_hosted[which >> 5] |= 1u << (which & 31u);
}

extern "C" void lathe_reset(unsigned place, void* state) OP1F_NAMED("lathe_reset");
extern "C" void lathe_reset(unsigned place, void* state) {
    if (state) ((lt::State*)state)->magic = 0;           // the next block starts the place anew
    if (place >= 32u && place < 96u) reread_hosted[(place - 32u) >> 5] |= 1u << ((place - 32u) & 31u);   // a wagon readied
}

// ---------------------------------------------------------------- the keys: shift + a knob turns the switches

static volatile u32 clicks;                              // a count of clicks (the low bits) and the last knob (bits 28, 29):
                                                         // the key thread alone writes it; the frame takes what is new
static volatile int pending[4];                          // shift-held turns, in the firmware's 1024ths of a step: a running
                                                         // count the key thread alone writes; the frame takes what is new
extern "C" int lathe_input(const Op1fInput* e) OP1F_NAMED("lathe_input");
extern "C" int lathe_input(const Op1fInput* e) {
    if (e->bytes < (u32)INPUT_LEVEL_2 || !e->mine) return 0;
    if (e->what == (u32)OP1F_TURN && e->key < 4u && e->shift) {
        pending[e->key] += e->turn;
        return 1;
    }
    // a knob's click puts its value back to 0, as TE's own master EQ page does with its bands; shift + click does
    // nothing there, and nothing here (both taken, so the unit does nothing with them under our page)
    if ((e->what == (u32)OP1F_DOWN || e->what == (u32)OP1F_DOWN_SHIFT) && e->key >= 54u && e->key <= 57u) {
        if (e->what == (u32)OP1F_DOWN && !e->shift) clicks = clicks + 1u + ((e->key - 54u) << 28) - (clicks & 0x30000000u);
        return 1;
    }
    if (e->what == (u32)OP1F_UP && e->key >= 54u && e->key <= 57u) return 1;
    return 0;                                           // a plain turn goes to the unit: it moves our four values
}

// ---------------------------------------------------------------- the kept switches

static const char KEY[] = "lathe_sw";
static const char LOG_FILE[] = "../src/main/lathe.cpp";

static int where_of(u32 place, unsigned* where, unsigned* which) {
    if (place < 8u) { *where = OP1F_KEEP_SYNTH; *which = place; return 1; }
    if (place < 16u) { *where = OP1F_KEEP_DRUM; *which = place - 8u; return 1; }
    if (place == 16u) { *where = OP1F_KEEP_MASTER; *which = 0; return 1; }
    if (place >= 32u && place < 96u) { *where = OP1F_KEEP_HOSTED; *which = place - 32u; return 1; }
    return 0;
}

// our own form only: [lf,hf,bw,cf], or {"lathe_sw":[...]} inside a wagon's object: the first four numbers found
static int parse(const char* t, u32* out) {
    u32 got = 0, n[4] = { 0, 0, 0, 0 };
    while (*t && got < 4u) {
        if (*t >= '0' && *t <= '9') {
            u32 v = 0;
            while (*t >= '0' && *t <= '9') { v = v * 10u + (u32)(*t - '0'); if (v > 99u) v = 99u; ++t; }
            n[got++] = v;
        } else ++t;
    }
    if (got < 4u) return 0;
    *out = sw_make(n[0] > (u32)LF_MOST ? (u32)LF_MOST : n[0], n[1] > (u32)HF_MOST ? (u32)HF_MOST : n[1],
                   n[2] > (u32)BW_MOST ? (u32)BW_MOST : n[2], n[3] > (u32)CF_MOST ? (u32)CF_MOST : n[3]);
    return 1;
}

static void read_place(u32 place) {
    unsigned where, which;
    u32 pi = place_index(place);
    if (pi >= (u32)PLACES || !where_of(place, &where, &which)) return;
    char text[64];
    u32 w = (u32)SW_START;
    int r = op1f_value_get(&op1f_card_lathe, where, which, KEY, text, sizeof text);
    if (r > 0) { u32 got; if (parse(text, &got)) w = got; }
    sw[pi] = w | (u32)VALID;
}

static char* put(char* p, const char* s) { while (*s) *p++ = *s++; *p = 0; return p; }
static char* put_digit(char* p, u32 v) { if (v >= 10u) { *p++ = '1'; v -= 10u; } *p++ = (char)('0' + v); *p = 0; return p; }

static u32 unsaved_place = 0xffffffffu;                 // a place whose switches changed and are not yet kept
static void write_place(u32 place) {
    unsigned where, which;
    u32 pi = place_index(place);
    if (pi >= (u32)PLACES || !where_of(place, &where, &which)) return;
    u32 w = sw[pi];
    char text[24], *q = text;
    q = put(q, "["); q = put_digit(q, sw_lf(w)); q = put(q, ","); q = put_digit(q, sw_hf(w)); q = put(q, ",");
    q = put_digit(q, sw_bw(w)); q = put(q, ","); q = put_digit(q, sw_cf(w)); put(q, "]");
    if (op1f_value_set(&op1f_card_lathe, where, which, KEY, text) == 0) unsaved_place = 0xffffffffu;
    else unsaved_place = place;                         // again at the next frame
}

static int taken[4];                                     // what the frame has taken of `pending`

// the switches at `place` moved by the turns taken: one setting a detent (lathe 1 took four, two for the width: the
// knob gate's walk read that as a stepped value lagging TE's)
static int take_turns(u32 place) {
    static int part[4];
    int got[4];
    for (int k = 0; k < 4; ++k) { int c = pending[k]; got[k] = c - taken[k]; taken[k] = c; }
    u32 pi = place_index(place);
    if (pi >= (u32)PLACES) return 0;
    u32 w = sw[pi];
    if (!(w & (u32)VALID)) { read_place(place); w = sw[pi]; }
    i32 lf = (i32)sw_lf(w), hf = (i32)sw_hf(w), bw = (i32)sw_bw(w), cf = (i32)sw_cf(w);
    static const int PER[4] = { 1, 1, 1, 1 };            // one setting a detent, as TE steps its own stepped values
    int moved = 0;
    for (int k = 0; k < 4; ++k) {
        if (got[k] == 0) continue;
        part[k] += got[k];
        int unit = PER[k] * 1024, steps = 0;
        while (part[k] >= unit) { part[k] -= unit; ++steps; }
        while (part[k] <= -unit) { part[k] += unit; --steps; }
        if (steps == 0) continue;
        if (k == 0) lf = lt::clampv(lf + steps, 0, LF_MOST);
        else if (k == 1) bw = lt::clampv(bw + steps, 0, BW_MOST);
        else if (k == 2) hf = lt::clampv(hf + steps, 0, HF_MOST);
        else cf = lt::clampv(cf + steps, 0, CF_MOST);
        moved = 1;
    }
    if (!moved) return 0;
    u32 nw = sw_make((u32)lf, (u32)hf, (u32)bw, (u32)cf) | (u32)VALID;
    if (nw != sw[pi]) { sw[pi] = nw; write_place(place); return 1; }
    return 0;
}

// ---------------------------------------------------------------- the page

#include "lathe_curve.h"

extern "C" void lathe_frame(const Op1fFrame* now) OP1F_NAMED("lathe_frame");
extern "C" void lathe_frame(const Op1fFrame* now) {
    if (now->bytes < (u32)FRAME_LEVEL_4) return;
    static u32 started;
    if (!started) { started = 1; reread_mask = 0x1ffffu; }
    // the switches of each sound place and the master, read once at the start and after the base says they changed
    if (reread_mask) {
        for (u32 p = 0; p < 17u; ++p) if (reread_mask & (1u << p)) read_place(p);
        reread_mask = 0;
    }
    // the hosted wagons: read when first heard of, and when the host handed another text
    static u32 hosted_read[2];
    for (u32 h = 0; h < 2u; ++h) {
        u32 fresh = (hosted_seen[h] & ~hosted_read[h]) | reread_hosted[h];
        if (!fresh) continue;
        for (u32 i = 0; i < 32u; ++i) if (fresh & (1u << i)) read_place(32u + h * 32u + i);
        hosted_read[h] |= fresh;
        reread_hosted[h] = 0;
    }
    if (unsaved_place != 0xffffffffu) write_place(unsaved_place);
    u32 how = shown_how, where = shown_where;
    int up = now->page == &op1f_card_lathe && (how & (u32)OP1F_SHOWN_UP);
    if (up) take_turns(where);
    else for (int k = 0; k < 4; ++k) taken[k] = pending[k];   // turns while the page was not up are dropped
    static u32 clicks_taken;
    {
        u32 c = clicks;                                  // a single word: the count and the knob together
        if ((c & 0x0fffffffu) != (clicks_taken & 0x0fffffffu)) {
            if (up) op1f_param_set(&op1f_card_lathe, ASK, where, (c >> 28) & 3u, 0);
            clicks_taken = c;
        }
    }
    lathe_page(now, up, where, how);
}
