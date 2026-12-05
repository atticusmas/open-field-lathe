#!/usr/bin/env python3
"""lathe's page (lathe/lathe.svg.make, lathe/lathe_face.h), put together on the unit from its own master EQ page
(eq.svg, the mixer's T2): TE's four columns, their grooves and their four handles in the knobs' colours. Nothing of
TE's EQ curve, words or buttons is taken: the curve is painted by lathe.cpp, the words are op1f_text places in TE's
letters.

  python3 -I tools/lathe_face.py make [display]        writes the files
  python3 -I tools/lathe_face.py made DIR [display]    the picture the unit makes, into DIR (never a repository)

The page (480 x 216):
  column 1 (blue)    the low boost: its handle rises over the whole groove, 0 at the bottom, 10 at the top
  column 2 (ochre)   the low attenuation: its handle falls over the whole groove, 0 at the top, 10 at the bottom
  column 3 (grey)    the high boost: as the low boost
  column 4 (orange)  the high attenuation: as the low attenuation
  under each column  its name, 15 px, cream (BOOST, ATTEN, BOOST, ATTEN); with shift held, the switch the knob turns
                     then (LOW, WIDTH, HIGH, ATTEN)
  over each column   its frequency, 10 px: dim grey, cream with shift held (60 HZ, WIDTH 5, 10 KHZ, 20 KHZ)
  OFF                10 px, TE's orange, top left, while the effect is switched off
The labels over the columns stand at y 36, under markers' notice box (y 0..31), as the layout check wants.
"""
import os, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent              # op1f-packs/lathe
sys.path.insert(0, str(HERE.parent / 'scripts'))
from te_compose import (Pic, Page, text_box, check_words, made_picture, find_display, read_stock, f1)

EQ = ('eq.svg', 22337, '516cf065')                         # OS 1.7.3's own master EQ page
STOCK = [EQ]
CREAM, DIMGREY, ORANGE = '#CDD0C2', '#373D42', '#CC1F00'
COLUMNS = (60, 180, 300, 420)                              # the grooves' middles
LOW_FREQS = ['20 HZ', '30 HZ', '60 HZ', '100 HZ']
HIGH_FREQS = ['3 KHZ', '4 KHZ', '5 KHZ', '8 KHZ', '10 KHZ', '12 KHZ', '16 KHZ']
CUT_FREQS = ['5 KHZ', '10 KHZ', '20 KHZ']
WIDTHS = ['WIDTH %d' % w for w in range(11)]
NAMES = ['BOOST', 'ATTEN', 'BOOST', 'ATTEN']
SHIFT_NAMES = ['LOW', 'WIDTH', 'HIGH', 'ATTEN']
TOP_Y, BOTTOM_Y = 36, 190


def build(stock):
    eq = Pic(stock[0])
    p = Page(stock, STOCK)
    root_end = stock[0].index('>', stock[0].index('<svg')) + 1
    p.stretch(0, 0, root_end)                              # the head of the EQ page's picture
    p.a('<rect fill="#000005" x="-1" y="-1" width="482" height="222"/>')  # a black ground of ours (the EQ page has none)
    static = eq.find('static')
    # the static group's children: [0] CLEAN's pill, [1] MAX EQ's pill, [2] the glyphs of the labels, [3] the column
    # lines, then the label groups, the four grooves, and the LOW MID HIGH words: take the lines and the grooves only
    for c in static.children:
        gid = c.id or ''
        if gid.startswith('groove'):
            p.part(0, c)
        elif c.tag == 'g' and not gid and c.children and all(x.tag == 'line' for x in c.children) and len(c.children) == 3:
            p.part(0, c)                                   # the three column lines
    for gid in ('buttonlow', 'buttonmid', 'buttonhigh', 'buttonclean'):
        p.group('h%d' % ('buttonlow', 'buttonmid', 'buttonhigh', 'buttonclean').index(gid))
        p.inner(0, eq.find(gid))
        p.end()
        p.solid(gid, (0, 0, 0, 0))
    places = {}

    def hold(gid, x, y, col, h, align, ws):
        p.holder(gid, x, y, col, h, align=align, words=ws)
        places[gid] = [(w, text_box(x, y, h, w, align)) for w in ws]
    tops = [LOW_FREQS, LOW_FREQS + WIDTHS, HIGH_FREQS, CUT_FREQS]
    for i, x in enumerate(COLUMNS):
        hold('t%d' % i, x, TOP_Y, DIMGREY, 10, 'centre', tops[i])         # the frequency, dim
        hold('s%d' % i, x, TOP_Y, CREAM, 10, 'centre', tops[i])           # the same, cream: shift held
        hold('n%d' % i, x, BOTTOM_Y, CREAM, 15, 'centre', (NAMES[i], SHIFT_NAMES[i]))
    hold('of', 8, 4, ORANGE, 10, 'left', ('OFF',))
    p.stretch(0, stock[0].rindex('</svg'), len(stock[0]))
    return p, places


def check(places):
    # the dim and the cream label stand in one place and never show together: check each set alone
    a = {k: v for k, v in places.items() if not k.startswith('s')}
    b = {k: v for k, v in places.items() if not k.startswith('t')}
    return check_words(a, []) + check_words(b, [])


def make(display_arg=None):
    display = find_display(EQ[0], display_arg)
    if display is None:
        print('lathe_face: no copy of the unit\'s pictures (DISPLAY, or UNIT_DISPLAY): the page\'s file kept as it is')
        return
    stock = read_stock(display, STOCK)
    p, places = build(stock)
    bad = check(places)
    if bad:
        for b in bad:
            print('lathe_face: layout: %s' % (b,))
        sys.exit('lathe_face: the layout check fails: nothing written')
    data = p.instructions()
    made = made_picture(data, display, 'lathe_face')
    ours = sum(len(x[1].encode()) for x in p.pieces if x[0] == 'a')
    print('lathe.svg.make: %d bytes of instructions, %d of them ours; makes %d bytes; %d text places' % (len(data), ours, len(made), len(p.texts)))
    (HERE / 'lathe.svg.make').write_bytes(data)


if __name__ == '__main__':
    if sys.argv[1:2] == ['make']:
        make(sys.argv[2] if len(sys.argv) > 2 else None)
    elif sys.argv[1:2] == ['made'] and len(sys.argv) > 2:
        out = Path(sys.argv[2]).resolve()
        if HERE.parent in out.parents or out == HERE:
            sys.exit('the made picture holds the unit\'s own drawings: write it outside this folder')
        d = find_display(EQ[0], sys.argv[3] if len(sys.argv) > 3 else None)
        out.mkdir(parents=True, exist_ok=True)
        (out / 'lathe.svg').write_bytes(made_picture(build(read_stock(d, STOCK))[0].instructions(), d, 'lathe_face'))
        print(out / 'lathe.svg')
    else:
        print(__doc__)
