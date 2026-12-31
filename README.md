# Sneakz

![Sneakz](docs/screenshots/sneakz.png)

An attack / decay envelope on a VCA for Akai MPC standalones, in stereo: turn a stab into a swell, or a pad into a pluck.
Our own code and artwork, not made or endorsed by any hardware maker. Every sound that crosses the threshold starts one
envelope: the VCA opens over the attack and closes over the decay, each with its own length and curve. Or fire it by hand,
let the MPC's clock fire it, or let it go round and round as a tremolo of any shape.

The behaviour follows a published manual of this kind of pedal. **It has not been compared with a real pedal**, so what
the manual does not say is our reading (see "Our reading" below).

- uid `Snkz`, version 0.1.0, effect (stereo in / stereo out), BENT rev GC-106 (midnight board, a cat burglar in the
  copper).
- Needs MPC OS 3.10.1 or later with External Plugin Support on (Preferences > Enhancements (Beta) > Enable
  Enhancements and External Plugin Support). On the MPC Sample it runs as Knob FX (see below). No MIDI in or out: the MPC
  gives effects none.

## Controls

On the face, as on the pedal (all touchable):

- **A LENGTH**, **D LENGTH**: 10 ms to 6 s, 1 s at noon.
- **A CURVE**, **D CURVE**: straight at noon. To the left exponential (the attack creeps, then shoots up; the decay
  drops, then trails), to the right inverted (the attack jumps, then settles; the decay hangs on, then falls).
- **AUTO THRESH**: fully left **LFO** (the envelope repeats); in between, how loud a sound must be to fire it (-60 to
  -3 dB); fully right **MAN TRIG** (only by hand). With Clock on, the same knob multiplies the tempo x1, x2, x3 or x4.
- **LEVEL**: the volume in the triggered modes (unity at noon, up to +12 dB), the depth in LFO mode.
- **The footswitch**: on / off. In MAN TRIG switching it on fires the attack only: it opens and stays open.
- Lamps: **ENV** follows the envelope, **TRIG** blinks when one starts, the nose is lit while the pedal is on.

On the deck, what the pedal does through its jack: **CLOCK** (Off, 1 Bar, 1/2, 1/4, 1/8, 1/16) follows the MPC's tempo and
bar; **TRIGGER** fires the envelope by hand, and **KEY MODE** says how: One Shot (attack, then decay), Gate (open while
held, decay on release) or Swell (attack only).

Ours, not on the pedal: **STEREO** Link (both sides move together, whichever is louder fires), Dual (left and right
listen and move on their own) or Pan (LFO: the sides half a cycle apart; triggered: one side after the other); **HOLD** a
flat top up to 2 s; **FLOOR** how far it closes; **DETECT** Level (the pedal's way: the sound must fall below the
threshold before the next one counts) or Onset (also hears new hits on top of a held sound); **RESTART** Zero (every
trigger starts over) or Glide (carries on from where it is); **KEY CUT** keeps bass out of the detector only; **OUTPUT**
+-12 dB.

The SHAPE window draws the two curves; the bar under it is the envelope now.

A held sound fires once and then goes silent. That is the pedal's way. To keep a pad going, use Clock or LFO, or raise
Floor.

## Pages and Q-Links (MPC Key 61)

Function keys: **PEDAL**, **BENT**. Q-Links are vertical columns of four, read top to bottom:

| Column | Q-Links | Controls |
|---|---|---|
| A | 13, 9, 5, 1 | A Length, A Curve, D Length, D Curve |
| B | 14, 10, 6, 2 | Auto Thresh, Level, Clock, Key Mode |
| C | 15, 11, 7, 3 | Hold, Floor, Detect, Restart |
| D | 16, 12, 8 | Stereo, Key Cut, Output |

Program Mode Q-Links: the same, with Trigger on Q-Link 4. BENT: 13 / 9 / 5 / 1 = Steps, Bounce, Starve, Thump;
14 / 10 / 6 / 2 = Jitter, Leak, Law, BEND.

