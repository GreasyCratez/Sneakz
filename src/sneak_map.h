// sneak_map.h - parameter defaults, the plain-value -> engine Settings map and the factory programs. Shared by the plugin
// and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.
//
// SPDX-License-Identifier: MIT

#pragma once

#include "sneak_engine.h"
#include "sneak_params.h"

#include <cmath>
#include <initializer_list>

namespace snp {

// Plain defaults, in parameter order (knobs 0..127, choices = index, switches 0/1). Program 0 is the manual's own
// triangle tremolo: it works on any sound at once, also on an MPC Sample, where only the six knobs can be reached.
constexpr float kDef[kNumParams] = {
    74,                         // Output: +1.9 dB, what the tremolo takes away
    64, 34,                     // A Curve linear, A Length ~200 ms
    64, 34,                     // D Curve linear, D Length ~200 ms
    80, 0, 1,                   // Level (depth 63 %), Auto Thresh = LFO, Stomp on
    0, 0, 0,                    // Trigger up, One Shot, Clock off
    0, 0, 0, 0, 0, 0,           // Detect Level, Restart Zero, Stereo Link, Hold 0, Floor shut, Key Cut off
    0, 0, 0, 0, 0, 0, 0, 0,     // BENT
    0, 0,                       // lamps
};

inline const char* const kClockNames[] = { "Off", "1 Bar", "1/2", "1/4", "1/8", "1/16" };
constexpr float kClockBeats[] = { 0.0f, 4.0f, 2.0f, 1.0f, 0.5f, 0.25f };
constexpr int kNumClocks = 6;

// Engine settings from plain parameter values. The events and the transport are the plugin's (or the test's) to add.
inline snk::Settings toSettings(const float* v)
{
    auto i = [&](int k, int hi) { return std::clamp((int)std::lround(v[k]), 0, hi); };
    auto b = [&](int k) { return v[k] >= 0.5f; };
    snk::Settings s;
    s.output = std::pow(10.0f, snk::outputDb(v[kOutput]) / 20.0f);
    s.aLen = snk::lengthSec(v[kALength]); s.aK = snk::curveK(v[kACurve]);
    s.dLen = snk::lengthSec(v[kDLength]); s.dK = snk::curveK(v[kDCurve]);
    s.level = v[kLevel]; s.thresh = v[kThresh]; s.engaged = b(kStomp);
    s.key = b(kTrigger); s.keyMode = i(kKeyMode, 2);
    s.clockBeats = kClockBeats[i(kClock, kNumClocks - 1)];
    s.onset = b(kDetect); s.glide = b(kRestart);
    s.stereo = i(kStereo, 2);
    s.hold = snk::holdSec(v[kHold]); s.floor = snk::floorGain(v[kFloor]); s.keyCut = snk::keyCutHz(v[kKeyCut]);
    s.bend = b(kBend);
    s.bSteps = snk::frac(v[kBSteps]); s.bBounce = snk::frac(v[kBBounce]); s.bStarve = snk::frac(v[kBStarve]);
    s.bThump = snk::frac(v[kBThump]); s.bJitter = snk::frac(v[kBJitter]); s.bLeak = snk::frac(v[kBLeak]);
    s.bLaw = i(kBLaw, 2);
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Left of 64 on a curve knob is exponential, right is inverted. Thresh 0 = LFO, 127 = manual.
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        // triggered by your playing
        { "Creeping In", { { kOutput, 64 }, { kThresh, 44 }, { kACurve, 46 }, { kALength, 36 }, { kDCurve, 76 }, { kDLength, 72 }, { kLevel, 88 }, { kDetect, 1 } } },
        { "Stab To Swell", { { kOutput, 64 }, { kThresh, 50 }, { kACurve, 52 }, { kALength, 24 }, { kDCurve, 64 }, { kDLength, 58 }, { kLevel, 88 }, { kDetect, 1 } } },
        { "Pad To Pluck", { { kOutput, 64 }, { kThresh, 40 }, { kALength, 0 }, { kDCurve, 30 }, { kDLength, 50 }, { kLevel, 72 }, { kDetect, 1 } } },
        { "Tight Drums", { { kOutput, 64 }, { kThresh, 70 }, { kACurve, 100 }, { kALength, 0 }, { kDCurve, 70 }, { kDLength, 26 }, { kLevel, 70 }, { kDetect, 1 } } },
        { "Backwards Tape", { { kOutput, 64 }, { kThresh, 44 }, { kACurve, 20 }, { kALength, 30 }, { kDCurve, 64 }, { kDLength, 4 }, { kLevel, 112 }, { kDetect, 1 } } },
        { "Violin Bow", { { kOutput, 64 }, { kThresh, 40 }, { kACurve, 60 }, { kALength, 46 }, { kDCurve, 110 }, { kDLength, 100 }, { kLevel, 70 } } },
        { "Two Way Mirror", { { kOutput, 64 }, { kThresh, 46 }, { kACurve, 60 }, { kALength, 18 }, { kDLength, 50 }, { kLevel, 78 }, { kDetect, 1 }, { kStereo, snk::kDual } } },
        { "Left Foot Right Foot", { { kOutput, 64 }, { kThresh, 46 }, { kALength, 6 }, { kDCurve, 48 }, { kDLength, 60 }, { kLevel, 84 }, { kDetect, 1 }, { kStereo, snk::kPan } } },
        // under your finger
        { "Hand On The Door", { { kOutput, 64 }, { kThresh, 127 }, { kKeyMode, snk::kGate }, { kACurve, 60 }, { kALength, 38 }, { kDCurve, 48 }, { kDLength, 56 }, { kLevel, 66 } } },
        { "Stomp Swell", { { kOutput, 64 }, { kThresh, 127 }, { kKeyMode, snk::kSwell }, { kACurve, 48 }, { kALength, 70 }, { kLevel, 66 } } },
        // the envelope going round and round
        { "Heartbeat", { { kACurve, 90 }, { kALength, 14 }, { kDCurve, 34 }, { kDLength, 54 }, { kLevel, 112 }, { kOutput, 88 } } },
        { "Quarter Pulse", { { kClock, 3 }, { kACurve, 90 }, { kALength, 6 }, { kDCurve, 60 }, { kDLength, 50 }, { kLevel, 116 }, { kOutput, 75 } } },
        { "Reverse Eighths", { { kClock, 4 }, { kACurve, 64 }, { kALength, 60 }, { kDLength, 10 }, { kLevel, 120 }, { kOutput, 90 } } },
        { "Triplet Lookout", { { kClock, 3 }, { kThresh, 63 }, { kALength, 6 }, { kDCurve, 52 }, { kDLength, 40 }, { kLevel, 112 }, { kOutput, 86 } } },
        { "Side To Side", { { kClock, 2 }, { kStereo, snk::kPan }, { kACurve, 90 }, { kDCurve, 90 }, { kALength, 50 }, { kDLength, 50 }, { kLevel, 110 }, { kOutput, 76 } } },
        { "Clocked Plucks", { { kOutput, 64 }, { kClock, 4 }, { kThresh, 127 }, { kALength, 0 }, { kDCurve, 50 }, { kDLength, 40 }, { kLevel, 74 } } },
        { "Growl Rate", { { kALength, 4 }, { kDLength, 4 }, { kLevel, 100 }, { kOutput, 84 } } },
        { "Bent: Ratchet Lock", { { kOutput, 64 }, { kBend, 1 }, { kBBounce, 86 }, { kThresh, 44 }, { kALength, 4 }, { kDCurve, 50 }, { kDLength, 36 }, { kLevel, 78 }, { kDetect, 1 } } },
        { "Bent: Staircase", { { kBend, 1 }, { kBSteps, 104 }, { kBJitter, 40 }, { kALength, 40 }, { kDLength, 44 }, { kLevel, 116 }, { kOutput, 88 } } },
        { "Bent: Dying Battery", { { kBend, 1 }, { kBStarve, 84 }, { kBLeak, 40 }, { kALength, 30 }, { kDLength, 44 }, { kLevel, 100 }, { kOutput, 94 } } },
        { "Bent: Duck And Cover", { { kOutput, 64 }, { kBend, 1 }, { kBLaw, 1 }, { kBThump, 30 }, { kThresh, 48 }, { kALength, 2 }, { kDCurve, 84 }, { kDLength, 32 }, { kLevel, 64 }, { kDetect, 1 } } },
    };
    return p;
}

}  // namespace snp
