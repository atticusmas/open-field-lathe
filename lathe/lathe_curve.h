// lathe's page, on the display thread: TE's EQ columns and handles (lathe.svg, made on the unit from its own eq.svg),
// the four handles moved to the values as the sound plays them, the labels in TE's letters, and the response curve
// painted over the columns with soft edges, as TE's EQ page draws its own (a 1.3 px line in TE's EQ-line colour),
// behind the handles. Included by lathe.cpp once, after its kept switches.
//
// The curve: LT_K points across the screen (x = 8 i, 20 Hz to 20 kHz on a log scale, 160 px a decade), each the sum
// of the two groups' gains worked out from the coefficients the sound plays (lathe_mag.h; sixteenths of a dB), at
// 3 px a dB about the 0 dB tick (y 116.1). It is drawn into a cover mask when what it shows changes, and the mask is
// painted every frame in strips of 16 columns, each only as tall as the curve is there.

enum { MY0 = 50, MH = 132, MW = 480, STRIPS = MW / 16 };
enum { ZERO16 = 1858, PER_SDB16 = 3, HALF_WIDTH16 = 10 };       // 116.1 px in 16ths; 3 px a dB (3 16ths a 16th of a dB); the line 1.3 px wide
// The handles use their whole groove, as the original's knobs turn 0 .. 10 (the owner, 2026-12-03: "have the atten
// sliders start at the top and let you go down all the way"): a boost from the groove's bottom (0) to its top (10), an
// atten from its top (0) to its bottom (10). Their middles travel y 170 .. 62 (the file draws them at 170), 1.08 px
// a value, 1106 1024ths. The 0 dB tick no longer anchors them; the curve is the picture in dB.
enum { HANDLE_TOP_DY = -110592, HANDLE_PER = 1106 };
static const unsigned CURVE = OP1F_COLOUR(0x33, 0x1c, 0x29);      // TE's EQ line (eq.svg's eqline)
static const char LOW_F[4][8] = { "20 HZ", "30 HZ", "60 HZ", "100 HZ" };
static const char HIGH_F[7][8] = { "3 KHZ", "4 KHZ", "5 KHZ", "8 KHZ", "10 KHZ", "12 KHZ", "16 KHZ" };
static const char CUT_F[3][8] = { "5 KHZ", "10 KHZ", "20 KHZ" };
static const char NAME[4][6] = { "BOOST", "ATTEN", "BOOST", "ATTEN" };
static const char SHIFT_NAME[4][6] = { "LOW", "WIDTH", "HIGH", "ATTEN" };
static const int COLUMN_X[4] = { 60, 180, 300, 420 };

static unsigned char mask[MH * MW];
static struct Page {
    void* doc;
    u32 made, stood, said;
    void* handle[4];
    int value_was[4], dy_was[4];
    u32 sw_was, shift_was, off_was, words_set;
    int curve_sig[9];
    int target[LT_K], shown[LT_K];                     // the curve as the sound plays it, and as the page shows it now
    u32 easing, drawn;
    signed char strip_lo[STRIPS], strip_hi[STRIPS];   // rows of the mask the curve takes in each strip (lo > hi: none)
} pg;


static void make_page() {
    pg.doc = op1f_picture(&op1f_card_lathe, "lathe.svg");
    if (pg.doc == 0) return;
    for (int i = 0; i < 4; ++i) {
        char n[3] = { 'h', (char)('0' + i), 0 };
        pg.handle[i] = op1f_node(pg.doc, n);
        pg.value_was[i] = -1000; pg.dy_was[i] = 0x7fffffff;
    }
    pg.sw_was = 0xffffffffu; pg.shift_was = 2; pg.off_was = 2;
    for (int i = 0; i < 9; ++i) pg.curve_sig[i] = -100000;
    for (int s = 0; s < STRIPS; ++s) { pg.strip_lo[s] = 1; pg.strip_hi[s] = 0; }
}

// ---- the curve

