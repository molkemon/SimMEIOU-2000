// One simulation from source tree to result: what happens when a developer starts the game as MAP, clicks "Run Sim" and
// then "Finalise".
#pragma once
#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "front/library.hpp"
#include "simlab/world.hpp"
#include "vm/compile.hpp"
#include "vm/run.hpp"

namespace simlab {

struct SimOptions {
    std::string src, eu4, rolls;
    std::string state;                               // a file of tools/save_state.py: go on from there instead of from the first day
    int32_t iters = 350;
    uint32_t rulers = 0;                             // seed of the rolled rulers, 0 = the fixed set
    uint32_t seed = 1;                               // base seed of the scope of the option "Run Sim"
    bool finalise = true;
    std::vector<std::string> watch, show;            // cells as text: 116.Class_Total, FRA.iter, Class_Total (current scope)
    CompileOptions compile;
    RunOptions run;
};

class Sim {
public:
    explicit Sim(SimOptions o);
    static constexpr const char* LOOP = "POP_StartUp.007";                     // the event that repeats the year
    static constexpr const char* FINAL = "POP_StartUp.008";                    // the event behind "Finalise"

    Files files;                                     // overrides: files.patch() before prepare()
    Diags diags;
    Symbols sym;
    World world;
    Program program;
    std::unique_ptr<Library> lib;
    std::unique_ptr<WorldOps> ops;
    std::unique_ptr<Compiler> compiler;
    std::unique_ptr<Machine> machine;

    std::function<void(const char*)> onPhase;        // parse, compile, startup, iterate, finalise
    std::function<void(int32_t)> onIteration;        // after iteration n (1-based), the world series is in machine->series

    void prepare();                                  // read and compile
    void run();
    void finaliseAgain();                            // for counting: what it costs when nothing has to be set up for the first time
    std::string when(int32_t iteration) const;       // "before the first iteration", "in iteration 12", "in Finalise"
    // the definition (or event) a line of the script belongs to; the code may have been put into a caller
    std::string definitionAt(const Site& at) const;
    void compileReachable();                         // every event the simulation can call, for reports
    // on_actions the game fires while the script runs, compiled apart: they reach hundreds of events that never happen on the first day.
    // all = false: without on_new_monarch, which changes nothing the simulation reads
    void compileReactions(bool all);
    const SimOptions& options() const { return opt_; }
    int32_t iteration() const { return iter_; }

    // rows of an output file: provinces and countries in the order of MEIOU's own export
    std::vector<Ent> exportProvinces() const, exportCountries() const;

private:
    void startup();
    void loadState(const std::string& path);         // state.cpp
    void historyDecisions();
    RunOptions::Watch cell(const std::string& text);
    void click(int32_t entry, uint32_t seed);
    SimOptions opt_;
    int32_t census_ = NONE, runOption_ = NONE, popup_ = NONE, finalOption_ = NONE, onStartup_ = NONE, onConquest_ = NONE, iter_ = 0;
    Machine::OnActions on_;
    struct Reaction { int32_t* slot; const pdx::Node* node; pdx::File* file; };
    std::vector<Reaction> reactions_;
    Ent aaa_ = NONE, map_ = NONE;
    std::vector<std::unique_ptr<pdx::File>> extra_;
};

}  // namespace simlab
