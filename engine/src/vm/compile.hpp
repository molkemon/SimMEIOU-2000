// Script -> Program. Definitions are compiled once per distinct argument list; events when first called.
#pragma once
#include <deque>
#include <functional>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>

#include "front/library.hpp"
#include "simlab/world.hpp"
#include "vm/ir.hpp"

namespace simlab {

struct CompileOptions {
    std::set<std::string, std::less<>> traceDefs;    // definitions and events to report at entry and exit
    std::set<std::string, std::less<>> popups;       // events that wait for a click: their options are not run by themselves
    bool inlineSmall = true;
    bool profile = false;                            // for counting the work: every condition and loop as written, instructions know their definition
};

class Compiler {
public:
    Compiler(Library& lib, Symbols& sym, World& w, WorldOps& ops, Program& p, Diags& d, CompileOptions o = {});

    // `effect = { }` of a government reform: runs whenever the script adds the reform
    void reformEffects(const pdx::File& f);

    int32_t eventIndex(std::string_view id);         // creates the record; NONE when no such event
    int32_t compileEvent(int32_t index);             // entry point of trigger + immediate; also fills `options`
    // a block of effects as a function of its own (option of an event, on_startup ...)
    int32_t compileBlock(const pdx::Node& node, const std::string& name, pdx::File* file);
    int32_t compileWeights(const std::vector<const pdx::Node*>& options, const std::string& name, pdx::File* file, std::vector<int32_t>& vars);
    // everything the events compiled so far can call, until nothing new appears
    void compileAll();

    // for the comparison with other expanders: hash and token count of the fully expanded statement list
    struct Digest { uint64_t h = 0, len = 0; };
    Digest digestEvent(std::string_view id);

    Library& library() { return lib_; }
    bool usesModifier(std::string_view name) const { const Id m = sym_.modifiers.find(name); return m != NONE && usedMods_.count(m) > 0; }
    const std::vector<std::string>& usedDefs() const { return usedDefs_; }
    std::unordered_map<std::string, std::set<Id>> writes;                       // definition -> variables it writes itself

private:
    struct Stm {
        const pdx::Node* n;
        const Env* env;
        std::string_view key, text;
        const Def* def;                              // the definition it is written in; nullptr in an event
        int32_t in = -1;                             // when profiling, a pasted statement: its place
        bool first = false;                          // ... the first one of the call
    };
    using Stms = std::vector<Stm>;

    struct Cond {
        enum Type : uint8_t { Const, And, Or, Not, Leaf, Scoped, Any, All, Set, Called } type = Const;       // Called: a scripted trigger, when profiling
        bool val = true;                             // Const
        std::vector<Cond> kids;
        Ins pre, test;                               // Leaf: optional load, then the jump-if-true instruction
        ScopeRef ref;                                // Scoped
        List list = List::Fixed;                     // Any, All
        int32_t arg = 0;
        SetNode set;                                 // Set
        Site site;
    };

    struct Fn { int32_t entry = -1, size = 0; bool changesEpoch = false, busy = false; std::vector<Id> wrote; };

    // the function being written
    struct Out {
        std::vector<Ins> code;
        std::vector<Site> sites;
        bool changesEpoch = false;
        const Site* fixedSite = nullptr;             // inside a key wrapper: the line of the call
        std::string where;
        const Def* def = nullptr;
        std::vector<Id> wrote;                       // key wrappers only: passed on to the caller
    };

    int32_t at() const { return static_cast<int32_t>(o_->code.size()); }
    int32_t emit(Op op, Site s, int32_t a = 0, int32_t b = 0, int32_t c = 0, uint16_t x = 0);
    void patch(int32_t ins, int32_t target) { o_->code[static_cast<size_t>(ins)].c = target - ins; }
    int32_t finish(Out& o);                          // appends to the program, returns the entry
    void record(int32_t entry, std::string name, std::string args);

    const Env& keep(Env e) { envs_.push_back(std::move(e)); return envs_.back(); }
    void collect(const pdx::Block& b, const Env& env, const Def* def, Stms& out);
    const pdx::Block* blockOf(const Stm& s, const Env*& env);
    Stms kids(const Stm& s);                         // the statements inside, limits included
    std::string textOf(const Stm& s);
    std::string_view edgeKey(const Stm& s, bool first);
    Site site(const Stm& s);
    int32_t fileId(const pdx::File* f);
    int32_t place(std::string_view def, bool function);                          // the place of a definition: a function of its own, or pasted here
    void pasted(const Def& d, const Stm& call, Stms& in);
    struct Inside {                                  // statements compiled while it lives belong to `in` (-1: no change)
        int32_t& now; const int32_t before;
        Inside(int32_t& n, int32_t in) : now(n), before(n) { if (in >= 0) now = in; }
        ~Inside() { now = before; }
        Inside(const Inside&) = delete;
        Inside& operator=(const Inside&) = delete;
    };
    static bool isElse(std::string_view k) { return k == "else" || k == "else_if"; }

