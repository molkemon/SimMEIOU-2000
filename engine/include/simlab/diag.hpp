// Messages about the source tree. `Error` stops a run, `Warn` is shown, `Info` only with -v.
#pragma once
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace simlab {

enum class Level { Info, Warn, Error };
struct Diag { Level level; std::string msg, file; int line = 0; };

struct Diags {
    std::vector<Diag> list;
    void add(Level l, std::string msg, std::string file = {}, int line = 0) { list.push_back({l, std::move(msg), std::move(file), line}); }
    bool failed() const { for (auto& d : list) if (d.level == Level::Error) return true; return false; }
};

// Thrown for anything that must end a run with a message (bad input, unsupported statement executed, limits).
struct Fatal : std::runtime_error { using std::runtime_error::runtime_error; };

}  // namespace simlab
