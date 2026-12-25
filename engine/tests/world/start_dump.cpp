// world_start_dump SRC EU4 [OUT.json]: builds the start state, prints timing and everything not understood.
// Not a unit test by itself: tools/world_compare.py runs it and compares the JSON with tools/startstate.py.
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iostream>

#include "../../src/world/start.hpp"

int main(int argc, char** argv) {
    if (argc < 3) { std::puts("usage: start_dump SRC EU4 [OUT.json]  (skipped)"); return 0; }
    try {
        auto t0 = std::chrono::steady_clock::now();
        auto s = world::load_start(world::Files(argv[1], argv[2]), world::shipped_inputs());
        auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - t0).count();
        int n = 0;
        for (auto& c : s->countries.data) n += c.exists;
        std::printf("loaded in %d ms: %d countries, %d exist\n", (int)ms, (int)s->countries.size(), n);
        for (auto* m : {&s->unsupported, &s->problems, &s->unknown_triggers}) for (auto& [k, v] : *m) std::printf("  %s: %d\n", k.c_str(), v);
        if (argc > 3) { std::ofstream f(argv[3], std::ios::binary); std::string j = world::start_json(*s); f.write(j.data(), (std::streamsize)j.size()); if (!f) return 1; }
    } catch (const std::exception& e) { std::fprintf(stderr, "error: %s\n", e.what()); return 1; }
    return 0;
}
