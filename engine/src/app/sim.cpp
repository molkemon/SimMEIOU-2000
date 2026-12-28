#include "app/sim.hpp"

#include <algorithm>

namespace simlab {

namespace {
constexpr const char* POPUP = "POP_StartUp.009";     // Play / Run Sim / Finalise
constexpr const char* POPUP_AGAIN = "POP_StartUp.010";
constexpr const char* CENSUS = "POP_Census.109";     // last event of an iteration, logs the world figures

bool calls(const pdx::Node& n, std::string_view event) {
    if (!n.block) return false;
    if (n.key == "country_event" && n.get("id") == event) return true;
    return std::any_of(n.block->begin(), n.block->end(), [&](const pdx::Node& k) { return calls(k, event); });
}
}  // namespace

Sim::Sim(SimOptions o) : files(o.src, o.eu4), opt_(std::move(o)) { opt_.compile.popups = {POPUP, POPUP_AGAIN}; }

void Sim::prepare() {
    if (onPhase) onPhase("parse");
    lib = std::make_unique<Library>(files, diags);
    sym.keyToVar = lib->keys();
    for (const auto& [k, v] : sym.keyToVar) sym.varToKey[v] = k;
    LoadOptions lo;
    lo.rollsFile = opt_.rolls;
    lo.rollSeed = opt_.rulers;
    loadStart(world, sym, files, lo, diags);
    ops = makeWorldOps(world, sym, files, diags);
    aaa_ = world.tag("AAA");
    map_ = world.tag("MAP");
    if (aaa_ == NONE || map_ == NONE) throw Fatal("the tree has no country AAA or MAP: not a MEIOU source tree");

    if (onPhase) onPhase("compile");
    compiler = std::make_unique<Compiler>(*lib, sym, world, *ops, program, diags, opt_.compile);
    for (const auto& rel : files.folder("common/government_reforms")) {
        extra_.push_back(pdx::parse(rel, files.read(rel), diags));
        compiler->reformEffects(*extra_.back());
    }
    Event* popup = lib->event(POPUP);
    if (!popup || !popup->node) throw Fatal(std::string("event ") + POPUP + " is missing: this version has no start simulation");
    for (const pdx::Node& n : *popup->node->block) {
        if (n.key != "option") continue;
        if (calls(n, LOOP)) runOption_ = compiler->compileBlock(n, "option Run Sim", popup->file);
        if (calls(n, FINAL)) finalOption_ = compiler->compileBlock(n, "option Finalise", popup->file);
    }
    popup_ = compiler->compileEvent(compiler->eventIndex(POPUP));
    if (runOption_ == NONE || finalOption_ == NONE) throw Fatal(std::string("event ") + POPUP + " has no option that runs or finalises the simulation");
    for (const auto& rel : files.folder("common/on_actions")) {
        auto f = pdx::parse(rel, files.read(rel), diags);
        for (const pdx::Node& n : f->root) {
            if (!n.block || n.block->empty()) continue;
            int32_t* slot = n.key == "on_startup" ? &onStartup_ : n.key == "on_conquest" ? &onConquest_ : n.key == "on_province_owner_change" ? &on_.ownerChange : n.key == "on_capital_moved" ? &on_.capitalMoved : nullptr;
            if (slot) *slot = compiler->compileBlock(n, std::string(n.key), f.get());
            slot = n.key == "on_annexed" ? &on_.annexed : n.key == "on_dependency_gained" ? &on_.dependencyGained : n.key == "on_dependency_lost" ? &on_.dependencyLost
                 : n.key == "on_new_monarch" ? &on_.newMonarch : nullptr;
            if (slot) reactions_.push_back({slot, &n, f.get()});
        }
        extra_.push_back(std::move(f));
    }
    census_ = compiler->eventIndex(CENSUS);
    if (census_ != NONE) compiler->compileEvent(census_);
    for (const auto& t : opt_.watch) opt_.run.watch.push_back(cell(t));
    for (const auto& t : opt_.show) opt_.run.show.push_back(cell(t));
    machine = std::make_unique<Machine>(program, world, *ops, sym, *compiler, opt_.run);
}

RunOptions::Watch Sim::cell(const std::string& text) {
    const size_t dot = text.find('.');
    const std::string key = dot == std::string::npos ? text : text.substr(dot + 1), who = dot == std::string::npos ? "" : text.substr(0, dot);
    RunOptions::Watch w{NONE, sym.varOfKey(key)};
    if (w.var == NONE) w.var = sym.vars.find(key);
    if (w.var == NONE) throw Fatal("no such key: " + key);
    if (!who.empty()) {
        w.ent = who[0] >= '0' && who[0] <= '9' ? std::atoi(who.c_str()) : world.tag(who);
        if (w.ent < 0 || w.ent >= world.entities()) throw Fatal("no such province or country: " + who);
    }
    return w;
}

void Sim::compileReachable() {
    compiler->compileAll();
}

void Sim::compileReactions(bool all) {
    for (Reaction& r : reactions_)
        if (*r.slot == NONE && (all || r.slot != &on_.newMonarch)) *r.slot = compiler->compileBlock(*r.node, std::string(r.node->key), r.file);
}

// `decision = X` in a history file: the decision's effect runs, its conditions are not asked (OTT: claim_the_sultanate_of_rum)
void Sim::historyDecisions() {
    if (world.initDecisions.empty()) return;
    for (const auto& rel : files.folder("decisions")) {
        auto f = pdx::parse(rel, files.read(rel), diags);
        bool used = false;
        for (const pdx::Node& group : f->root) if (group.block) for (const pdx::Node& d : *group.block)
            for (const auto& [e, name] : world.initDecisions) if (d.key == name)
                if (const pdx::Node* n = d.child("effect"); n && n->block) {
                    // its flags and modifiers count, its prestige is lost (OTT: 40; its legitimacy is 100 anyway)
                    const Fx prestige = world.c(e).prestige, legitimacy = world.c(e).legitimacy;
                    machine->runWhileLoading(compiler->compileBlock(*n, "decision " + name, f.get()), e);
                    world.c(e).prestige = prestige; world.c(e).legitimacy = legitimacy;
                    used = true;
                }
        if (used) extra_.push_back(std::move(f));
    }
}

// what the game does between "new game" and the popup (docs/recon/B-start-state.md, section 6)
void Sim::startup() {
    compileReactions(true);
    machine->applyHistory();
    machine->onAction = on_;
    historyDecisions();
    if (onConquest_ != NONE) for (const auto& [prov, before] : world.conquered) machine->run(onConquest_, prov, before, 0);
    if (onStartup_ == NONE) return;
    std::vector<Ent> order{aaa_};
    for (int32_t c = 1; c < world.nCountry; ++c) {
        const Ent e = world.nProv + c;
        if (e != aaa_ && (world.c(e).special || !world.c(e).owned.empty())) order.push_back(e);
    }
    // the game gives a country without a ruler in its history one, which counts as a new monarch (Vassal_Type and flags of 94 countries in POP_Init)
    if (on_.newMonarch != NONE) for (const Ent e : order) if (!world.c(e).special && world.c(e).ruler.rolled) machine->runWhileLoading(on_.newMonarch, e);
    for (const Ent e : order) machine->run(onStartup_, e, e, 0);
    machine->runDeferred([](const std::string&) { return false; });
}

void Sim::click(int32_t entry, uint32_t seed) {
    machine->run(entry, map_, map_, seed);
    machine->runDeferred([](const std::string&) { return false; });
}

void Sim::run() {
    if (onPhase) onPhase("startup");
    startup();
    ops->gameStarted();
    if (!opt_.state.empty()) loadState(opt_.state);
    if (!world.neighbors.empty()) (void)harbourOf(world, 1);                 // with the development of the first day
    const Id done = sym.varOfKey("iter");
    const int32_t before = opt_.state.empty() || done == NONE ? 0 : machine->var(aaa_, done) / 1000;      // `iters` counts from the first one of the game
    const Id iterMax = sym.varOfKey("iter_max"), iterVar = sym.varOfKey("iter");
    if (iterMax == NONE || iterVar == NONE) throw Fatal("keys iter and iter_max are missing");
    machine->setVar(aaa_, iterMax, opt_.iters * 1000);
    machine->setVar(map_, iterMax, opt_.iters * 1000);
    bool first = true;
    machine->hookEvent = census_;
    machine->onEvent = [&](int32_t) {
        ++iter_;
        if (onIteration) onIteration(iter_);
        machine->iteration = iter_ + 1;
        first = false;
    };
    if (onPhase) onPhase("iterate");
    machine->iteration = 1;
    click(runOption_, opt_.seed);
    if (popup_ != NONE) machine->run(popup_, map_, map_, 0);                                        // POP_StartUp.010 opens it again: iter of MAP
    if (iter_ + before != opt_.iters) diags.add(Level::Warn, "the simulation ran " + std::to_string(iter_ + before) + " iterations instead of " + std::to_string(opt_.iters));
    machine->hookEvent = NONE;
    if (opt_.finalise) {
        if (before == 0) ops->gameStarted();                 // the click with the setup ends: the game adds up its countries again
        if (onPhase) onPhase("finalise");
        click(finalOption_, opt_.seed);
    }
}

void Sim::finaliseAgain() {
    machine->runEvent(compiler->eventIndex(FINAL), map_, map_, opt_.seed);
    machine->runDeferred([](const std::string&) { return false; });
}

std::string Sim::when(int32_t iteration) const {
    return iteration < 1 ? "before the first iteration" : iteration > opt_.iters ? "in Finalise" : "in iteration " + std::to_string(iteration);
}

std::string Sim::definitionAt(const Site& at) const {
    if (at.file < 0) return "";
    const std::string& file = program.files[static_cast<size_t>(at.file)];
    const Def* d = nullptr;
    for (const auto& x : lib->defs()) if (x->line <= at.line && (!d || x->line > d->line) && x->file && x->file->path == file) d = x.get();
    if (d) return std::string(d->name);
    const Event* e = nullptr;
    for (const EventRec& r : program.events) if (r.ev && r.ev->line <= at.line && (!e || r.ev->line > e->line) && r.ev->file && r.ev->file->path == file) e = r.ev;
    return e ? "event " + std::string(e->id) : "";
}

std::vector<Ent> Sim::exportProvinces() const {
    std::vector<std::pair<std::string, Ent>> v;
    for (const std::string& f : files.folder("history/provinces")) {
        std::string n = f.substr(f.rfind('/') + 1);
        const Ent e = std::atoi(n.c_str());
        if (e <= 0 || e >= world.nProv || world.p(e).kind != Kind::Land) continue;
        for (char& c : n) if (c >= 'a' && c <= 'z') c = static_cast<char>(c - 32);
        v.emplace_back(std::move(n), e);
    }
    std::sort(v.begin(), v.end());
    std::vector<Ent> r;
    for (const auto& [n, e] : v) if (std::find(r.begin(), r.end(), e) == r.end()) r.push_back(e);
    return r;
}

std::vector<Ent> Sim::exportCountries() const {
    std::vector<std::pair<std::string, Ent>> v;
    for (const std::string& f : files.folder("history/countries")) {
        std::string n = f.substr(f.rfind('/') + 1);
        const Ent e = world.tag(n.substr(0, 3));
        if (e == NONE) continue;
        for (char& c : n) if (c >= 'a' && c <= 'z') c = static_cast<char>(c - 32);
        v.emplace_back(std::move(n), e);
    }
    std::sort(v.begin(), v.end());
    std::vector<Ent> r;
    for (const auto& [n, e] : v) if (std::find(r.begin(), r.end(), e) == r.end()) r.push_back(e);
    return r;
}

}  // namespace simlab