// lathe 2: the curve from the coefficients the sound plays (lathe_mag.h), section by section, at the LT_K frequencies
static void curve_points(const int* v, u32 w, int* y16) {
    lt::Values x = { v[0], v[1], v[2], v[3], sw_lf(w), sw_hf(w), sw_bw(w), sw_cf(w) };
    lt::Group c[lt::GROUPS];
    lt::coefs_of(c, x);
    for (int i = 0; i < LT_K; ++i) {
        int q = 0;
        for (int k = 0; k < (int)lt::GROUPS; ++k) q += lt::group_qdb(c[k], (u32)i);
        int y = ZERO16 - q * PER_SDB16;
        int top = MY0 * 16, bottom = (MY0 + MH - 1) * 16;
        y16[i] = y < top ? top : y > bottom ? bottom : y;
    }
}

// the handles' boxes (32.4 x 15.3 about their middles), where the curve is not drawn: they lie over it, as on TE's page
static int under_handle(int x, int row, const int* hy) {
    for (int k = 0; k < 4; ++k) {
        int dx = x - COLUMN_X[k];
        if (dx < -17 || dx > 17) continue;
        int dy = row - hy[k];
        if (dy >= -9 && dy <= 9) return 1;
    }
    return 0;
}

static void raster(const int* y16, const int* hy) {
    for (int s = 0; s < STRIPS; ++s) {                   // the last curve taken away
        for (int r = pg.strip_lo[s]; r <= pg.strip_hi[s]; ++r) {
            unsigned char* m = mask + r * MW + s * 16;
            for (int c = 0; c < 16; ++c) m[c] = 0;
        }
        pg.strip_lo[s] = (signed char)127; pg.strip_hi[s] = (signed char)-1;
    }
    for (int x = 0; x < MW; ++x) {
        int i = x >> 3, f = x & 7;
        int ya = y16[i] + (((y16[i + 1] - y16[i]) * f) >> 3);
        int x1 = x + 1, i1 = x1 >> 3, f1 = x1 & 7;
        int yb = i1 >= LT_K - 1 ? y16[LT_K - 1] : y16[i1] + (((y16[i1 + 1] - y16[i1]) * f1) >> 3);
        int lo = (ya < yb ? ya : yb) - HALF_WIDTH16, hi = (ya > yb ? ya : yb) + HALF_WIDTH16;
        int r0 = (lo >> 4) - MY0, r1 = (hi >> 4) - MY0;
        if (r0 < 0) r0 = 0;
        if (r1 > MH - 1) r1 = MH - 1;
        int s = x >> 4;
        for (int r = r0; r <= r1; ++r) {
            int top = (r + MY0) * 16, bottom = top + 16;
            int a = lo > top ? lo : top, b = hi < bottom ? hi : bottom;
            int cover = (b - a) * 16;
            if (cover <= 0) continue;
            if (under_handle(x, r + MY0, hy)) continue;
            mask[r * MW + x] = (unsigned char)(cover > 255 ? 255 : cover);
            if (r < pg.strip_lo[s]) pg.strip_lo[s] = (signed char)r;
            if (r > pg.strip_hi[s]) pg.strip_hi[s] = (signed char)r;
        }
    }
}

static void paint_curve(void* canvas) {
    if (canvas == 0) return;
    for (int s = 0; s < STRIPS; ++s) {
        int lo = pg.strip_lo[s], hi = pg.strip_hi[s];
        if (lo > hi) continue;
        op1f_paint_mask(canvas, s * 16, MY0 + lo, 16, hi - lo + 1, mask + lo * MW + s * 16, MW, CURVE);
    }
}

// ---- the words and the handles