    // effects
    void effects(Stms v);
    void effect(const Stm& s, Stms& v, size_t& i);
    void call(Def& d, const Stm& s);
    void ifChain(Stms& v, size_t& i);
    void whileLoop(const Stm& s);
    void triggerSwitch(const Stm& s);
    void randomList(const Stm& s);
    bool scopeEffect(const Stm& s);
    void loop(List list, int32_t arg, const Stm& s, bool pre, bool pick);
    void noteWrite(Id v);
    void variableEffect(const Stm& s, Op opI);
    void exportEffect(const Stm& s);
    bool modifierEffect(const Stm& s);
    bool worldEffect(const Stm& s);
    void eventCall(const Stm& s);
    void unsupported(const Stm& s, const std::string& why);
    int32_t unsupportedRec(const Stm& s, const std::string& why);

    // conditions
    Cond limitOf(Stms& v);                           // takes the `limit` statements out of v
    Cond condList(const Stms& v, Cond::Type t);
    Cond cond(const Stms& v, size_t& i);
    Cond condIf(const Stms& v, size_t& i);
    Cond trigger(const Stm& s, std::string_view name, std::string_view value, const pdx::Block* block, const Env* env);
    Cond variableTrigger(const Stm& s, bool equal);
    Cond scopeTrigger(const Stm& s, bool& known);
    Cond unknown(const Stm& s, const std::string& why);
    static Cond constant(bool v) { Cond c; c.type = Cond::Const; c.val = v; return c; }
    Cond simplify(Cond c);
    static Op negate(Op op);
    // jumps to the returned positions when the condition equals `when`, else falls through
    void branch(const Cond& c, bool when, std::vector<int32_t>& jumps);
    int32_t setIndex(const SetNode& s);
    int32_t takeFlag(Cond& c);                       // removes one `has flag` that must hold from the condition: flag + 1, or 0
    static bool pure(const Cond& c);

    // operands
    ScopeRef scopeRef(std::string_view name);
    struct Operand { enum { None, Number, Var, Scope } kind = None; Fx value = 0; int32_t var = 0; ScopeRef ref; };
    Operand operand(std::string_view which);
    struct TwoOperands { int32_t var = -1; Operand rhs; };
    bool fields(const Stm& s, TwoOperands& r);
    int32_t refIndex(ScopeRef r);
    // true: a flag named after a scope (Name@PREV); a = index of flagBases, b = the scope
    bool scopedFlag(bool province, std::string_view name, int32_t& a, int32_t& b);
    int32_t flag(bool province, std::string_view name) { return p_.flags.intern((province ? "p:" : "c:") + std::string(name)); }
    int32_t listIndex(const EntList& l, const std::string& key);
    bool findList(std::string_view name, int32_t& index);
    bool compileTrig(std::string_view name, std::string_view value, const pdx::Block* block, const Env* env, TrigRec& t, std::string& why);

    Digest digest(const Stms& v, bool trig);
    Digest digestToken(std::string_view t, bool quoted = false);
    static void join(Digest& a, const Digest& b);

    Library& lib_;
    Symbols& sym_;
    World& w_;
    WorldOps& ops_;
    Program& p_;
    Diags& d_;
    CompileOptions opt_;
    Out* o_ = nullptr;
    std::deque<Env> envs_;
    std::unordered_map<std::string, Fn> memo_;
    std::unordered_map<std::string, Digest> digests_;
    std::unordered_map<std::string, int32_t> events_, lists_, setIds_;
    std::unordered_map<const pdx::File*, int32_t> fileIds_;
    std::vector<std::string> usedDefs_;
    std::unordered_map<std::string, int32_t> seriesIds_;
    std::set<Id> usedMods_;
    std::unordered_map<std::string_view, std::pair<const pdx::Node*, const pdx::File*>> reforms_;
    int depth_ = 0;
    int32_t in_ = -1, level_ = -1;                   // place of the statements being compiled, and of the list they stand in
    std::unordered_map<std::string, int32_t> placeIds_;
    Env none_;
};

// triggers.cpp: names -> kinds
struct TrigInfo { std::string_view name; Trig kind; uint8_t arg; uint8_t change; };      // arg: see triggers.cpp
const TrigInfo* findTrig(std::string_view name);

}  // namespace simlab