## BENT (REV GC-106)

All inert while BEND is down (bit-identical to the stock pedal, tested). Steps: the envelope climbs stairs. Bounce: the
end of a decay fires it again, smaller and shorter (LFO: every other wave smaller). Starve: the VCA runs out of bias and
spits as it closes. Thump: the control voltage leaks into the sound. Jitter: no two envelopes the same length. Leak:
treble creeps past the closed VCA. Law: Stock, Flip (it ducks instead) or Fold (two humps for one).

## Programs (22)

Init, Creeping In, Stab To Swell, Pad To Pluck, Tight Drums, Backwards Tape, Violin Bow, Two Way Mirror, Left Foot Right
Foot, Hand On The Door (Trigger, Gate), Stomp Swell (Trigger, Swell), Heartbeat, Quarter Pulse, Reverse Eighths, Triplet
Lookout, Side To Side, Clocked Plucks, Growl Rate, Bent: Ratchet Lock, Bent: Staircase, Bent: Dying Battery, Bent: Duck
And Cover.

## MPC Sample (Knob FX)

shortName `SNEAKZ`, firmware v1.4.0 or later (MIDI Config > Dev Enhancements (Beta) > Custom Plug-In Support), installed
through the MPC Sample's microSD card in SD Card Access mode. There is no screen for it there: these six are the whole
pedal; everything else stays at program 0's value.

| Knob | Normal | SHIFT |
|---|---|---|
| 1 | A Length | A Curve |
| 2 | D Length | D Curve |
| 3 | Auto Thresh | Level |

## Install

Copy the folder `GreasyCratez - VST - Sneakz` into `VST2 Plugins` on a drive the MPC can see.

## What is measured, and CPU

`tests/dsp_test.cpp` measures the envelope from the sound: 10.1 ms, 1.005 s and 6.03 s at the three marked positions;
the curve directions of the manual's drawings; silence below the threshold, one envelope per crossing, the decay always
runs out; ten notes give ten envelopes; LFO period = attack + decay; Level as depth 0 to 100 %; Clock x1 to x4 within
0.5 ms and locked to the bar; the three stereo modes; bypass bit-exact; Bend Off bit-identical; the same output at any
block size; a bad input does not stick; every program finite, below full scale and sounding; 12,000 blocks of random
knobs.

Levels against bypass: default -1 dB. The house wet check has 0 failures; it warns on two programs, on purpose: Bent:
Staircase and Bent: Dying Battery are 2 to 3 dB louder than the input for a moment at the top of the wave. Exempt: Hand
On The Door and Stomp Swell, silent until you press TRIGGER. Loud peaks round off above 0.9 instead of clipping.

CPU: about 0.2 % of one PC core. The MPC is slower and has not been measured. Nothing is allocated, locked, logged or read
from disk in `process()`; one light thread moves the lamps.

## Our reading

- The envelope's exact curves (exponential family, +-7 at the ends), the detector (30 ms peak follower, 3 dB of
  hysteresis), the threshold range, the +12 dB of LEVEL and the VCA's trace of third harmonic are ours: no source gives
  them.
- The pedal keeps separate Level settings for LFO and manual mode and has a reset ritual for them; here Level is one knob.
- The pedal taps its tempo with an external footswitch; here Clock follows the MPC's tempo (use the MPC's own TAP).
- TRIGGER is held with a finger through an MPC skin feature (ResetOnGestureEnd). If it does not spring back in Gate, touch
  it again to release.

## Status

0.1.0: DSP tests, host simulator, 32-bit and 64-bit validation. Tested on an MPC Key 61 (MPC OS 3.11).

## Changes

* **0.1.0** (2026-12-23): first release.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf) ·
[Reddit u/GreasyCratez](https://www.reddit.com/user/GreasyCratez/),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT licence. Copyright (c) 2026 GreasyCratez. No third-party DSP code; Barlow Semi Condensed, Jura and Sedgwick Ave (OFL)
are used for the skin art (licences in tools/fonts).
