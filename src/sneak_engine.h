// sneak_engine.h - Sneakz: a digitally controlled VCA with an attack / decay envelope, in stereo.
//
// SPDX-License-Identifier: MIT
//
// Signal flow
//   in L/R --------------------------------------> VCA (x gain) --> Level --> Output --> out L/R
//      |                                             ^
//      '-> key low cut -> peak follower -> trigger -> attack / hold / decay envelope (one, or one per side)
//                         LFO, clock, trigger key --'
//
// The pedal this follows is a microcontroller drawing an attack / decay curve into an analog VCA. So the audio path here
// is only a gain (plus the VCA's very slight third harmonic), and all the character is in the envelope:
//   LENGTH  10 ms .. 6 s, 1 s at noon (three points from the maker's manual, joined by a power law)
//   CURVE   exponential (left) .. linear (noon) .. inverted exponential (right)
//   modes   LFO: the envelope cycles, Level is the depth. AUTO: the input crossing the threshold fires one envelope, then
//           the VCA stays shut until the next crossing. MANUAL: only the key, the footswitch or the clock fire it.
//
// The envelope is computed every 16 samples (0.36 ms) and interpolated; no allocation, no locks, no pow/exp per sample.

#pragma once

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>

namespace snk {

constexpr int kTick = 16;                                   // control rate, samples

// ---------------------------------------------------------------------------------------------------------------------
// Knob laws, shared with the value texts, the skin's drawing and the tests
// ---------------------------------------------------------------------------------------------------------------------
inline float frac(float v) { return std::clamp(v / 127.0f, 0.0f, 1.0f); }
// 0..1 with an exact middle at 64, so "noon" is a value the knob can reach
inline float noon(float v) { return std::clamp(v <= 64.0f ? v / 128.0f : 0.5f + (v - 64.0f) / 126.0f, 0.0f, 1.0f); }
// 10 ms at the left, 1 s at noon, 6 s at the right: 0.01 + 5.99 x^p with p = log2(5.99 / 0.99)
inline float lengthSec(float v) { return 0.01f + 5.99f * std::pow(noon(v), 2.59705f); }
// curve: +kCurveMax = exponential (left), 0 = linear, -kCurveMax = inverted exponential (right)
constexpr float kCurveMax = 7.0f;
inline float curveK(float v) { return (0.5f - noon(v)) * 2.0f * kCurveMax; }

enum Mode { kLfo, kAuto, kManual };
inline Mode modeOf(float v) { return v < 0.5f ? kLfo : (v > 126.5f ? kManual : kAuto); }
inline float threshDb(float v) { return -60.0f + 57.0f * std::clamp((v - 1.0f) / 125.0f, 0.0f, 1.0f); }   // -60 .. -3 dBFS
// with a clock plugged in the same knob multiplies the tempo: the 1 2 3 4 printed round it
inline int multOf(float v) { const float x = frac(v); return x < 0.275f ? 1 : (x < 0.425f ? 2 : (x < 0.575f ? 3 : 4)); }
inline float volumeGain(float v) { const float x = noon(v) * 2.0f; return x * x; }                       // unity at noon, +12 dB
inline float outputDb(float v) { return (noon(v) - 0.5f) * 24.0f; }
inline float holdSec(float v) { const float x = frac(v); return 2.0f * x * x; }
inline float floorGain(float v) { return v < 0.5f ? 0.0f : std::pow(10.0f, (-48.0f + 48.0f * frac(v)) / 20.0f); }
inline float keyCutHz(float v) { return v < 0.5f ? 0.0f : 40.0f * std::pow(50.0f, frac(v)); }           // 40 Hz .. 2 kHz

// The two segments, t = 0..1. attack rises 0 -> 1, decay falls 1 -> 0. k > 0 is the exponential side.
inline float attackCurve(float t, float k) { return std::fabs(k) < 0.02f ? t : std::expm1(k * t) / std::expm1(k); }
inline float decayCurve(float t, float k) { return std::fabs(k) < 0.02f ? 1.0f - t : 1.0f - std::expm1(-k * t) / std::expm1(-k); }
inline float attackInverse(float e, float k)
{
    e = std::clamp(e, 0.0f, 1.0f);
    return std::fabs(k) < 0.02f ? e : std::clamp(std::log1p(e * std::expm1(k)) / k, 0.0f, 1.0f);
}
inline float decayInverse(float e, float k)
{
    e = std::clamp(e, 0.0f, 1.0f);
    return std::fabs(k) < 0.02f ? 1.0f - e : std::clamp(-std::log1p((1.0f - e) * std::expm1(-k)) / k, 0.0f, 1.0f);
}

enum KeyMode { kOneShot, kGate, kSwell };
enum Stereo { kLink, kDual, kPan };
enum Law { kStock, kFlip, kFold };

struct Settings
{
    float output = 1.0f;                                    // gain
    float aLen = 1.0f, aK = 0.0f, dLen = 1.0f, dK = 0.0f;   // seconds, curve
    float level = 64.0f;                                    // the knob, 0..127 (volume or depth by mode)
    float thresh = 50.0f;                                   // the knob
    bool engaged = true;
    bool key = false;                                       // the trigger key is down
    int keyMode = kOneShot;
    float clockBeats = 0.0f;                                // 0 = no clock
    bool onset = false, glide = false;
    int stereo = kLink;
    float hold = 0.0f, floor = 0.0f, keyCut = 0.0f;
    // events for this block, decided by the plugin
    bool keyPressed = false, keyReleased = false, stompOn = false;
    // the MPC's clock
    double bpm = 120.0, ppq = 0.0;
    bool locked = false;                                    // ppq is valid and the transport runs
    // bends, 0..1
    bool bend = false;
    float bSteps = 0, bBounce = 0, bStarve = 0, bThump = 0, bJitter = 0, bLeak = 0;
    int bLaw = kStock;
};

class Engine
{
public:
    // For the screen: written by the audio thread, read by the lamp thread.
    std::atomic<float> envShown{ 0.0f };
    std::atomic<uint32_t> fires{ 0 };

