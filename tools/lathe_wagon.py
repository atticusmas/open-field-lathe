#!/usr/bin/env python3
"""lathe_wagon.py: lathe's own picture on an fx train wagon (fx train 26 and later; module/op1f_wagon_art.h), written to
lathe/lathe_wagon.h as `lathe_wagon_art`.

A drawing of ours, in the train's own manner: a record-cutting lathe on its cabinet, its platter and disc, the cutting
head on its carriage, the microscope over it, and two knob dots (blue and orange) on the cabinet. Grey #A2A4A6
lines 1.3 px wide, near-black #000005 fills, #CDD0C2 for the small light parts, a darker grey #5B6670 for the disc's
groove. A picture made of pixels cannot be put together on the unit from its own files, so it is drawn here
(the TE-assets rule's case for a redraw); it copies no picture of TE's.

Drawn 8x larger with PIL, then each 8 x 8 block averaged: in its colours on black (the soft edges mixed on black, as
the header asks), and in white for the cover; a pixel covered less than a quarter is see-through.
  python3 -I tools/lathe_wagon.py [preview.png]
Needs PIL (a Python with numpy and PIL).
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent.parent
W, H, SS = 60, 50, 8
X, Y = 5, 94                                               # its top-left: x in the wagon's frame, y on the train's page
GREY, BLACK, CREAM, DIM = (0xA2, 0xA4, 0xA6), (0x00, 0x00, 0x05), (0xCD, 0xD0, 0xC2), (0x5B, 0x66, 0x70)
BLUE, ORANGE = (0x3C, 0x60, 0x87), (0xCC, 0x1F, 0x00)
LW = 1.3


def draw(d, white=False):
    s = SS
    col = (lambda c: (255, 255, 255)) if white else (lambda c: c)
    lw = int(round(LW * s))

    def box(x0, y0, x1, y1, fill, line):
        d.rectangle([x0 * s, y0 * s, x1 * s, y1 * s], fill=col(fill), outline=col(line), width=lw)

    def ell(cx, cy, rx, ry, fill, line, w=LW):
        d.ellipse([(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s], fill=col(fill) if fill else None, outline=col(line), width=int(round(w * s)))

    def ln(x0, y0, x1, y1, c, w=LW):
        d.line([x0 * s, y0 * s, x1 * s, y1 * s], fill=col(c), width=int(round(w * s)))

    # the cabinet, its plinth and a little window
    box(5, 26, 55, 47, BLACK, GREY)
    ln(4, 47.5, 56, 47.5, GREY)
    box(34, 31, 50, 37, BLACK, DIM)
    ell(10.5, 41, 1.8, 1.8, BLUE, BLUE, 0.8)
    ell(16, 41, 1.8, 1.8, ORANGE, ORANGE, 0.8)
    # the platter and the disc on the cabinet's top
    ell(22, 23, 17, 4.6, BLACK, GREY)
    ell(22, 22.4, 13, 3.4, None, DIM, 1.0)
    ell(22, 22.2, 7.5, 2.0, None, DIM, 0.8)
    ell(22, 22, 1.3, 1.0, CREAM, CREAM, 0.6)
    # the carriage's rail, the cutting head and its stylus
    ln(30, 13, 55, 13, GREY)
    ln(53, 13, 53, 26, GREY)
    box(36, 9, 44, 17, BLACK, GREY)
    ln(38, 17, 34, 21.5, CREAM, 1.0)
    # the microscope over the head
    ln(46, 3, 42, 9, GREY)
    ell(46.8, 2.6, 1.9, 1.4, BLACK, GREY, 1.0)


def make(preview=None):
    big = Image.new('RGB', (W * SS, H * SS), (0, 0, 0)); draw(ImageDraw.Draw(big))
    cov = Image.new('RGB', (W * SS, H * SS), (0, 0, 0)); draw(ImageDraw.Draw(cov), white=True)
    small = big.resize((W, H), Image.BOX); cover = cov.convert('L').resize((W, H), Image.BOX)
    colours, index, pixels = [0], {}, []
    for y in range(H):
        for x in range(W):
            if cover.getpixel((x, y)) < 64:
                pixels.append(0); continue
            r, g, b = small.getpixel((x, y))
            c = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
            if c not in index:
                index[c] = len(colours); colours.append(c)
            pixels.append(index[c])
    assert len(colours) <= 256, len(colours)
    out = ['// Made by tools/lathe_wagon.py: do not edit. lathe\'s own picture on an fx train wagon (ours, no TE picture).',
           '#pragma once', '#include "op1f_wagon_art.h"',
           'static const unsigned short lathe_wagon_colours[%d] = { %s };' % (len(colours), ', '.join('0x%04x' % c for c in colours)),
           'static const unsigned char lathe_wagon_pixels[%d] = { %s };' % (len(pixels), ','.join(str(p) for p in pixels)),
           'extern "C" const Op1fWagonArt lathe_wagon_art OP1F_NAMED("lathe_wagon_art");',
           'extern "C" const Op1fWagonArt lathe_wagon_art = { OP1F_WAGON_ART_BYTES, %d, %d, %d, %d, %d, 0, lathe_wagon_colours, lathe_wagon_pixels };' % (X, Y, W, H, len(colours))]
    (HERE / 'lathe_wagon.h').write_text('\n'.join(out) + '\n')
    print('lathe_wagon.h: %d x %d, %d colours' % (W, H, len(colours)))
    if preview:
        p = Image.new('RGB', (W, H), (0, 0, 0))
        for y in range(H):
            for x in range(W):
                i = pixels[y * W + x]
                if i:
                    c = colours[i]; p.putpixel((x, y), (((c >> 11) & 31) << 3, ((c >> 5) & 63) << 2, (c & 31) << 3))
        p.resize((W * 6, H * 6), Image.NEAREST).save(preview)


if __name__ == '__main__':
    make(sys.argv[1] if len(sys.argv) > 1 else None)
