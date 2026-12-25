// Lists: every number of the reachable script, and which keys every definition writes.
#pragma once
#include <string>

#include "app/sim.hpp"

namespace simlab {
std::string paramLines(Sim& s);                      // one JSON object per line; after compileReachable()
std::string writeList(Sim& s);                       // {"definition": ["key", ...]}
}  // namespace simlab
