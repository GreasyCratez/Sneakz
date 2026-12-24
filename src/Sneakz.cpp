// Sneakz.cpp - Sneakz: an attack / decay envelope on a VCA, in stereo. An effect for standalone MPCs.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/sneak_engine.h (signal flow at its top), the parameter list in src/sneak_params.h, the defaults,
// the settings map and the programs in src/sneak_map.h (all shared with the tests). This file feeds the engine, turns the
// trigger key and the footswitch into events, follows the MPC's tempo, moves the lamps and formats the values.
//
// Threads: a screen thread writes and announces the two read-only lamp parameters and lets the trigger key spring back, the way Clampz, TouchEQ 8 and Wavez do
// (tested on a Key 61): at most 25 pictures a second, only what changed, nothing while the pedal is idle. process() never
// calls the host (the exception: the short report after a preset pick, gc_preset_report.h) and shares only relaxed
// atomics with that thread. prepare() / reset() only raise a flag; the engine is reset at the start of the next block.
//
// Effects get no MIDI on the MPC, so the trigger key is a parameter: play it on the screen, or draw it as automation.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "sneak_map.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdio>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

using namespace snp;

class Sneakz : public mpc::Plugin
{
public:
    Sneakz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int i) { addParam(floatParam(id, name, 0.0f, 127.0f, kDef[i], "", 0)); };
        auto list = [&](const char* id, const char* name, std::vector<std::string> c, int i) { addParam(choiceParam(id, name, std::move(c), (int)kDef[i])); };
        knob("output", "Output", kOutput);
        // the pedal face, strip by strip
        knob("a_curve", "A Curve", kACurve);
        knob("a_length", "A Length", kALength);
        knob("d_curve", "D Curve", kDCurve);
        knob("d_length", "D Length", kDLength);
        knob("level", "Level", kLevel);
        knob("thresh", "Auto Thresh", kThresh);
        addParam(boolParam("stomp", "Stomp", true));
        // the external footswitch and the clock jack
        addParam(boolParam("trigger", "Trigger", false));
        list("keymode", "Key Mode", { "One Shot", "Gate", "Swell" }, kKeyMode);
        list("clock", "Clock", std::vector<std::string>(kClockNames, kClockNames + kNumClocks), kClock);
        // ours
        list("detect", "Detect", { "Level", "Onset" }, kDetect);
        list("restart", "Restart", { "Zero", "Glide" }, kRestart);
        list("stereo", "Stereo", { "Link", "Dual", "Pan" }, kStereo);
        knob("hold", "Hold", kHold);
        knob("floor", "Floor", kFloor);
        knob("keycut", "Key Cut", kKeyCut);
        // BENT: circuit bends on the controller board. Inert while Bend is down.
        knob("b_steps", "Steps", kBSteps);          // DAC bits pulled: the envelope climbs stairs
        knob("b_bounce", "Bounce", kBBounce);       // the end of the decay fires the envelope again, smaller and shorter
        knob("b_starve", "Starve", kBStarve);       // the VCA's bias runs out: it spits as it closes
        knob("b_thump", "Thump", kBThump);          // the control voltage leaks into the sound
        knob("b_jitter", "Jitter", kBJitter);       // a finger on the clock crystal: every length comes out different
        knob("b_leak", "Leak", kBLeak);             // treble creeps round the closed VCA
        list("b_law", "Law", { "Stock", "Flip", "Fold" }, kBLaw);
        addParam(boolParam("b_bend", "Bend", false));
        auto lamp = [this](const char* id, const char* name) { Param p = floatParam(id, name, 0.0f, 1.0f, 0.0f, "", 4); p.automatable = false; addParam(p); };
        lamp("d_env", "Env Lamp");
        lamp("d_trig", "Trig Lamp");
        if (numParams() != kNumParams) mpc::log("Sneakz: parameter count mismatch");
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v(kDef, kDef + kNumParams);
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    ~Sneakz() override { stopScreen(); }

    // Called by the entry point below: the thread never sees a half-built or half-deleted plugin.
    void startScreen()
    {
#if !defined(__wasm__)
        if (!screen_.joinable()) screen_ = std::thread([this] { screenLoop(); });
#endif
    }
    void stopScreen()
    {
        { std::lock_guard<std::mutex> lk(mutex_); stop_ = true; }
        wake_.notify_all();
        if (screen_.joinable()) screen_.join();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override
    {
        resetPending_.store(true, std::memory_order_release);
        resync_.store(true, std::memory_order_release);
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { engine_.prepare((float)newFs); resetPending_.store(true); }
        const bool doReset = resetPending_.exchange(false, std::memory_order_acq_rel);

        int changed = 0;
        for (int i = 0; i < kNumUser; ++i)
        {
            const float nv = getNormalised(i);
            if (nv == last_[i]) continue;
            last_[i] = nv;
            ++changed;
        }
        if (changed > 0 || doReset)                          // the knob laws use pow(): only when something moved
        {
            float v[kNumParams] = {};
            for (int i = 0; i < kNumUser; ++i) v[i] = param(i).toPlain(last_[i]);
            const bool key = set_.key, stomp = set_.engaged;
            set_ = toSettings(v);
            // A program pick or a project load moves many parameters in one block: then the switches only re-sync.
            const bool pick = doReset || changed >= 3;
            set_.keyPressed = !pick && set_.key && !key;
            set_.keyReleased = !set_.key && key;             // always let go, or a gate could hang
            set_.stompOn = !pick && set_.engaged && !stomp;
        }
        else set_.keyPressed = set_.keyReleased = set_.stompOn = false;
        if (doReset) engine_.restart();
        set_.bpm = ctx.transport.tempoValid && ctx.transport.bpm > 1.0 ? ctx.transport.bpm : 120.0;
        set_.locked = ctx.transport.playing && ctx.transport.ppqValid;
        set_.ppq = set_.locked ? ctx.transport.ppqPos : 0.0;

        engine_.set(set_);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, ctx.numFrames);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        auto say = [&](const char* fmt, double x) { std::snprintf(buf, sizeof buf, fmt, x); out = buf; return true; };
        auto db = [&](float g) { if (g <= 0.00001f) { out = "Off"; return true; } return say("%+.1f dB", 20.0 * std::log10((double)g)); };
        auto secs = [&](float t) { return t < 0.9995f ? say("%.0f ms", t * 1000.0) : say("%.2f s", t); };
        const bool clocked = getInt(kClock) > 0;
        const snk::Mode mode = snk::modeOf(param(kThresh).toPlain(getNormalised(kThresh)));
        switch (index)
        {
            case kOutput: return say("%+.1f dB", snk::outputDb(v));
            case kALength: case kDLength: return secs(snk::lengthSec(v));
            case kACurve: case kDCurve:
            {
                const int c = (int)std::lround((snk::noon(v) - 0.5f) * 200.0f);
                if (c == 0) { out = "Linear"; return true; }
                return c < 0 ? say("Exp %.0f", -c) : say("Inv %.0f", c);
            }
            case kLevel:                                     // depth while the envelope cycles, volume when it is triggered
                if (clocked ? mode != snk::kManual : mode == snk::kLfo) return say("%.0f %%", snk::frac(v) * 100.0);
                return db(snk::volumeGain(v));
            case kThresh:
                if (snk::modeOf(v) == snk::kManual) { out = "Man Trig"; return true; }
                if (clocked) return say("LFO x%.0f", snk::multOf(v));
                if (snk::modeOf(v) == snk::kLfo) { out = "LFO"; return true; }
                return say("%.0f dB", snk::threshDb(v));
            case kHold: if (v < 0.5f) { out = "Off"; return true; } return secs(snk::holdSec(v));
            case kFloor: if (v < 0.5f) { out = "Shut"; return true; } return say("%.1f dB", 20.0 * std::log10((double)snk::floorGain(v)));
            case kKeyCut: if (v < 0.5f) { out = "Off"; return true; } return say("%.0f Hz", snk::keyCutHz(v));
            case kBSteps: case kBBounce: case kBStarve: case kBThump: case kBJitter: case kBLeak:
                if (v < 0.5f) { out = "Off"; return true; }
                return say("%.0f %%", snk::frac(v) * 100.0);
            case kTrigger: out = "Trigger"; return true;       // it moves by itself: no state to read
            case kEnvLamp: case kTrigLamp: out.clear(); return true;
            default: break;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Sneakz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('S', 'n', 'k', 'z');         // == "uid" in plugin.json
        i.version = 1000;                                    // 0.1.0 = X*10000 + Y*1000 + Z*10
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    // ---- the lamp thread ----
    static constexpr int kEnvFrames = 17;                    // the skin's lamp and meter strips

    void screenLoop()
    {
        std::unique_lock<std::mutex> lk(mutex_);
        while (!stop_)
        {
            wake_.wait_for(lk, std::chrono::milliseconds(40), [this] { return stop_; });
            if (!stop_) screenTick();
        }
    }
    void show(int p, float norm, float& shown)
    {
        if (shown == norm && getNormalised(p) == norm) return;
        setNormalised(p, norm);
        shown = norm;
        notifyHostParameterChanged(p);
    }
    void screenTick()
    {
        if (resync_.exchange(false, std::memory_order_acq_rel)) shownEnv_ = shownTrig_ = -1.0f;
        const float e = std::clamp(engine_.envShown.load(std::memory_order_relaxed), 0.0f, 1.0f);
        show(kEnvLamp, std::ceil(e * (kEnvFrames - 1) - 0.02f) / (float)(kEnvFrames - 1), shownEnv_);
        const uint32_t f = engine_.fires.load(std::memory_order_relaxed);
        if (f != seen_) { seen_ = f; blink_ = 2; }           // 80 ms, long enough to see
        show(kTrigLamp, blink_ > 0 ? 1.0f : 0.0f, shownTrig_);
        if (blink_ > 0) --blink_;
        // The trigger key springs back by itself, so that every touch is a new press. In Gate it stays where the finger
        // or the automation put it: there the release matters.
        const bool held = getNormalised(kTrigger) >= 0.5f && std::lround(param(kKeyMode).toPlain(getNormalised(kKeyMode))) != snk::kGate;
        keyTicks_ = held ? keyTicks_ + 1 : 0;
        if (keyTicks_ >= 4) { setNormalised(kTrigger, 0.0f); notifyHostParameterChanged(kTrigger); keyTicks_ = 0; }
    }

    snk::Engine engine_;
    snk::Settings set_;                                      // audio thread only
    float last_[kNumUser] = {};
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };

    // lamp thread only, apart from the atomics and stop_ (under mutex_)
    float shownEnv_ = -1.0f, shownTrig_ = -1.0f;
    uint32_t seen_ = 0;
    int blink_ = 0, keyTicks_ = 0;
    std::thread screen_;
    std::mutex mutex_;
    std::condition_variable wake_;
    bool stop_ = false;
    std::atomic<bool> resync_{ false };
};

// Entry: GC_PLUGIN_ENTRY's (gc_preset_report.h) plus the lamp thread: started once the plugin object is completely built,
// stopped on effClose before it is deleted.
namespace {
VstIntPtr sneakzDispatcher(AEffect* e, VstInt32 opcode, VstInt32 index, VstIntPtr value, void* ptr, float opt)
{
    if (opcode == effClose && e != nullptr && e->object != nullptr)
        static_cast<Sneakz*>(static_cast<mpc::Plugin*>(e->object))->stopScreen();
    return gc::PresetReporting<Sneakz>::dispatcher(e, opcode, index, value, ptr, opt);
}
}  // namespace

extern "C" MPC_EXPORT AEffect* VSTPluginMain(audioMasterCallback host)
{
    AEffect* e = gc::PresetReporting<Sneakz>::create(host);
    if (e == nullptr) return nullptr;
    e->dispatcher = &sneakzDispatcher;
    if (e->object != nullptr) static_cast<Sneakz*>(static_cast<mpc::Plugin*>(e->object))->startScreen();
    return e;
}
#if defined(__APPLE__)
extern "C" MPC_EXPORT AEffect* main_macho(audioMasterCallback host) { return VSTPluginMain(host); }
#endif
