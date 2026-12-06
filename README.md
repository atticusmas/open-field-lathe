# lathe

[![Ko-fi: tips welcome](https://img.shields.io/badge/Ko--fi-tips%20welcome-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/antinomicus)

A passive program equaliser for the OP-1 Field, in the unit's own lists of effects. It is modelled on the 1950s tube program EQs: a passive LC network and a tube make-up stage. Its sections:

- a low boost and a low cut, both at one switch frequency;
- a high peak, with its bandwidth;
- a high cut shelf;
- the make-up stage's faint colour.

It works on a synth or drum sound (shift + T3, then pick LATHE), on the master (the mixer's effect list), and on fx train's wagons. On fx train 26 and later its wagon carries a drawing of its own: a cutting lathe.

lathe is a pack for [open-field](https://github.com/LaP0573/open-field), on an OP-1 Field running **OS 1.7.3** (the original release, `1.7.3+0`).

| | |
| --- | --- |
| ![lathe's page](shots/lathe-page.png) | ![lathe's page with shift held](shots/lathe-shift.png) |

## Size: big on purpose

lathe is probably the biggest open-field pack yet: about 1.6 MB, almost all of it pre-computed filter tables. That is on purpose: looking the coefficients up and blending between grid points costs far less CPU than working the passive network out on the fly. It takes at most about 40,000 cycles a block, and the response stays within 0.24 dB (median) and 0.86 dB (worst) of the full network.

## Controls

| Knob | Turn | Shift + turn |
| --- | --- | --- |
| blue | LOW BOOST, 0 to 10 | the low frequency: 20, 30, 60 or 100 Hz |
| ochre | LOW ATTEN, 0 to 10 | the high peak's bandwidth: 0 (sharp) to 10 (broad) |
| grey | HIGH BOOST, 0 to 10 | the high peak's frequency: 3, 4, 5, 8, 10, 12 or 16 kHz |
| orange | HIGH ATTEN, 0 to 10 | the high cut's frequency: 5, 10 or 20 kHz |

The four knobs carry the effect's four values. The unit saves them with the sound, and an LFO can move them. The shift settings are switches, so no LFO moves them. They are kept as follows:

- **on a sound:** with the sound (`lathe_sw`);
- **on the master:** in the base's store;
- **on a train wagon:** with that wagon, so two wagons of LATHE on one sound keep their own.

When the effect is picked, the four values are 0 and the response is flat. The switches start at 60 Hz, 10 kHz, bandwidth 5 and 20 kHz.

**The knobs' travel.** Every knob does something across its whole travel: each knob's own measure moves evenly in dB, and a full turn reaches the original's most. Those measures are the low boost's shelf, the low atten's depth (up to the manual's 17.5 dB), the high peak, and the high atten's depth.

**The trick.** Set LOW BOOST and LOW ATTEN together at the same frequency. The network gives a shelf with a dip above it, and the dip lands higher than the boost.

**A knob's click** puts its value back to 0, as TE's own master EQ page does with its bands. The slider jumps, and the curve eases to the new response over about half a second. Shift + click does nothing, as on TE's page.

**The switches** move one setting a detent.

**T3** switches the effect off and on. While it is off, the page shows OFF.

## The page

The page is TE's own master EQ page (`eq.svg`), put together on the unit: TE's four columns, their grooves, and the four handles in the knobs' colours.

- **Handles:** each slider uses its whole groove, 0..10. A boost runs from the bottom (0) to the top (10), an atten from the top (0) to the bottom (10).
- **Curve:** the response, painted in TE's EQ-line colour behind the handles.
- **Labels over the columns:** the frequencies.
- **Labels under the columns:** BOOST, ATTEN, BOOST, ATTEN.
- **With shift held:** the top labels turn cream, and the bottom labels name what shift turns: LOW, WIDTH, HIGH, ATTEN.

Nothing of TE's is carried in the pack: the page is made on the unit from its own picture.

## The sound

- **The response.** The response comes from a nodal model of the original network: `tools/pultec_net.py`, which holds the netlist.
- **Two groups.** The sound is two joint groups: LC (the low boost, low atten and high atten together) and PK (the high peak given the high atten).
  - Each group is two trapezoidal SVFs in a row, carrying the network's own poles, and five taps that make the whole numerator.
  - Both groups are tabulated over the knobs and interpolated once a block, so a knob or an LFO glides.
- **Against the whole network.** Over 500 random settings the median difference is 0.24 dB, the 90th percentile 0.41 dB and the worst 0.86 dB. `tests/run_tests.py` holds the fixed point itself to it as well.
- **The tube stage.** It adds a faint second harmonic: 0.05 % at -12 dBFS and 0.18 % at -1 dBFS. Above -1 dBFS it limits softly. Its DC is removed by a 0.43 Hz trap. With all four values at 0, the filters are not run, and the response is flat within 0.005 dB from 20 Hz to 20 kHz.
- **Fixed point.** It uses fixed point only, with the unit's 32-bit fractional multiply. It has 30 dB of head room inside, and no section runs louder than +24 dB.

## Install

You need open-field on the unit, on OS 1.7.3; lathe was tested with base 56 (release 0.38). For its wagon drawing, fx train 26 or later.

- **The install page** (once lathe is listed): open [the install page](https://lap0573.github.io/open-field/), tick **lathe**, and apply.
- **By hand:** download `lathe.pack`, put the unit in disk mode, copy the file into the folder `packs`, leave disk mode and restart.

To take it off, delete `packs/lathe.pack` in disk mode. A sound saved with LATHE on it loads without the effect.

If a pack ever acts up, hold the help key while you switch on: the unit starts without any packs, that one time.

## Risks

- It is an effect: it changes the sound only while it is on, and writes nothing to the tape. A sound or the master saved with it keeps its four values and switches.
- It is a pack for one firmware, OS 1.7.3+0. On any other the loader leaves it out.

## What was tested

- **On a unit:** lathe runs on the author's OP-1 Field, on sounds, the master and fx train wagons, and plays and sounds right there.
- **In an emulator** of the unit ([op1emu](https://github.com/atticusmas/op1emu), running the unit's own firmware): listening captures, every knob and switch on the page, clicks on knob turns, soaks at the unit's timing.
- **On a computer:** `tests/run_tests.py` holds the fixed point to the full network.

## Size and SHA

| | |
| --- | --- |
| `lathe.pack` | 1,613,812 bytes, version 3 |
| SHA-256 | `34f841e677d4510679d579c5e77554d63f83f308cdc15feaeffc1a19ff51c1a5` |
| Pack room on the unit | 1,611,924 bytes (body 1,608,348 + lists 3,576) |

## Files

| File | What it is |
| --- | --- |
| `lathe/lathe.cpp` | The card's functions: the process, the kept switches, the keys and the frame |
| `lathe/lathe_dsp.h` | The sound, shared by the unit and the computer tests |
| `lathe/lathe_curve.h` | The page: the handles, the labels and the painted curve |
| `lathe/lathe_mag.h` | The curve's gains, worked out from the sound's own coefficients |
| `lathe/lathe_tables.h` | The coefficient tables, made by `tools/gen_lathe_tables.py` (numpy; under a minute on 8 processes) from the network model `tools/pultec_net.py` and the fitting tools `tools/vfit.py`, `tools/mna.py` |
| `lathe/lathe_wagon.h` | Made by `tools/lathe_wagon.py` (PIL): its own drawing on an fx train wagon |
| `lathe/lathe.svg.make` | The page's picture instructions, made by `tools/lathe_face.py` from a copy of your unit's `eq.svg` (kept outside this repository) |
| `tests/` | The computer tests (`run_tests.py`, `host.cpp`) and `no_dev_hook.sh` |

## Building

```bash
python -I build.py --open-field ../open-field
```

It takes open-field's tools, linker scripts and headers from the commit `open-field.json` names, and holds the result to `built.json`.

## Credit

open-field, its base, its loader and its build tools are Faust's ([LaP0573/open-field](https://github.com/LaP0573/open-field), MIT). `build.py` is adapted from the build of Faust's [open-field-packs](https://github.com/LaP0573/open-field-packs) (MIT).

## License

MIT: see [LICENSE](LICENSE).

Not affiliated with Teenage Engineering. "OP-1" and "OP-1 Field" are Teenage Engineering's names, used here only to say which instrument lathe runs on. No Teenage Engineering firmware, firmware bytes or unit files are in this repository or in `lathe.pack`. The page is made on the unit from its own picture by picture instructions. The screenshots in `shots/` are pictures of the unit's screen with lathe on it.