    void prepare(float fs)
    {
        fs_ = fs;
        relDet_ = std::exp(-1.0f / (0.030f * fs));          // bridges the gaps between the cycles of a 40 Hz note
        slowUp_ = 1.0f - std::exp(-1.0f / (0.050f * fs));
        slowDn_ = 1.0f - std::exp(-1.0f / (0.120f * fs));
        slew_ = 1.0f - std::exp(-1.0f / (0.00015f * fs));   // the VCA follows its control voltage: 10 ms ramps keep their peak
        soft_ = 1.0f - std::exp(-1.0f / (0.0009f * fs));    // for 5 ms after a restart from an open VCA: no click
        leakC_ = std::exp(-6.2831853f * 1800.0f / fs);
        thumpC_ = 1.0f - std::exp(-6.2831853f * 28.0f / fs);
        reset();
    }

    void reset()
    {
        for (Side& s : side_) s = Side();
        q_ = 0.0f;
        beat_ = 0.0;
        lastClick_ = -1;
        turn_ = 0;
        mix_ = on_ ? 1.0f : 0.0f;
        rng_ = 0x5EEDu;
        jitA_ = jitD_ = 1.0f;
        cycleOdd_ = false;
        envShown.store(0.0f, std::memory_order_relaxed);
    }

    // The first settings after reset() decide whether the pedal starts on, without a fade.
    void set(const Settings& s)
    {
        s_ = s;
        on_ = s.engaged;
        if (fresh_) { mix_ = on_ ? 1.0f : 0.0f; fresh_ = false; }
    }
    void restart() { reset(); fresh_ = true; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        const Mode mode = modeOf(s_.thresh);
        const bool clocked = s_.clockBeats > 0.0f;
        const bool lfo = clocked ? mode != kManual : mode == kLfo;     // with a clock the threshold knob multiplies it
        const float thr = std::pow(10.0f, threshDb(s_.thresh) / 20.0f);
        const float vol = lfo ? 1.0f : volumeGain(s_.level);
        const float depth = lfo ? frac(s_.level) : 1.0f - s_.floor;
        const float post = vol * s_.output;
        const float hp = s_.keyCut > 0.0f ? std::exp(-6.2831853f * std::min(s_.keyCut, 0.4f * fs_) / fs_) : 0.0f;
        const float mixStep = 1.0f / (0.005f * fs_);
        const double beatsPerSec = std::clamp(s_.bpm, 20.0, 400.0) / 60.0;
        const bool dual = s_.stereo == kDual;

        // what the player did this block
        if (s_.stompOn && mode == kManual) fire(kSwell, 0);
        if (s_.keyPressed) { if (lfo) q_ = 0.0f; else fire(s_.keyMode, 0); }
        if (s_.keyReleased && s_.keyMode == kGate) for (Side& s : side_) if (s.stage != kIdle) toDecay(s);
        if (lfo != wasLfo_) { for (Side& s : side_) s.stage = kIdle; q_ = 0.0f; wasLfo_ = lfo; }

        for (int pos = 0; pos < n; pos += kTick)
        {
            const int m = std::min(kTick, n - pos);
            const float dt = (float)m / fs_;
            const float* xl = inL + pos;
            const float* xr = inR + pos;

            // ---- the triggers ----
            const int hit = listen(xl, xr, m, thr, hp, dual);
            bool click = false;
            double beatNow = 0.0;
            if (clocked)
            {
                beatNow = s_.locked ? s_.ppq + beatsPerSec * (double)pos / fs_ : beat_;
                beat_ = beatNow + beatsPerSec * (double)dt;
                const int64_t c = (int64_t)std::floor(beatNow / (double)s_.clockBeats + 1e-6);
                click = c != lastClick_;
                lastClick_ = c;
            }

            // ---- the envelope at the end of this tick, 0..1 per side ----
            float e[2];
            if (lfo) cycle(e, dt, clocked, beatNow, beatsPerSec);
            else
            {
                if (clocked) { if (click) fire(kOneShot, 0); }
                else if (mode == kAuto)
                {
                    if (dual) { if (hit & 1) fire(kOneShot, 1); if (hit & 2) fire(kOneShot, 2); }
                    else if (hit) fire(kOneShot, 0);
                }
                for (int c = 0; c < 2; ++c) e[c] = advance(side_[c], dt);
                if (s_.stereo == kLink) e[1] = e[0];
            }
            envShown.store(std::max(e[0], e[1]), std::memory_order_relaxed);

            // ---- the VCAs ----
            for (int c = 0; c < 2; ++c)
            {
                Side& sd = side_[c];
                float g = s_.bend ? bendLaw(e[c]) : e[c];
                g = 1.0f - depth * (1.0f - g);
                const float g0 = sd.target, dg = (g - g0) / (float)m;
                sd.target = g;
                const float* x = c ? xr : xl;
                float* y = (c ? outR : outL) + pos;
                const float sl = sd.softLeft > 0.0f ? soft_ : slew_;
                sd.softLeft -= dt;
                float mix = mix_;
                for (int i = 0; i < m; ++i)
                {
                    const float in = x[i];
                    sd.gain += sl * (g0 + dg * (float)(i + 1) - sd.gain);
                    float w = s_.bend ? bentVca(sd, in, sd.gain) : vca(in) * sd.gain;
                    w = ceiling(w * post);
                    mix = on_ ? std::min(1.0f, mix + mixStep) : std::max(0.0f, mix - mixStep);
                    y[i] = mix <= 0.0f ? in : (mix >= 1.0f ? w : in + (w - in) * mix);
                }
                if (std::fabs(sd.gain) < 1e-9f) sd.gain = 0.0f;
                if (c) mix_ = mix;
            }
        }
        for (Side& s : side_)                               // never let a bad input stick
            if (!std::isfinite(s.det + s.slow + s.gain + s.hpY + s.leak + s.thump)) { const Stage st = s.stage; s = Side(); s.stage = st == kIdle ? kIdle : kDecay; }
    }

private:
    enum Stage { kIdle, kAttack, kOpen, kHoldTop, kDecay };
    struct Side
    {
        Stage stage = kIdle;
        float t = 0.0f;                                     // 0..1 through the segment (seconds in kHoldTop)
        float env = 0.0f, peak = 1.0f;                      // peak < 1 only for the Bounce bend
        float scale = 1.0f, jA = 1.0f, jD = 1.0f;           // length factors for the bends
        int after = kOneShot;                               // what follows the attack
        float det = 0.0f, slow = 0.0f, hpX = 0.0f, hpY = 0.0f, since = 1.0f;
        bool armed = true;
        float target = 0.0f, gain = 0.0f, softLeft = 0.0f;
        float leak = 0.0f, thump = 0.0f;
    };