static void dress(const Op1fFrame* now, u32 where, u32 how) {
    u32 pi = place_index(where);
    u32 w = pi < (u32)PLACES ? sw[pi] : (u32)SW_START;
    if (!(w & (u32)VALID)) w = (u32)SW_START;
    w &= 0xffffu;
    int v[4];
    for (u32 i = 0; i < 4u; ++i) {
        int x = 0;
        if (op1f_param_heard(&op1f_card_lathe, ASK, where, i, &x) != 0) op1f_param_get(&op1f_card_lathe, ASK, where, i, &x);
        v[i] = x < 0 ? 0 : x > 100 ? 100 : x;
    }
    u32 shift = now->shift ? 1u : 0u, off = (how & (u32)OP1F_SHOWN_OFF) ? 1u : 0u;
    int hy[4];
    for (int k = 0; k < 4; ++k) {                         // boosts rise from the bottom, attenuations fall from the top
        int dy = (k & 1) ? HANDLE_TOP_DY + v[k] * HANDLE_PER : -v[k] * HANDLE_PER;
        hy[k] = (dy + 170 * 1024 + 512) >> 10;
        if (dy != pg.dy_was[k] && pg.handle[k]) {
            int m[9] = { 1024, 0, 0, 0, 1024, 0, 0, dy, 1024 };
            op1f_move(pg.handle[k], m);
            pg.dy_was[k] = dy;
        }
    }
    if (w != pg.sw_was || shift != pg.shift_was) {
        char t[12], *q;
        const char* top[4] = { LOW_F[sw_lf(w)], LOW_F[sw_lf(w)], HIGH_F[sw_hf(w)], CUT_F[sw_cf(w)] };
        if (shift) { q = put(t, "WIDTH "); put_digit(q, sw_bw(w)); top[1] = t; }
        static const char TN[4][3] = { "t0", "t1", "t2", "t3" }, SN[4][3] = { "s0", "s1", "s2", "s3" }, NN[4][3] = { "n0", "n1", "n2", "n3" };
        for (int k = 0; k < 4; ++k) {
            op1f_text_set(pg.doc, shift ? SN[k] : TN[k], top[k], 110, OP1F_CENTRE);
            op1f_text_set(pg.doc, shift ? TN[k] : SN[k], "", 110, OP1F_CENTRE);
            if (shift != pg.shift_was) op1f_text_set(pg.doc, NN[k], shift ? SHIFT_NAME[k] : NAME[k], 110, OP1F_CENTRE);
        }
        pg.sw_was = w; pg.shift_was = shift;
    }
    if (off != pg.off_was) { op1f_text_set(pg.doc, "of", off ? "OFF" : "", 40, OP1F_LEFT); pg.off_was = off; }
    int sig[9] = { v[0], v[1], v[2], v[3], (int)w, hy[0], hy[1], hy[2], hy[3] };
    int same = 1;
    for (int i = 0; i < 9; ++i) if (sig[i] != pg.curve_sig[i]) same = 0;
    if (!same) {
        curve_points(v, w, pg.target);
        for (int i = 0; i < 9; ++i) pg.curve_sig[i] = sig[i];
        pg.easing = 1;
        if (!pg.drawn) { for (int i = 0; i < LT_K; ++i) pg.shown[i] = pg.target[i]; pg.drawn = 1; }
    }
    // the curve eases to what the sound plays, a third of the way a frame (about half a second at 30 frames), as TE's
    // own EQ page eases its curve after a click; the handles do not ease
    if (pg.easing) {
        int moving = 0;
        for (int i = 0; i < LT_K; ++i) {
            int d = pg.target[i] - pg.shown[i];
            int step = (d * 21845) >> 16;                 // a third, by a multiply (d is a few thousand 16ths at most)
            if (step == 0) step = d;
            pg.shown[i] += step;
            moving |= pg.shown[i] != pg.target[i];
        }
        raster(pg.shown, hy);
        pg.easing = moving;
    }
    paint_curve(now->canvas);
}

static void lathe_page(const Op1fFrame* now, int up, u32 where, u32 how) {
    // the page is made at its first show or the effect's first block, never at the start, and stands in for T3's page
    if (!pg.made && (up || hosted_seen[0] || hosted_seen[1])) {
        pg.made = 1;
        make_page();
        op1f_log(3, LOG_FILE, 1, "lathe: its page made (%s)", up ? "first shown" : "first played on a wagon");
    }
    if (pg.made && !pg.stood && pg.doc) {
        if (op1f_page_stand_in(&op1f_card_lathe, ASK, pg.doc)) pg.stood = 1;
        else if (!pg.said) {
            pg.said = 1;
            op1f_log(2, LOG_FILE, 2, "lathe: the base did not take its page; T3 shows the base's blank page with the name");
        }
    }
    if (up && pg.doc) dress(now, where, how);
}
