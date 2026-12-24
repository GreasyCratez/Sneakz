// End to end, on the real library (Linux / WSL, tools/check_linux.sh): the trigger key fires and springs back, the lamps
// follow, a program pick fires nothing, an idle plugin leaves the host alone, and it closes cleanly while running.
//   plugin_e2e <sneakz.so>
#include "mpc_plugin.h"
#include "sneak_map.h"

#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <dlfcn.h>
#include <set>
#include <thread>
#include <vector>

using namespace snp;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static std::atomic<int> automates{ 0 }, fromAudio{ 0 };
static std::thread::id audioThread;
static std::atomic<bool> inProcess{ false };
static VstIntPtr host(AEffect*, VstInt32 op, VstInt32, VstIntPtr, void*, float)
{
    if (op == audioMasterVersion) return 2400;
    if (op == audioMasterAutomate) { ++automates; if (inProcess && std::this_thread::get_id() == audioThread) ++fromAudio; }
    return 0;
}

static AEffect* e;
static std::vector<float> in(128, 0.5f), l(128), r(128);
static float run(float seconds)                                             // real time, constant input; the loudest sample
{
    float peak = 0;
    for (int b = 0; b < (int)(seconds * 48000 / 128); ++b)
    {
        float* i2[2] = { in.data(), in.data() };
        float* o2[2] = { l.data(), r.data() };
        inProcess = true; e->processReplacing(e, i2, o2, 128); inProcess = false;
        for (float x : l) peak = std::max(peak, std::fabs(x));
        std::this_thread::sleep_for(std::chrono::microseconds(2600));
    }
    return peak;
}
static void knob(int p, float v) { e->setParameter(e, p, v); }

int main(int argc, char** argv)
{
    void* so = argc > 1 ? dlopen(argv[1], RTLD_NOW) : nullptr;
    if (!so) { std::printf("cannot load: %s\n", dlerror()); return 1; }
    auto entry = (AEffect * (*)(audioMasterCallback)) dlsym(so, "VSTPluginMain");
    audioThread = std::this_thread::get_id();
    e = entry(host);
    auto dsp = [&](int op, VstIntPtr v = 0, float o = 0) { return e->dispatcher(e, op, 0, v, nullptr, o); };
    dsp(effOpen); dsp(effSetSampleRate, 0, 48000.0f); dsp(effSetBlockSize, 128); dsp(effMainsChanged, 1);

    // manual, 10 ms up and down: one block group per knob, so that nothing counts as a program pick
    for (auto kv : std::vector<std::pair<int, float>>{ { kThresh, 1 }, { kLevel, 64.0f / 127 }, { kOutput, 64.0f / 127 }, { kALength, 0 }, { kDLength, 0.3f } }) { knob(kv.first, kv.second); run(0.01f); }
    run(0.6f);
    CHECK(run(0.3f) < 1e-5f, "manual mode leaks");
    const int quiet = automates;
    run(0.5f);
    CHECK(automates == quiet, "%d host calls while idle", automates - quiet);
    for (int k = 0; k < 3; ++k)                                             // every touch counts
    {
        knob(kTrigger, 1);
        const float p = run(0.3f);
        CHECK(p > 0.45f, "touch %d: peak %f", k, (double)p);
        CHECK(e->getParameter(e, kTrigger) == 0.0f, "the trigger key did not spring back");
        run(0.3f);
    }
    {   // the lamp follows the envelope
        std::set<int> seen; bool blink = false;
        knob(kDLength, 0.55f); run(0.05f); knob(kTrigger, 1);
        for (int k = 0; k < 60; ++k) { run(0.02f); seen.insert((int)std::lround(e->getParameter(e, kEnvLamp) * 16)); blink |= e->getParameter(e, kTrigLamp) > 0.5f; }
        std::printf("env lamp pictures seen: %d, trigger lamp blinked: %d\n", (int)seen.size(), (int)blink);
        CHECK(seen.size() >= 8 && blink, "lamps");
    }
    {   // gate: open while held, and the key stays where the finger is
        knob(kKeyMode, 0.5f); run(0.8f); knob(kDLength, 0.1f); run(0.05f);
        knob(kTrigger, 1); run(0.6f);
        CHECK(run(0.1f) > 0.45f && e->getParameter(e, kTrigger) == 1.0f, "gate did not stay open");
        knob(kTrigger, 0); run(0.3f);
        CHECK(run(0.1f) < 1e-5f, "gate did not close");
    }
    {   // picking a manual program must not fire it
        int hand = 0; for (const ProgDef& pd : programs()) { if (std::string(pd.name) == "Stomp Swell") break; ++hand; }
        knob(kStomp, 0); run(0.1f);
        dsp(effSetProgram, hand); run(0.5f);
        CHECK(run(0.2f) < 1e-5f, "a program pick fired the envelope");
    }
    CHECK(fromAudio.load() < 60, "%d host calls from process()", fromAudio.load());   // only the short report after a pick
    knob(kThresh, 0); run(0.2f);
    dsp(effMainsChanged, 0); dsp(effClose);
    std::printf(fails ? "e2e: %d FAILED\n" : "e2e: ALL PASS (%d automate calls)\n", fails ? fails : automates.load());
    return fails ? 1 : 0;
}