    // An analog VCA is not quite a multiplier: about 0.1 % third harmonic at half scale.
    static float vca(float x) { x = std::clamp(x, -4.0f, 4.0f); return x - 0.02f * x * x * x; }

    // Level can lift a quiet sound by 12 dB; a loud one rounds off between 0.9 and full scale instead of clipping.
    static float ceiling(float x)
    {
        const float a = std::fabs(x);
        if (a <= 0.9f) return x;
        const float d = (a - 0.9f) * 10.0f, y = 0.9f + 0.1f * d / (1.0f + d);
        return x < 0.0f ? -y : y;
    }

    float rnd() { rng_ ^= rng_ << 13; rng_ ^= rng_ >> 17; rng_ ^= rng_ << 5; return (float)(rng_ >> 8) * (1.0f / 16777216.0f) * 2.0f - 1.0f; }

    // Returns bit 0 / bit 1: the left / right follower crossed the threshold (linked: bit 0, the louder side).
    int listen(const float* xl, const float* xr, int m, float thr, float hp, bool dual)
    {
        int hit = 0;
        const int sides = dual ? 2 : 1;
        for (int c = 0; c < sides; ++c)
        {
            Side& s = side_[c];
            s.since += (float)m / fs_;
            for (int i = 0; i < m; ++i)
            {
                float a;
                if (dual) a = highPass(s, c ? xr[i] : xl[i], hp);
                else a = std::max(std::fabs(highPass(side_[0], xl[i], hp)), std::fabs(highPass(side_[1], xr[i], hp)));
                a = std::fabs(a);
                if (!(a < 16.0f)) a = 0.0f;                 // also catches NaN
                s.det = a > s.det ? a : s.det * relDet_;
                s.slow += (s.det > s.slow ? slowUp_ : slowDn_) * (s.det - s.slow);
                if (s.armed && s.det >= thr) { hit |= 1 << c; s.armed = false; s.since = 0.0f; }
                else if (!s.armed && s.det < thr * 0.7f) s.armed = true;                     // 3 dB of hysteresis
                else if (s_.onset && !s.armed && s.since > 0.045f && s.det >= thr && s.det > s.slow * 1.7f) { hit |= 1 << c; s.since = 0.0f; }
            }
            if (s.det < 1e-9f) s.det = 0.0f;
            if (s.slow < 1e-9f) s.slow = 0.0f;
        }
        return hit;
    }
    static float highPass(Side& s, float x, float a)
    {
        if (a <= 0.0f) return x;
        s.hpY = a * (s.hpY + x - s.hpX);
        s.hpX = x;
        return s.hpY;
    }

