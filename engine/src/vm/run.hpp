// Executes a Program on a World. All state lives here; one Machine = one simulation.
#pragma once
#include <array>
#include <cstdint>
#include <cstdlib>
#include <functional>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "simlab/world.hpp"
#include "vm/compile.hpp"
#include "vm/ir.hpp"

namespace simlab {

bool evalTrig(const World& w, WorldOps& ops, const TrigRec& t, Ent e, Ent who);
bool evalSet(const World& w, WorldOps& ops, const SetNode& s, Ent e);

// What the script did, for the estimate of its cost in the game (needs CompileOptions::profile). Kinds of work: an instruction counts as one of them.
struct Work {
    enum Kind : uint8_t { Arith, Check, Scope, Modifier, Idle, Flag, Export, Fire, Other, KINDS, None = KINDS };
    static const char* name(int kind);
    static Kind kind(const Ins& i, const Ins* before);
    using Sum = std::array<uint64_t, KINDS>;
    struct Func { uint64_t entered = 0; Sum all{}; };
    struct Open { int32_t site, place, event; Sum before; };                 // site: the calling instruction, place: root of the called function

    Sum total{};
    std::vector<uint64_t> changed;                   // by instruction: modifiers that were really added or removed (Modifier; the other runs of these statements are Idle)
    std::unordered_map<int32_t, Sum> inside;         // by calling instruction: work of what it called
    std::unordered_map<int32_t, Func> funcs;         // by place: work with everything called
    std::vector<Open> open;
    std::unordered_map<int32_t, int32_t> depth;      // by definition: its open calls (events can call themselves)
    std::vector<uint8_t> kinds;                      // by instruction
    // when an event starts and when it ends; `by` = the event that called it, NONE = not from an event
    std::function<void(int32_t event, int32_t by, bool begin)> onEvent;
};

struct RunOptions {
    bool lenient = false;                            // count unsupported statements instead of stopping (for debugging only)
    struct Watch { Ent ent; Id var; };
    std::vector<Watch> watch;                        // report every change of these cells
    std::vector<Watch> show;                         // values to print at trace points (ent NONE = the current scope)
};

class Machine {
public:
    Machine(Program& p, World& w, WorldOps& ops, Symbols& sym, Compiler& comp, RunOptions opt);
    ~Machine();
    Machine(const Machine&) = delete;
    Machine& operator=(const Machine&) = delete;

    void applyHistory();                             // initVars, initFlags, initMods, global targets
    // runs the function at `entry` in a scope of `ent` whose base seed is `seed`
    void run(int32_t entry, Ent ent, Ent from, uint32_t seed, int32_t event = -1);           // event: the one this is, for profiling
    void runEvent(int32_t event, Ent ent, Ent from, uint32_t seed);
    void runDeferred(const std::function<bool(const std::string&)>& skip);      // options of the events that ran, in order

    Fx var(Ent e, Id v) const { return vars_[index(e, v)]; }
    void setVar(Ent e, Id v, Fx x) { vars_[index(e, v)] = x; }
    bool flag(Ent e, int32_t f) const { return (column(f)[e >> 6] >> (e & 63)) & 1; }
    bool globalFlag(Id f) const { return static_cast<size_t>(f) < globals_.size() && globals_[static_cast<size_t>(f)] != 0; }
    void setGlobalFlag(Id f, bool on);
    // a state from outside (Sim::loadState): empty everything, then put it in by name
    void reset();
    void setFlag(Ent e, const std::string& name);
    void putModifier(Ent e, const std::string& name, bool hidden, bool permanent);
    void setGlobalTarget(const std::string& name, Ent e);
    const std::vector<EntMod>& mods(Ent e) const { return mods_[static_cast<size_t>(e)]; }

    std::vector<Fx> series;                          // last logged value per Program::series
    std::function<void(int32_t event)> onEvent;      // after an event's `immediate`
    // blocks of on_actions the engine fires itself (entries, NONE = the tree has none)
    struct OnActions { int32_t ownerChange = NONE, capitalMoved = NONE, annexed = NONE, dependencyGained = NONE, dependencyLost = NONE, newMonarch = NONE; } onAction;
    void runNested(int32_t entry, Ent ent, Ent from); // inside a running effect, at once
    // the same for script far from the simulation (reactions to a new ruler, to a new overlord): what the engine does not know there is skipped and
    // reported in `skipped`, it does not end the run
    void runReaction(int32_t entry, Ent ent, Ent from);
    void runWhileLoading(int32_t entry, Ent ent);    // events called there never come (Pol_Tmp1 of PTM_Politics.005 is missing in all 94 countries)
    std::vector<std::pair<int32_t, uint64_t>> skipped;                           // Program::unsupported, how often
    int32_t hookEvent = -1;                          // the event onEvent is called for
    std::function<void(const std::string&)> traceOut;

