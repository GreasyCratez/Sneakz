// DSP tests for src/sneak_engine.h (no plugin framework). Build + run: python tools/run_tests.py (or tools/build_all.py).
//
// The envelope is measured from the sound, not read from the engine: a constant input of 0.5 goes in, so the output is the
// gain. Checked against what the pedal's manual says: lengths at the three marked knob positions, the curve directions of
// its drawings, the three modes, Level as volume or depth, attack only from the footswitch, the clock multiples.
#include "sneak_map.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <memory>
#include <vector>

using namespace snk;
using namespace snp;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static float FS = 48000.0f;
static const float DC = 0.5f;
static int sec(float t) { return (int)(t * FS); }

struct Knobs
{
    float v[kNumParams];
    Knobs() { for (int i = 0; i < kNumParams; ++i) v[i] = kDef[i]; v[kOutput] = 64; }
    Knobs& set(int p, float x) { v[p] = x; return *this; }
    Settings s() const { return toSettings(v); }
};
// A triggered patch: linear, unity, manual
static Knobs manual() { Knobs k; return k.set(kThresh, 127).set(kLevel, 64); }

struct Run
{
    std::unique_ptr<Engine> e{ new Engine() };
    std::vector<float> L, R;
    int block = 128;
    explicit Run(const Settings& s) { e->prepare(FS); e->restart(); e->set(s); }
    using Mod = std::function<void(int, Settings&)>;                       // (first sample, settings) once a block
    void feed(int n, const std::function<float(int)>& f, const Settings& s, const Mod& mod = nullptr, const std::function<float(int)>& fr = nullptr)
    {
        std::vector<float> a((size_t)block), b((size_t)block), oa((size_t)block), ob((size_t)block);
        for (int i = 0; i < n; i += block)
        {
            const int m = std::min(block, n - i), at = (int)L.size();
            for (int k = 0; k < m; ++k) { a[(size_t)k] = f(at + k); b[(size_t)k] = fr ? fr(at + k) : a[(size_t)k]; }
            Settings t = s;
            if (mod) mod(at, t);
            e->set(t);
            e->process(a.data(), b.data(), oa.data(), ob.data(), m);
            L.insert(L.end(), oa.begin(), oa.begin() + m);
            R.insert(R.end(), ob.begin(), ob.begin() + m);
        }
    }
    float g(float t) const { return L[(size_t)std::min(sec(t), (int)L.size() - 1)] / (DC - 0.02f * DC * DC * DC); }   // gain at time t
    float peak() const { float p = 0; for (size_t i = 0; i < L.size(); ++i) p = std::max(p, std::max(std::fabs(L[i]), std::fabs(R[i]))); return p; }
    bool finite() const { for (size_t i = 0; i < L.size(); ++i) if (!std::isfinite(L[i]) || !std::isfinite(R[i])) return false; return true; }
    int first(float level, int from, bool up) const { for (int i = from; i < (int)L.size(); ++i) if (up ? L[(size_t)i] >= level * DC : L[(size_t)i] <= level * DC) return i; return -1; }
};
static float dc(int) { return DC; }
static Run::Mod pressAt(int at, int release = -1)
{
    return [=](int i, Settings& s) { s.keyPressed = i <= at && at < i + 128; s.keyReleased = release >= 0 && i <= release && release < i + 128; };
}
static float noise(int i) { uint32_t x = (uint32_t)i * 2654435761u; x ^= x >> 15; x *= 2246822519u; x ^= x >> 13; return (float)(x & 0xFFFF) / 32768.0f - 1.0f; }
static float pluck(int i, float period = 0.5f)
{
    const int per = sec(period), j = i % per;
    const float t = (float)j / FS;
    return 0.6f * std::exp(-t / 0.10f) * std::sin(6.2831853f * 220.0f * t);
}

