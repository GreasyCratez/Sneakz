# Sneakz: what it is modelled on, and how

A digitally controlled analog VCA driven by an attack / decay envelope, in stereo.

## Sources

| What | Source |
|---|---|
| Controls, lengths, curve directions, modes, lamps, footswitches, tempo multiples | the published manual of this kind of pedal, read in full |
| Auto mode always runs the decay; a retrigger during the decay "blips"; Level can boost | published reviews and forum posts |

Not found: a schematic, a teardown, the VCA or the controller type, curve equations, hysteresis, maximum gain. So the
plugin follows the manual; it is not a measured copy.

## Signal flow

in -> peak follower (30 ms, optional high-pass) -> trigger (3 dB hysteresis; Onset adds a fast / slow ratio test)
-> envelope, updated every 16 samples and joined by straight lines -> VCA (x - 0.02 x^3) x gain -> Level / Output
-> soft ceiling above 0.9 -> 5 ms bypass fade.

- Length: 0.01 + 5.99 x^2.597 s, which passes through the manual's 10 ms, 1 s and 6 s.
- Curve: (e^(kt) - 1) / (e^k - 1), k = 7 .. -7, straight at noon. k = 7 leaves the attack at 3 % half way.
- Restart from zero while the VCA is open is smoothed over about 1 ms so that it blips, not clicks.
- LFO with Clock: the phase comes from the song position; the two lengths keep their proportion inside the beat.

## Decisions

- Program 0 is a triangle tremolo: it works on any input with only the six Knob FX knobs.
- The skin's curve pictures use the engine's formula, so what is drawn is what is heard.
- TRIGGER springs back by itself (lamp thread, 160 ms) in One Shot and Swell, so each touch is a new press even if the
  skin's own spring does not work on the hardware.
- A program pick or a project load (three or more changed parameters in one block) never fires the envelope.

## Look

Pale mint with a dark speckle, golden halftone bands behind the knob rows, dark green print, a masked cat burglar
whose nose is the centre lamp. All drawn here.