    struct Stats {
        uint64_t instructions = 0, saturated = 0, wrapped = 0, divZero = 0, wrongScope = 0, unsupported = 0, longWhile = 0, draws = 0;
    } stats;
    // `while` loops the game would have cut off after 100,000 passes too: by instruction, in the order of the first time
    struct LongLoop { int32_t pc; int32_t first; uint64_t count; };               // first = iteration (0 = before the first)
    std::vector<LongLoop> longLoops;
    std::function<void(const LongLoop&)> onLongLoop;                             // the first time of each
    int32_t iteration = 0;                           // set by the caller
    std::vector<uint64_t> hits;                      // executions per instruction, when profiling is on
    bool profile = false;
    Work work;

private:
    struct Frame {
        Fx* v;
        Ent ent, root, from;
        int32_t prev;
        uint32_t base, state;
    };
    struct LoopRec {
        const Ent* p; const Ent* end;                // the list that is walked; p = nullptr: bit scan
        int32_t recheck;
        size_t top;
        const uint64_t* flag = nullptr;              // only members with this flag (tested when their turn comes)
        const uint64_t* mask = nullptr;              // bit scan: members of the list, ascending ids
        const Ent* coll = nullptr; const Ent* collEnd = nullptr;
    };
    struct CallRec { int32_t ret; int32_t event; };                          // event = -1: a plain call
    struct Deferred { int32_t event; Ent ent, root, from; uint32_t base; bool reaction; };

    uint64_t* column(int32_t f) const { return flags_.get() + static_cast<size_t>(f) * flagWords_; }
    void longLoop(int32_t pc);
    void count(int32_t pc);                          // profiling: one instruction
    void open(int32_t site, int32_t entry, int32_t event);
    void close();
    Ent scan(const uint64_t* a, const uint64_t* b, Ent from) const;                                 // first province >= from in both sets, NONE
    size_t index(Ent e, Id v) const { return static_cast<size_t>(e) * stride_ + static_cast<size_t>(v); }
    template <bool Slow> void exec(int32_t pc);
    void push(Ent e, int32_t prev, uint32_t base, uint32_t state, Ent root, Ent from);
    Ent resolve(ScopeRef r, const Frame& f) const;
    bool testSet(int32_t i, Ent e) {
        SetRec& s = p_.sets[static_cast<size_t>(i)];
        if (s.epoch == w_.epoch || (s.isStatic && s.epoch >= 0)) return (s.bits[static_cast<size_t>(e) >> 6] >> (e & 63)) & 1;
        return testSetSlow(s, e);
    }
    bool testSetSlow(SetRec& s, Ent e);
    void fillSet(SetRec& s);
    bool testTrig(const TrigRec& t, const Frame& f) { return evalTrig(w_, ops_, t, f.ent, resolve(t.who, f)); }
    void findList(List l, int32_t arg, const Frame& f, const Ent*& p, const Ent*& end);
    void setLoop(int32_t set, bool recheck, const uint64_t*& mask, const Frame& f, const Ent*& p, const Ent*& end);
    void refreshLists();
    int32_t scopedFlag(int32_t base, Ent who);       // id of the flag `Name` + tag or province id
    void effect(const EffectRec& e, const Frame& f);
    void cede(Ent prov, Ent who);
    void annexed(Ent dead, Ent by);
    void answer(const Deferred& d);                  // options and `after` of an event
    void subject(Ent who, Ent lord, Id type);        // lord NONE = set free
    void addMod(Ent e, Id m, uint16_t x);
    void remMod(Ent e, Id m);
    void grow();                                     // after compiling: check capacities, size the side tables
    Fx mulSlow(Fx a, Fx b);
    Fx divSlow(Fx a, Fx b);
    std::string scopeName(Ent e) const;
    void trace(int32_t text, bool in);
    void checkWatch(int32_t pc);

    Program& p_;
    World& w_;
    WorldOps& ops_;
    Symbols& sym_;
    Compiler& comp_;
    RunOptions opt_;

    size_t stride_ = 0, modWords_ = 0;
    size_t flagWords_ = 0;                           // flags are stored by flag: one bit per entity
    struct Free { void operator()(void* p) const { std::free(p); } };
    std::unique_ptr<Fx[], Free> vars_;
    std::unique_ptr<uint64_t[], Free> flags_, modBits_;
    std::vector<std::vector<EntMod>> mods_;
    std::vector<uint8_t> globals_;
    std::vector<Ent> targets_, globalTargets_;
    std::unordered_map<int64_t, int32_t> scopedFlags_;

    std::vector<Frame> frames_;
    int32_t fp_ = 0;
    std::vector<LoopRec> loops_;
    int32_t lp_ = 0;
    std::vector<CallRec> calls_;
    int32_t cp_ = 0;
    std::vector<int32_t> whiles_;
    std::vector<Ent> arena_;
    size_t top_ = 0;
    const Ent* collBegin_ = nullptr;
    const Ent* collEnd_ = nullptr;
    std::vector<Deferred> deferred_;

    std::vector<Ent> provinces_, countries_;
    std::vector<uint64_t> provinceBits_;
    int64_t listEpoch_ = -1;
    std::vector<Fx> watched_;
    int32_t lastPc_ = 0;
    int traceDepth_ = 0;
    int reaction_ = 0;
    bool loading_ = false;                           // events are lost
};

}  // namespace simlab