    // who: 0 = by the stereo mode (both, or the next side in Pan), 1 = left, 2 = right
    void fire(int after, int who)
    {
        fires.fetch_add(1, std::memory_order_relaxed);
        if (who == 0 && s_.stereo == kPan) { who = 1 + turn_; turn_ ^= 1; }
        const float j = s_.bend ? s_.bJitter * 1.6f : 0.0f;
        const float ja = j > 0.0f ? std::exp2(j * rnd()) : 1.0f, jd = j > 0.0f ? std::exp2(j * rnd()) : 1.0f;
        for (int c = 0; c < 2; ++c)
        {
            if (who != 0 && who != c + 1) continue;
            Side& s = side_[c];
            if (!s_.glide && s.env > 0.02f) s.softLeft = 0.005f;
            s.t = s_.glide ? attackInverse(s.env, s_.aK) : 0.0f;
            s.stage = kAttack;
            s.after = after;
            s.peak = 1.0f; s.scale = 1.0f; s.jA = ja; s.jD = jd;
        }
    }
    void toDecay(Side& s) { s.t = decayInverse(s.env / std::max(0.05f, s.peak), s_.dK); s.stage = kDecay; }

    float advance(Side& s, float dt)
    {
        for (int guard = 0; guard < 6 && dt > 0.0f; ++guard)
        {
            if (s.stage == kAttack)
            {
                const float len = std::max(0.002f, s_.aLen * s.scale * s.jA);
                const float need = (1.0f - s.t) * len;
                if (dt < need) { s.t += dt / len; dt = 0.0f; }
                else { dt -= need; s.t = 0.0f; s.stage = s.after == kOneShot ? kHoldTop : kOpen; }
            }
            else if (s.stage == kHoldTop)
            {
                const float need = s_.hold - s.t;
                if (dt < need) { s.t += dt; dt = 0.0f; }
                else { dt -= std::max(0.0f, need); s.t = 0.0f; s.stage = kDecay; }
            }
            else if (s.stage == kDecay)
            {
                const float len = std::max(0.002f, s_.dLen * s.scale * s.jD);
                const float need = (1.0f - s.t) * len;
                if (dt < need) { s.t += dt / len; dt = 0.0f; }
                else
                {
                    dt -= need; s.t = 0.0f;
                    const float keep = s_.bend ? s_.bBounce : 0.0f;                        // Bounce: again, smaller and shorter
                    if (keep > 0.0f && s.peak * (0.35f + 0.6f * keep) > 0.08f) { s.peak *= 0.35f + 0.6f * keep; s.scale *= 0.72f; s.stage = kAttack; }
                    else s.stage = kIdle;
                }
            }
            else dt = 0.0f;
        }
        switch (s.stage)
        {
            case kAttack: s.env = s.peak * attackCurve(s.t, s_.aK); break;
            case kDecay: s.env = s.peak * decayCurve(s.t, s_.dK); break;
            case kIdle: s.env = 0.0f; break;
            default: s.env = s.peak; break;
        }
        return s.env;
    }

