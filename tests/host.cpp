// lathe's DSP on the Mac: the same lathe_dsp.h the unit runs, driven from the command line, for the tests in
// tests/run_tests.py. Every mode writes plain text on stdout.
//   host ir   LB LA HB HA LF HF BW CF BLOCKS        the impulse response (an impulse of 2^28 into both sides), left
//   host sine LB LA HB HA LF HF BW CF BLOCKS HZ AMP  a sine (AMP in 1/1000 of full scale), the left output
//   host soak SEED BLOCKS                            random values every few blocks, loud noise and sines in; checks
//                                                    the output for wraps (a sample-to-sample jump over 1.5 full scale
//                                                    where the input moved under half full scale)
//                                                    and prints the counts
//   host coefs|curve LB LA HB HA LF HF BW CF        the two groups' words, or the page's curve (quarter dB, LT_K points)
//   host dry  BLOCKS                                 all values 0 with quiet noise in: prints the largest difference
//                                                    from the input (the tube's colour only), in LSB
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include "../lathe_dsp.h"
#include "../lathe_mag.h"

using namespace lt;

static State st;

static void run(int* l, int* r, const Values& v, int fresh) { block(st, l, r, v, fresh); }

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    const char* mode = argv[1];
    memset(&st, 0, sizeof st);
    if (!strcmp(mode, "ir") || !strcmp(mode, "sine")) {
        Values v = { atoi(argv[2]), atoi(argv[3]), atoi(argv[4]), atoi(argv[5]),
                     (u32)atoi(argv[6]), (u32)atoi(argv[7]), (u32)atoi(argv[8]), (u32)atoi(argv[9]) };
        int blocks = atoi(argv[10]);
        double hz = argc > 11 ? atof(argv[11]) : 0, amp = argc > 12 ? atof(argv[12]) / 1000.0 : 0;
        long n = 0;
        for (int b = 0; b < blocks; ++b) {
            int l[64], r[64];
            for (int i = 0; i < 64; ++i, ++n) {
                double x = !strcmp(mode, "ir") ? (n == 0 ? 268435456.0 : 0.0) : amp * 2147483647.0 * sin(2 * M_PI * hz * n / 44100.0);
                l[i] = r[i] = (int)x;
            }
            run(l, r, v, b == 0);
            for (int i = 0; i < 64; ++i) printf("%d\n", l[i]);
        }
        return 0;
    }
    if (!strcmp(mode, "soak")) {
        unsigned seed = (unsigned)atoi(argv[2]), blocks = (unsigned)atoi(argv[3]);
        srand(seed);
        Values v = { 0, 0, 0, 0, 2, 4, 5, 2 };
        int lastl = 0, lastr = 0; long long lastin = 0; long wraps = 0, clipped = 0; double ph = 0;
        for (unsigned b = 0; b < blocks; ++b) {
            if (rand() % 6 == 0) {                      // a knob moves (as an LFO might: a step or a jump)
                int k = rand() % 4, *p = k == 0 ? &v.low_boost : k == 1 ? &v.low_cut : k == 2 ? &v.high_boost : &v.high_cut;
                *p = rand() % 3 ? clampv(*p + rand() % 11 - 5, 0, 100) : rand() % 101;
            }
            if (rand() % 400 == 0) { v.low_f = rand() % 4; v.high_f = rand() % 7; v.width = rand() % 11; v.cut_f = rand() % 3; }
            int l[64], r[64];
            int loud = (b / 2000) % 3;                   // quiet, loud, full scale square-ish
            for (int i = 0; i < 64; ++i) {
                ph += 2 * M_PI * (40 + 30 * sin(b * 0.001)) / 44100.0;
                double s = sin(ph) + 0.3 * ((rand() / (double)RAND_MAX) - 0.5);
                double a = loud == 0 ? 0.05 : loud == 1 ? 0.7 : 1.0;
                double x = a * s; if (loud == 2) x = x > 0 ? 1.0 : -1.0;
                if (x > 0.9999) x = 0.9999; if (x < -0.9999) x = -0.9999;
                l[i] = (int)(x * 2147483647.0); r[i] = (int)(-x * 2147483647.0);
            }
            int inl[64];
            for (int i = 0; i < 64; ++i) inl[i] = l[i];
            run(l, r, v, 0);
            for (int i = 0; i < 64; ++i) {
                long long dl = (long long)l[i] - lastl, dr = (long long)r[i] - lastr;
                long long din = (long long)inl[i] - lastin;   // a wrap: a jump of the output by more than 1.5 full scale
                lastin = inl[i];                               // where the input moved less than half full scale
                if ((llabs(dl) > 3221225472LL || llabs(dr) > 3221225472LL) && llabs(din) < 1073741824LL) ++wraps;
                if (l[i] == 2147483647 || l[i] == -2147483647 - 1) ++clipped;
                lastl = l[i]; lastr = r[i];
            }
        }
        printf("wraps %ld clipped %ld\n", wraps, clipped);
        return wraps ? 1 : 0;
    }
    if (!strcmp(mode, "coefs") || !strcmp(mode, "curve")) {     // coefs|curve LB LA HB HA LF HF BW CF
        Values v = { atoi(argv[2]), atoi(argv[3]), atoi(argv[4]), atoi(argv[5]),
                     (u32)atoi(argv[6]), (u32)atoi(argv[7]), (u32)atoi(argv[8]), (u32)atoi(argv[9]) };
        Group c[GROUPS];
        coefs_of(c, v);
        if (!strcmp(mode, "coefs")) {
            for (int k = 0; k < GROUPS; ++k) { const i32* w = &c[k].a1; for (int n = 0; n < WORDS; ++n) printf("%d ", w[n]); printf("\n"); }
        } else {
            for (int i = 0; i < LT_K; ++i) { int q = 0; for (int k = 0; k < GROUPS; ++k) q += group_qdb(c[k], (u32)i); printf("%d\n", q); }
        }
        return 0;
    }
    if (!strcmp(mode, "dry")) {
        int blocks = atoi(argv[2]);
        Values v = { 0, 0, 0, 0, 2, 4, 5, 2 };
        long long worst = 0; double ph = 0;
        for (int b = 0; b < blocks; ++b) {
            int l[64], r[64], in[64];
            for (int i = 0; i < 64; ++i) { ph += 2 * M_PI * 440 / 44100.0; in[i] = l[i] = r[i] = (int)(0.01 * 2147483647.0 * sin(ph)); }
            run(l, r, v, b == 0);
            if (b > 100) for (int i = 0; i < 64; ++i) { long long d = llabs((long long)l[i] - in[i]); if (d > worst) worst = d; }
        }
        printf("worst %lld\n", worst);
        return 0;
    }
    return 2;
}
