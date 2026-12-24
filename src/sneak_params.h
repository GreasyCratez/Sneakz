// sneak_params.h - Sneakz parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// The pedal's face is six knobs and a footswitch, listed strip by strip, top to bottom. Everything marked "ours" lives
// on the control deck and does nothing at its default, except that the whole effect is stereo (the pedal is mono).

#pragma once

namespace snp {

enum P
{
    kOutput,                                    // our output trim, +-12 dB. Parameter 0 is nudged by the host on load.
    // --- the pedal face --------------------------------------------------------------------------------------------
    kACurve, kALength,                          // attack: shape, 10 ms .. 6 s
    kDCurve, kDLength,                          // decay: shape, 10 ms .. 6 s
    kLevel,                                     // VOLUME in the trigger modes, DEPTH in the LFO mode, as on the pedal
    kThresh,                                    // fully left = LFO, fully right = manual trigger, between = threshold
    kStomp,                                     // on / off; in MAN TRIG switching on also fires an attack
    // --- the external trigger footswitch and clock jack ------------------------------------------------------------
    kTrigger,                                   // the trigger key
    kKeyMode,                                   // One Shot (attack + decay) / Gate (hold = open) / Swell (attack, stay open)
    kClock,                                     // the click at the clock jack: Off or a note length of the MPC's tempo
    // --- ours ------------------------------------------------------------------------------------------------------
    kDetect,                                    // Level (the pedal: crossing the threshold) / Onset (every new hit)
    kRestart,                                   // a trigger during an envelope: Zero (start over) / Glide (from where it is)
    kStereo,                                    // Link / Dual (a VCA per side) / Pan (sides take turns)
    kHold,                                      // time fully open between attack and decay
    kFloor,                                     // how much passes while the VCA is closed
    kKeyCut,                                    // low cut on what the threshold listens to (not on the sound)
    // --- BENT page: circuit bends, all inert while Bend is down ------------------------------------------------------
    kBSteps, kBBounce, kBStarve, kBThump, kBJitter, kBLeak, kBLaw, kBend,
    // --- read-only lamps for the screen -----------------------------------------------------------------------------
    kEnvLamp, kTrigLamp,
    kNumParams
};
constexpr int kNumUser = kEnvLamp;              // the parameters a program sets

}  // namespace snp
