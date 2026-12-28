// Counts the work of a short simulation by definition (scripted effects, triggers, events): `simlab-engine profile`.
#pragma once
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "app/sim.hpp"

namespace simlab {

// Everything between two calls of an event by the loop of the simulation belongs to one part: "POP_Census.002" for the event and what it calls, LOOP for the loop itself.
class Profiler {
public:
    Profiler(Sim& s, int32_t skip);                  // before Sim::prepare; iterations before the first one that counts
    void run();                                      // the whole simulation
    std::string text(const std::string& version) const;                      // JSON, format in engine/DESIGN.md

private:
    struct Count { uint64_t n = 0; Work::Sum own{}, all{}; };
    struct Part { uint64_t n = 0; std::map<int32_t, Count> defs; std::map<std::pair<int32_t, int32_t>, Count> calls; };                 // by Program::placeNames
    enum Phase { Start, Year, Final, PHASES };

    void harvest(Phase phase, const std::string& part);
    Sim& s_;
    int32_t skip_, years_ = 0;
    std::map<std::string, Part> parts_[PHASES];
};

}  // namespace simlab