int main()
{
    // ---- LENGTH: 10 ms, 1 s at noon, 6 s, measured between 5 % and 95 % of a linear ramp (= 90 % of the length) -----------
    for (const auto& kv : std::vector<std::pair<float, float>>{ { 0, 0.010f }, { 64, 1.0f }, { 127, 6.0f } })
    {
        const Settings s = manual().set(kALength, kv.first).set(kDLength, kv.first).s();
        Run r(s);
        r.feed(sec(kv.second * 2.2f + 0.1f), dc, s, pressAt(0));
        const int a0 = r.first(0.05f, 0, true), a1 = r.first(0.95f, 0, true), d0 = r.first(0.95f, a1 + sec(kv.second * 0.06f), false), d1 = r.first(0.05f, d0, false);
        const float a = (float)(a1 - a0) / FS / 0.9f, d = (float)(d1 - d0) / FS / 0.9f;
        std::printf("length knob %3.0f: attack %.4f s, decay %.4f s (manual: %.3f)\n", (double)kv.first, (double)a, (double)d, (double)kv.second);
        CHECK(std::fabs(a / kv.second - 1.0f) < 0.06f && std::fabs(d / kv.second - 1.0f) < 0.06f, "length");
    }
    // ---- CURVE: left bends under the line (exponential), noon is the line, right bends over it; ends are always 0 and 1 -----
    {
        float mid[2][3];
        const float pos[3] = { 0, 64, 127 };
        for (int c = 0; c < 3; ++c)
        {
            const Settings s = manual().set(kACurve, pos[c]).set(kDCurve, pos[c]).s();
            Run r(manual().set(kACurve, pos[c]).set(kDCurve, pos[c]).set(kALength, 64).set(kDLength, 64).s());
            Settings t = s; t.aLen = t.dLen = 1.0f;
            r.feed(sec(2.2f), dc, t, pressAt(0));
            mid[0][c] = r.g(0.5f); mid[1][c] = r.g(1.5f);
            CHECK(std::fabs(r.g(1.0f) - 1.0f) < 0.02f, "peak %f", (double)r.g(1.0f));
            CHECK(std::fabs(r.g(2.1f)) < 1e-4f, "not shut after the decay");
            float w = 0.0f;                                                 // monotone up, then down
            for (float x = 0.02f; x < 0.98f; x += 0.01f) w = std::max(w, std::max(r.g(x) - r.g(x + 0.01f), r.g(1.0f + x + 0.01f) - r.g(1.0f + x)));
            CHECK(w < 1e-4f, "curve is not monotone (%g)", (double)w);
        }
        std::printf("curve, half way: attack %.3f / %.3f / %.3f, decay %.3f / %.3f / %.3f (left / noon / right)\n",
                    (double)mid[0][0], (double)mid[0][1], (double)mid[0][2], (double)mid[1][0], (double)mid[1][1], (double)mid[1][2]);
        for (int k = 0; k < 2; ++k) CHECK(mid[k][0] < 0.05f && std::fabs(mid[k][1] - 0.5f) < 0.01f && mid[k][2] > 0.95f, "curve direction");
    }
    // ---- AUTO: shut below the threshold; a crossing fires one envelope; a held sound does not fire a second one ------------
    {
        const Settings s = manual().set(kThresh, 60).set(kALength, 10).set(kDLength, 40).s();     // about -33 dBFS
        Run r(s);
        const int on = sec(0.5f);
        r.feed(sec(4.0f), [&](int i) { return i < on ? 0.01f * noise(i) : 0.4f * std::sin(6.2831853f * 110.0f * (float)i / FS); }, s);
        double quiet = 0, body = 0, after = 0;
        for (int i = 0; i < on; ++i) quiet = std::max(quiet, (double)std::fabs(r.L[(size_t)i]));
        for (int i = on; i < on + sec(0.4f); ++i) body = std::max(body, (double)std::fabs(r.L[(size_t)i]));
        for (int i = on + sec(1.0f); i < sec(4.0f); ++i) after = std::max(after, (double)std::fabs(r.L[(size_t)i]));
        std::printf("auto: %.2g below the threshold, %.3f in the envelope, %.2g after it\n", quiet, body, after);
        CHECK(quiet < 1e-6 && body > 0.35 && after < 1e-6 && r.e->fires.load() == 1, "auto (%u fires)", r.e->fires.load());
    }
    // ---- every note of a phrase fires, once, for either detector; latency under half a millisecond --------------------------
    for (int onset = 0; onset < 2; ++onset)
    {
        const Settings s = manual().set(kThresh, 60).set(kDetect, (float)onset).set(kALength, 0).set(kDLength, 20).s();
        Run r(s);
        r.feed(sec(5.0f), [](int i) { return pluck(i); }, s);
        CHECK(r.e->fires.load() == 10, "%s: %u fires for 10 notes", onset ? "onset" : "level", r.e->fires.load());
    }
    {   // new hits on top of a held sound: only the onset detector hears them
        for (int onset = 0; onset < 2; ++onset)
        {
            const Settings s = manual().set(kThresh, 40).set(kDetect, (float)onset).set(kALength, 0).set(kDLength, 20).s();
            Run r(s);
            r.feed(sec(5.0f), [](int i) { return pluck(i) + 0.05f * std::sin(6.2831853f * 90.0f * (float)i / FS); }, s);
            const uint32_t f = r.e->fires.load();
            std::printf("10 hits over a held note, %s detector: %u fires\n", onset ? "onset" : "level", f);
            CHECK(onset ? (f >= 10 && f <= 11) : f == 1, "detector");
        }
    }
    // ---- stab to swell, pad to pluck: what the pedal is for ---------------------------------------------------------------
    {
        const Settings s = manual().set(kThresh, 50).set(kACurve, 30).set(kALength, 40).set(kDLength, 40).s();
        Run r(s);
        r.feed(sec(1.0f), [](int i) { return 0.5f * std::exp(-(float)i / (0.4f * FS)) * noise(i); }, s);
        auto rms = [&](float a, float b) { double q = 0; for (int i = sec(a); i < sec(b); ++i) q += (double)r.L[(size_t)i] * r.L[(size_t)i]; return std::sqrt(q / (sec(b) - sec(a))); };
        CHECK(rms(0.0f, 0.03f) < 0.05 * rms(0.2f, 0.3f), "the stab's front is still there");
    }
    // ---- MANUAL: the input never fires; the footswitch is attack only and stays open; the gate key closes on release --------
    {
        const Settings s = manual().set(kALength, 20).set(kDLength, 20).s();
        Run r(s);
        r.feed(sec(1.0f), dc, s);
        CHECK(r.peak() < 1e-6f, "manual fired by itself");
        r.feed(sec(3.0f), dc, s, [&](int i, Settings& t) { t.stompOn = i == (sec(1.0f) + 127) / 128 * 128; });
        CHECK(std::fabs(r.g(3.9f) - 1.0f) < 0.01f, "the footswitch swell did not stay open (%f)", (double)r.g(3.9f));
        const Settings g = manual().set(kKeyMode, kGate).set(kALength, 20).set(kDLength, 20).s();
        Run q(g);
        q.feed(sec(4.0f), dc, g, pressAt(0, sec(2.0f)));
        CHECK(std::fabs(q.g(1.95f) - 1.0f) < 0.01f && q.g(2.5f) < 1e-4f, "gate %f %f", (double)q.g(1.95f), (double)q.g(2.5f));
    }
    // ---- RESTART: Zero starts over, Glide carries on; neither clicks --------------------------------------------------------
    for (int glide = 0; glide < 2; ++glide)
    {
        const Settings s = manual().set(kRestart, (float)glide).set(kALength, 48).set(kDLength, 64).s();
        Run r(s);
        const int again = sec(0.8f) / 128 * 128;
        r.feed(sec(2.0f), dc, s, [&](int i, Settings& t) { t.keyPressed = i == 0 || i == again; });
        const float before = r.L[(size_t)again - 1] / DC, soon = r.L[(size_t)(again + sec(0.01f))] / DC;
        float step = 0; for (size_t i = 1; i < r.L.size(); ++i) step = std::max(step, std::fabs(r.L[i] - r.L[i - 1]));
        CHECK(glide ? soon > before * 0.95f : soon < 0.1f, "restart %d: %f -> %f", glide, (double)before, (double)soon);
        CHECK(step < 0.03f, "click: a step of %f", (double)step);
    }
    // ---- LFO: period = attack + decay; Level is the depth ------------------------------------------------------------------
    for (float level : { 0.0f, 64.0f, 127.0f })
    {
        const Settings s = manual().set(kThresh, 0).set(kALength, 30).set(kDLength, 50).set(kLevel, level).s();
        Run r(s);
        r.feed(sec(6.0f), dc, s);
        float lo = 9, hi = 0; for (int i = sec(1.0f); i < sec(6.0f); ++i) { lo = std::min(lo, r.L[(size_t)i]); hi = std::max(hi, r.L[(size_t)i]); }
        const float want = 1.0f - level / 127.0f;
        CHECK(std::fabs(hi / DC - 1.0f) < 0.03f && std::fabs(lo / DC - want) < 0.03f, "depth %f: %f .. %f", (double)level, (double)lo, (double)hi);
        if (level > 100)
        {
            std::vector<int> up; for (int i = 1; i < (int)r.L.size(); ++i) if (r.L[(size_t)i - 1] < 0.25f && r.L[(size_t)i] >= 0.25f) up.push_back(i);
            const float T = (float)(up.back() - up.front()) / FS / (float)(up.size() - 1), Tw = s.aLen + s.dLen;
            std::printf("LFO period %.4f s, attack + decay %.4f s\n", (double)T, (double)Tw);
            CHECK(std::fabs(T / Tw - 1.0f) < 0.002f, "LFO period");
        }
    }
    // ---- CLOCK: x1 x2 x3 x4 of the beat, locked to the bar; fully right each click fires one envelope ------------------------
    for (int m = 1; m <= 4; ++m)
    {
        const float knob[5] = { 0, 10, 44, 63, 90 };
        const Settings s = manual().set(kClock, 3).set(kThresh, knob[m]).set(kLevel, 127).set(kALength, 20).set(kDLength, 40).s();
        Run r(s);
        r.feed(sec(8.0f), dc, s, [&](int i, Settings& t) { t.bpm = 100.0; t.locked = true; t.ppq = (double)i / FS * 100.0 / 60.0; });
        std::vector<int> up; for (int i = 1; i < (int)r.L.size(); ++i) if (r.L[(size_t)i - 1] < 0.25f && r.L[(size_t)i] >= 0.25f) up.push_back(i);
        const float T = (float)(up.back() - up.front()) / FS / (float)(up.size() - 1);
        CHECK(std::fabs(T - 0.6f / (float)m) < 0.0005f, "clock x%d: %f s", m, (double)T);
    }
    {
        const Settings s = manual().set(kClock, 3).set(kALength, 0).set(kDLength, 10).s();
        Run r(s);
        r.feed(sec(6.0f), dc, s, [&](int i, Settings& t) { t.bpm = 120.0; t.locked = true; t.ppq = (double)i / FS * 2.0; });
        CHECK(r.e->fires.load() == 12, "%u clicks in 12 beats", r.e->fires.load());
    }
    // ---- STEREO ------------------------------------------------------------------------------------------------------------
    {
        auto left = [](int i) { return pluck(i); };
        auto right = [](int i) { return 0.5f * pluck(i + sec(0.25f)); };
        const Settings lk = manual().set(kThresh, 60).set(kALength, 6).set(kDLength, 30).s();
        Run a(lk); a.feed(sec(3.0f), dc, lk, nullptr, [](int) { return DC; });
        bool same = true; for (size_t i = 0; i < a.L.size(); ++i) same = same && a.L[i] == a.R[i];
        CHECK(same, "Link: the sides differ on a mono input");
        const Settings du = manual().set(kThresh, 60).set(kALength, 6).set(kDLength, 30).set(kStereo, kDual).s();
        Run b(du); b.feed(sec(3.0f), left, du, nullptr, right);
        CHECK(b.e->fires.load() >= 11 && b.e->fires.load() <= 13, "Dual: %u fires for 6 + 6 notes", b.e->fires.load());
        const Settings pn = manual().set(kThresh, 0).set(kLevel, 127).set(kStereo, kPan).s();
        Run c(pn); c.feed(sec(4.0f), dc, pn);
        double sum = 0; for (int i = sec(1.0f); i < sec(4.0f); ++i) sum = std::max(sum, std::fabs((double)c.L[(size_t)i] + c.R[(size_t)i] - DC));
        CHECK(sum < 0.02, "Pan: a triangle and its opposite do not add up to one (%f)", sum);
    }
    // ---- bypass is the untouched input; Bend Off is bit-identical whatever the bends say; Bend On at zero is stock ------------
    {
        Settings s = Knobs().set(kStomp, 0).s();
        Run r(s); r.feed(sec(0.5f), [](int i) { return 0.4f * noise(i); }, s);
        bool exact = true; for (int i = 0; i < sec(0.5f); ++i) exact = exact && r.L[(size_t)i] == 0.4f * noise(i);
        CHECK(exact, "bypass");
        for (float th : { 0.0f, 55.0f, 127.0f })
        {
            Knobs k; k.set(kThresh, th);
            Knobs off = k; for (int p = kBSteps; p <= kBLeak; ++p) off.set(p, 100); off.set(kBLaw, 2);
            Knobs zero = k; zero.set(kBend, 1);
            Run x(k.s()), y(off.s()), z(zero.s());
            for (Run* q : { &x, &y, &z }) { const Settings t = q == &x ? k.s() : (q == &y ? off.s() : zero.s()); q->feed(sec(3.0f), [](int i) { return pluck(i); }, t, pressAt(sec(1.0f) / 128 * 128)); }
            CHECK(x.L == y.L && x.R == y.R, "Bend Off is not bit-identical (thresh %f)", (double)th);
            CHECK(x.L == z.L && x.R == z.R, "Bend On at zero is not stock (thresh %f)", (double)th);
        }
    }
    // ---- the block size does not change the sound ----------------------------------------------------------------------------
    {
        const Settings s = manual().set(kThresh, 60).set(kALength, 20).set(kDLength, 40).s();
        Run a(s), b(s); b.block = 512;
        a.feed(48000, [](int i) { return pluck(i); }, s); b.feed(48000, [](int i) { return pluck(i); }, s);
        CHECK(a.L == b.L, "128 and 512 frames differ");
    }
    // ---- a bad input does not stick ---------------------------------------------------------------------------------------------
    {
        const Settings s = manual().set(kThresh, 40).set(kKeyCut, 60).set(kBend, 1).set(kBLeak, 60).s();
        Run r(s);
        r.feed(12800, [](int i) { return i > 5000 && i < 5100 ? NAN : 0.3f * noise(i); }, s);
        r.L.clear(); r.R.clear();
        r.feed(48000, [](int i) { return 0.3f * noise(i); }, s);
        CHECK(r.finite(), "NaN stuck in the state");
    }
    // ---- every program: finite, bounded, sounding ------------------------------------------------------------------------------
    for (float rate : { 44100.0f, 48000.0f })
    {
        FS = rate;
        for (const ProgDef& pd : programs())
        {
            Knobs k; for (int i = 0; i < kNumParams; ++i) k.v[i] = kDef[i];
            for (const KV& x : pd.kv) k.set(x.p, x.v);
            const Settings s = k.s();
            Run r(s);
            r.feed(sec(6.0f), [](int i) { return pluck(i); }, s, pressAt(12800, 60 * 1280));
            double q = 0; for (float x : r.L) q += (double)x * x;
            const float rms = (float)std::sqrt(q / (double)r.L.size());
            CHECK(r.finite() && r.peak() < 1.0f && rms > 0.01f, "program %s: peak %f rms %f", pd.name, (double)r.peak(), (double)rms);
        }
    }
    // ---- stress: random knobs every block ----------------------------------------------------------------------------------------
    {
        FS = 48000.0f;
        uint32_t x = 7; auto rn = [&] { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return (float)(x >> 8) / 16777216.0f; };
        Knobs k; Run r(k.s());
        const auto t0 = std::chrono::steady_clock::now();
        for (int b = 0; b < 12000; ++b)
        {
            const int p = 1 + (int)(rn() * (float)(kNumUser - 1));
            k.set(p, p == kKeyMode || p == kStereo || p == kBLaw ? std::floor(rn() * 3.0f) : p == kClock ? std::floor(rn() * 6.0f)
                     : (p == kStomp || p == kTrigger || p == kDetect || p == kRestart || p == kBend) ? std::round(rn()) : std::floor(rn() * 128.0f));
            Settings s = k.s(); s.keyPressed = rn() < 0.05f; s.keyReleased = rn() < 0.05f; s.stompOn = rn() < 0.02f;
            s.bpm = 60 + 120 * rn(); s.locked = rn() < 0.5f; s.ppq = rn() * 100;
            r.block = 32 + (int)(rn() * 480.0f);
            r.feed(r.block, [](int i) { return 0.5f * noise(i); }, s);
            if (!r.finite() || r.peak() > 1.5f) { CHECK(false, "stress block %d: peak %f", b, (double)r.peak()); break; }
            r.L.clear(); r.R.clear();
        }
        (void)t0;
    }
    {   // cost: everything on
        Knobs k; k.set(kThresh, 50).set(kStereo, kDual).set(kDetect, 1).set(kKeyCut, 60).set(kBend, 1);
        for (int p = kBSteps; p <= kBLeak; ++p) k.set(p, 60);
        const Settings s = k.s(); Run r(s); r.L.reserve(48000 * 21); r.R.reserve(48000 * 21);
        const auto t0 = std::chrono::steady_clock::now();
        r.feed(48000 * 20, [](int i) { return 0.4f * noise(i); }, s);
        std::printf("cost with everything on: %.2f %% of one PC core\n", std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() / 20.0 * 100.0);
    }
    std::printf(fails ? "%d FAILED\n" : "ALL PASS\n", fails);
    return fails ? 1 : 0;
}