    // LFO: q_ runs 0..1 through the attack and 1..2 through the decay, so moving a length knob never jumps.
    float shape(float q) const { return q < 1.0f ? attackCurve(q, s_.aK) : decayCurve(q - 1.0f, s_.dK); }
    void cycle(float* e, float dt, bool clocked, double beatNow, double beatsPerSec)
    {
        float A = s_.aLen, D = s_.dLen;
        if (s_.bend && s_.bJitter > 0.0f) { A *= jitA_; D *= jitD_; }
        if (clocked)
        {
            const float T = s_.clockBeats / (float)multOf(s_.thresh) / (float)beatsPerSec;
            const float r = std::clamp(s_.aLen / (s_.aLen + s_.dLen), 0.003f / T, 1.0f - 0.003f / T);
            A = T * r; D = T - A;                          // the lengths keep their proportion inside the beat
        }
        const float T = A + D;
        float t = q_ < 1.0f ? q_ * A : A + (q_ - 1.0f) * D;
        if (clocked)
        {
            const double cyc = (double)s_.clockBeats / multOf(s_.thresh);
            const double ph = beatNow / cyc;
            t = (float)(ph - std::floor(ph)) * T;
        }
        t += dt;
        if (t >= T)
        {
            t = std::fmod(t, T);
            fires.fetch_add(1, std::memory_order_relaxed);
            cycleOdd_ = !cycleOdd_;
            if (s_.bend && s_.bJitter > 0.0f) { jitA_ = std::exp2(1.2f * s_.bJitter * rnd()); jitD_ = std::exp2(1.2f * s_.bJitter * rnd()); }
        }
        const auto toQ = [&](float x) { return x < A ? x / A : 1.0f + (x - A) / D; };
        q_ = std::min(toQ(t), 1.99999f);
        const float amp = s_.bend && cycleOdd_ ? 1.0f - 0.85f * s_.bBounce : 1.0f;          // Bounce: every other wave smaller
        e[0] = shape(q_) * amp;
        e[1] = s_.stereo == kPan ? shape(std::min(toQ(std::fmod(t + 0.5f * T, T)), 1.99999f)) * amp : e[0];
        side_[0].env = e[0]; side_[1].env = e[1];
    }

    // ---- BENT ----
    float bendLaw(float e) const
    {
        if (s_.bLaw == kFlip) e = 1.0f - e;
        else if (s_.bLaw == kFold) e = 1.0f - std::fabs(1.0f - 2.0f * e);                   // two humps for one
        if (s_.bSteps > 0.0f)
        {
            const float n = std::floor(2.0f + 62.0f * (1.0f - s_.bSteps) * (1.0f - s_.bSteps));   // DAC bits pulled: 64 .. 2 steps
            e = std::floor(e * n + 0.5f) / n;
        }
        return e;
    }
    float bentVca(Side& s, float in, float g)
    {
        if (!std::isfinite(in)) in = 0.0f;
        float x = vca(in);
        if (s_.bStarve > 0.0f)                                                               // the bias runs out as it closes
        {
            const float d = 0.16f * s_.bStarve * (1.0f - g) + 0.012f * s_.bStarve;
            const float a = std::max(0.0f, std::fabs(x) - d);
            const float lim = 1.0f - 0.6f * s_.bStarve;
            x = (x < 0.0f ? -1.0f : 1.0f) * a / (1.0f + a * s_.bStarve / lim * 0.8f);
        }
        float y = x * g;
        if (s_.bThump > 0.0f) { s.thump += thumpC_ * (g - s.thump); y += 0.45f * s_.bThump * (g - s.thump); }   // the control voltage in the sound
        if (s_.bLeak > 0.0f)                                                                 // treble creeps round the closed VCA
        {
            s.leak = leakC_ * s.leak + (1.0f - leakC_) * in;
            y += 0.7f * s_.bLeak * (1.0f - std::clamp(g, 0.0f, 1.0f)) * (in - s.leak);
        }
        return y;
    }

    Settings s_;
    Side side_[2];
    float fs_ = 48000.0f, relDet_ = 0.0f, slowUp_ = 0.0f, slowDn_ = 0.0f, slew_ = 1.0f, soft_ = 1.0f, leakC_ = 0.0f, thumpC_ = 0.0f;
    float q_ = 0.0f, mix_ = 1.0f, jitA_ = 1.0f, jitD_ = 1.0f;
    double beat_ = 0.0;
    int64_t lastClick_ = -1;
    uint32_t rng_ = 0x5EEDu;
    int turn_ = 0;
    bool on_ = true, wasLfo_ = false, fresh_ = true, cycleOdd_ = false;
};

}  // namespace snk
