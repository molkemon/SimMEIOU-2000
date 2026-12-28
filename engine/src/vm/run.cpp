#include "vm/run.hpp"

#include <algorithm>
#include <bit>
#include <iterator>

namespace simlab {

namespace {
constexpr int32_t MAX_FRAMES = 4096, MAX_CALLS = 8192;
constexpr size_t ARENA = size_t{1} << 20;
constexpr size_t MAX_FLAGS = 16384;
constexpr int32_t WHILE_LIMIT = 100000;

template <class T> T* zeroed(size_t n) {
    void* p = std::calloc(n, sizeof(T));             // untouched pages cost nothing
    if (!p) throw Fatal("out of memory");
    return static_cast<T*>(p);
}
}  // namespace

const char* opName(Op op) {
    static const char* const names[] = {
#define X(n) #n,
        SIMLAB_OPS(X)
#undef X
    };
    return names[static_cast<size_t>(op)];
}

Machine::Machine(Program& p, World& w, WorldOps& ops, Symbols& sym, Compiler& comp, RunOptions opt)
    : p_(p), w_(w), ops_(ops), sym_(sym), comp_(comp), opt_(std::move(opt)) {
    const auto n = static_cast<size_t>(w.entities());
    stride_ = (std::max(sym.keyToVar.size(), static_cast<size_t>(sym.vars.size())) + 1024 + 15) / 16 * 16 + 16;        // an odd number of cache lines apart
    vars_.reset(zeroed<Fx>(n * stride_));
    flagWords_ = n / 64 + 1;
    flags_.reset(zeroed<uint64_t>(MAX_FLAGS * flagWords_));
    modWords_ = (static_cast<size_t>(sym.modifiers.size()) + 1024) / 64 + 1;
    modBits_.reset(zeroed<uint64_t>(n * modWords_));
    mods_.resize(n);
    frames_.resize(MAX_FRAMES);
    loops_.resize(MAX_FRAMES);
    calls_.resize(MAX_CALLS);
    arena_.resize(ARENA);
    grow();
}
Machine::~Machine() = default;

void Machine::grow() {
    if (static_cast<size_t>(sym_.vars.size()) > stride_) throw Fatal("too many script variables");
    if (static_cast<size_t>(p_.flags.size()) > MAX_FLAGS) throw Fatal("too many flags");
    if (static_cast<size_t>(sym_.modifiers.size()) > modWords_ * 64) throw Fatal("too many modifiers");
    globals_.resize(std::max(globals_.size(), static_cast<size_t>(sym_.globalFlags.size())), 0);
    targets_.resize(static_cast<size_t>(sym_.targets.size()), NONE);
    globalTargets_.resize(static_cast<size_t>(sym_.targets.size()), NONE);
    series.resize(p_.series.size(), 0);
    if (profile) {
        hits.resize(p_.code.size(), 0);
        work.changed.resize(p_.code.size(), 0);
        for (size_t i = work.kinds.size(); i < p_.code.size(); ++i) work.kinds.push_back(Work::kind(p_.code[i], i ? &p_.code[i - 1] : nullptr));
    }
}

void Machine::setGlobalFlag(Id f, bool on) {
    if (static_cast<size_t>(f) >= globals_.size()) globals_.resize(static_cast<size_t>(f) + 1, 0);
    globals_[static_cast<size_t>(f)] = on;
}

void Machine::reset() {
    std::fill_n(vars_.get(), static_cast<size_t>(w_.entities()) * stride_, 0);
    for (int32_t f = 0; f < p_.flags.size(); ++f) std::fill_n(column(f), flagWords_, uint64_t{0});
    for (Ent e = 0; e < w_.entities(); ++e) while (!mods_[static_cast<size_t>(e)].empty()) remMod(e, mods_[static_cast<size_t>(e)].back().mod);
    std::fill(globals_.begin(), globals_.end(), static_cast<uint8_t>(0));
    std::fill(globalTargets_.begin(), globalTargets_.end(), NONE);
}

void Machine::setFlag(Ent e, const std::string& name) {
    const Id i = p_.flags.intern((w_.isProvince(e) ? "p:" : "c:") + name);
    if (static_cast<size_t>(i) >= MAX_FLAGS) throw Fatal("too many flags");
    column(i)[e >> 6] |= uint64_t{1} << (e & 63);
}

void Machine::putModifier(Ent e, const std::string& name, bool hidden, bool permanent) {
    const Id m = sym_.modifiers.intern(name);        // events that were not compiled yet may name it later
    if (static_cast<size_t>(m) >= modWords_ * 64) throw Fatal("too many modifiers");
    addMod(e, m, static_cast<uint16_t>((hidden ? 1 : 0) | (permanent ? 2 : 0) | (w_.isProvince(e) ? 0 : 4)));
}

void Machine::setGlobalTarget(const std::string& name, Ent e) {
    if (const Id t = sym_.targets.find(name); t != NONE && static_cast<size_t>(t) < globalTargets_.size()) globalTargets_[static_cast<size_t>(t)] = e;
}

void Machine::applyHistory() {
    for (const auto& v : w_.initVars) setVar(v.ent, v.var, v.value);
    for (const auto& f : w_.initFlags) {
        const bool prov = w_.isProvince(f.ent);
        const Id i = p_.flags.intern((prov ? "p:" : "c:") + (prov ? sym_.provinceFlags : sym_.countryFlags).name(f.flag));
        if (static_cast<size_t>(i) >= MAX_FLAGS) throw Fatal("too many flags");
        column(i)[f.ent >> 6] |= uint64_t{1} << (f.ent & 63);
    }
    grow();
    for (const auto& m : w_.initMods) addMod(m.ent, m.mod.mod, static_cast<uint16_t>((m.mod.hidden ? 1 : 0) | (m.mod.permanent ? 2 : 0) | (w_.isProvince(m.ent) ? 0 : 4)));
    for (const auto& [t, e] : w_.globalTargets) globalTargets_[static_cast<size_t>(t)] = e;
}

// ---------------------------------------------------------------------------------------------------- scopes and lists

void Machine::push(Ent e, int32_t prev, uint32_t base, uint32_t state, Ent root, Ent from) {
    if (fp_ + 1 >= MAX_FRAMES) throw Fatal("scopes are nested too deeply");
    Frame& f = frames_[static_cast<size_t>(++fp_)];
    f.ent = e;
    f.v = vars_.get() + static_cast<size_t>(e) * stride_;
    f.prev = prev < 0 ? fp_ : prev;
    f.base = base;
    f.state = state;
    f.root = root;
    f.from = from;
}

Ent Machine::resolve(ScopeRef r, const Frame& f) const {
    switch (r.kind) {
        case Ref::This: return f.ent;
        case Ref::Prev: return frames_[static_cast<size_t>(f.prev)].ent;
        case Ref::PrevPrev: return frames_[static_cast<size_t>(frames_[static_cast<size_t>(f.prev)].prev)].ent;
        case Ref::Root: return f.root;
        case Ref::From: return f.from;
        case Ref::Owner: return w_.isProvince(f.ent) ? w_.p(f.ent).owner : NONE;
        case Ref::Controller: return w_.isProvince(f.ent) ? w_.p(f.ent).controller : NONE;
        case Ref::Overlord: return w_.isProvince(f.ent) ? NONE : w_.c(f.ent).overlord;
        case Ref::Emperor: return w_.emperor;
        case Ref::Capital: return w_.isProvince(f.ent) ? NONE : w_.c(f.ent).capital;
        case Ref::SeaZone: return w_.isProvince(f.ent) ? w_.p(f.ent).seaZone : NONE;
        case Ref::Fixed: return r.arg;
        case Ref::Target: {
            const Ent e = targets_[static_cast<size_t>(r.arg)];
            return e != NONE ? e : globalTargets_[static_cast<size_t>(r.arg)];
        }
        case Ref::None: break;
    }
    return NONE;
}

void Machine::refreshLists() {
    if (provinces_.empty())
        for (Ent e = 1; e < w_.nProv; ++e)
            if (w_.p(e).onMap && (w_.p(e).kind == Kind::Land || w_.p(e).kind == Kind::Wasteland)) provinces_.push_back(e);
    if (provinceBits_.empty()) {
        provinceBits_.assign(flagWords_, 0);
        for (const Ent e : provinces_) provinceBits_[static_cast<size_t>(e) >> 6] |= uint64_t{1} << (e & 63);
    }
    if (listEpoch_ != w_.epoch) {
        listEpoch_ = w_.epoch;
        countries_.clear();
        for (int32_t c = 1; c < w_.nCountry; ++c)
            if (w_.country[static_cast<size_t>(c)].special || !w_.country[static_cast<size_t>(c)].owned.empty()) countries_.push_back(w_.nProv + c);
    }
}

int32_t Machine::scopedFlag(int32_t base, Ent who) {
    const auto [it, fresh] = scopedFlags_.emplace((static_cast<int64_t>(base) << 32) | static_cast<uint32_t>(who), 0);
    if (fresh) {
        it->second = p_.flags.intern(p_.flagBases[static_cast<size_t>(base)] + scopeName(who));
        if (static_cast<size_t>(p_.flags.size()) > MAX_FLAGS) throw Fatal("too many flags");
    }
    return it->second;
}

Ent Machine::scan(const uint64_t* a, const uint64_t* b, Ent from) const {
    size_t i = static_cast<size_t>(from) >> 6;
    if (i >= flagWords_) return NONE;
    uint64_t m = a[i] & b[i] & (~uint64_t{0} << (from & 63));
    while (!m) {
        if (++i >= flagWords_) return NONE;
        m = a[i] & b[i];
    }
    return static_cast<Ent>(i * 64) + std::countr_zero(m);
}

void Machine::fillSet(SetRec& s) {
    const Ent n = w_.entities();
    s.bits.assign(static_cast<size_t>(n) / 64 + 1, 0);
    for (Ent e = 0; e < n; ++e)
        if (evalSet(w_, ops_, s.expr, e)) s.bits[static_cast<size_t>(e) >> 6] |= uint64_t{1} << (e & 63);
    s.epoch = w_.epoch;
}

bool Machine::testSetSlow(SetRec& s, Ent e) {
    if (s.missEpoch != w_.epoch) { s.missEpoch = w_.epoch; s.misses = 0; }
    if (!s.isStatic && ++s.misses < 400) return evalSet(w_, ops_, s.expr, e);
    fillSet(s);
    return (s.bits[static_cast<size_t>(e) >> 6] >> (e & 63)) & 1;
}

void Machine::findList(List l, int32_t arg, const Frame& f, const Ent*& p, const Ent*& end) {
    p = end = nullptr;
    const bool prov = w_.isProvince(f.ent);
    auto use = [&](const EntList& v) { p = v.data(); end = p + v.size(); };
    auto room = [&](size_t n) { if (top_ + n > ARENA) throw Fatal("loops are nested too deeply"); };
    auto copy = [&](const EntList& v) {
        room(v.size());
        std::copy(v.begin(), v.end(), arena_.begin() + static_cast<std::ptrdiff_t>(top_));
        p = arena_.data() + top_;
        top_ += v.size();
        end = arena_.data() + top_;
    };
    auto add = [&](Ent e) { room(1); arena_[top_++] = e; };
    auto taken = [&](size_t from) { p = arena_.data() + from; end = arena_.data() + top_; };
    switch (l) {
        case List::Provinces: refreshLists(); use(provinces_); return;
        case List::Countries: refreshLists(); use(countries_); return;
        case List::KnownCountries: refreshLists(); copy(countries_); return;
        case List::Fixed: use(p_.lists[static_cast<size_t>(arg)]); return;
        case List::Owned: if (!prov) copy(w_.c(f.ent).owned); return;
        case List::Subjects: if (!prov) copy(w_.c(f.ent).subjects); return;
        case List::Allies: if (!prov) copy(w_.c(f.ent).allies); return;
        case List::SeaNeighbors: if (prov) use(w_.seaNeighbors[static_cast<size_t>(f.ent)]); return;
        case List::Area: if (prov && w_.p(f.ent).area != NONE) use(w_.areaProvinces[static_cast<size_t>(w_.p(f.ent).area)]); return;
        case List::Region: if (prov && w_.p(f.ent).region != NONE) use(w_.regionProvinces[static_cast<size_t>(w_.p(f.ent).region)]); return;
        case List::NodeProvinces: if (prov && w_.p(f.ent).tradeNode != NONE) use(w_.nodeProvinces[static_cast<size_t>(w_.p(f.ent).tradeNode)]); return;
        case List::Neighbors: {
            if (!prov) return;
            const size_t from = top_;
            for (const Ent e : w_.neighbors[static_cast<size_t>(f.ent)]) if (w_.p(e).owner != NONE) add(e);
            taken(from);
            return;
        }
        case List::NodeCountries: {
            if (!prov || w_.p(f.ent).tradeNode == NONE) return;
            const size_t from = top_;
            for (const Ent e : w_.nodeProvinces[static_cast<size_t>(w_.p(f.ent).tradeNode)]) {
                const Ent o = w_.p(e).owner;
                if (o == NONE || w_.c(o).special) continue;
                if (std::find(arena_.begin() + static_cast<std::ptrdiff_t>(from), arena_.begin() + static_cast<std::ptrdiff_t>(top_), o) == arena_.begin() + static_cast<std::ptrdiff_t>(top_)) add(o);
            }
            taken(from);
            return;
        }
        case List::NeighborCountries: {
            if (prov) return;
            const size_t from = top_;
            for (const Ent own : w_.c(f.ent).owned)
                for (const Ent e : w_.neighbors[static_cast<size_t>(own)]) {
                    const Ent o = w_.p(e).owner;
                    if (o == NONE || o == f.ent) continue;
                    if (std::find(arena_.begin() + static_cast<std::ptrdiff_t>(from), arena_.begin() + static_cast<std::ptrdiff_t>(top_), o) == arena_.begin() + static_cast<std::ptrdiff_t>(top_)) add(o);
                }
            taken(from);
            return;
        }
        case List::Set: return;
    }
}

void Machine::setLoop(int32_t set, bool recheck, const uint64_t*& mask, const Frame& f, const Ent*& p, const Ent*& end) {
    SetRec& s = p_.sets[static_cast<size_t>(set)];
    const Ent *q, *e;
    if (recheck) {
        findList(static_cast<List>(s.base & 0xff), s.base >> 8, f, q, e);
        const auto n = static_cast<size_t>(e - q);   // the base list itself may be rebuilt meanwhile
        if (top_ + n > ARENA) throw Fatal("loops are nested too deeply");
        std::copy(q, e, arena_.begin() + static_cast<std::ptrdiff_t>(top_));
        p = arena_.data() + top_;
        top_ += n;
        end = arena_.data() + top_;
        return;
    }
    if (s.listEpoch != w_.epoch) {
        findList(static_cast<List>(s.base & 0xff), s.base >> 8, f, q, e);
        fillSet(s);
        s.list.clear();
        for (; q != e; ++q) if ((s.bits[static_cast<size_t>(*q) >> 6] >> (*q & 63)) & 1) s.list.push_back(*q);
        s.listBits.clear();
        if (static_cast<List>(s.base & 0xff) == List::Provinces) {
            s.listBits.resize(flagWords_);
            for (size_t i = 0; i < flagWords_; ++i) s.listBits[i] = s.bits[i] & provinceBits_[i];
        }
        s.listEpoch = w_.epoch;
    }
    mask = s.listBits.empty() ? nullptr : s.listBits.data();
    p = s.list.data();
    end = p + s.list.size();
}

// ---------------------------------------------------------------------------------------------------- effects

void Machine::addMod(Ent e, Id m, uint16_t x) {
    if (w_.isProvince(e) == ((x & 4) != 0)) { ++stats.wrongScope; return; }
    uint64_t& word = modBits_[static_cast<size_t>(e) * modWords_ + static_cast<size_t>(m >> 6)];
    const uint64_t bit = uint64_t{1} << (m & 63);
    if (word & bit) return;                          // already there
    word |= bit;
    EntMod q;
    q.mod = m;
    q.hidden = x & 1;
    q.permanent = (x >> 1) & 1;
    mods_[static_cast<size_t>(e)].push_back(q);
    ops_.modifierAdded(e, m);
}

void Machine::remMod(Ent e, Id m) {
    uint64_t& word = modBits_[static_cast<size_t>(e) * modWords_ + static_cast<size_t>(m >> 6)];
    const uint64_t bit = uint64_t{1} << (m & 63);
    if (!(word & bit)) return;
    word &= ~bit;
    auto& l = mods_[static_cast<size_t>(e)];
    l.erase(std::find_if(l.begin(), l.end(), [&](const EntMod& q) { return q.mod == m; }));
    ops_.modifierRemoved(e, m);
}

void Machine::cede(Ent prov, Ent who) {
    const Ent old = w_.p(prov).owner;
    if (old == who) return;
    const Ent capital = old == NONE ? NONE : w_.c(old).capital;
    ops_.cedeProvince(prov, who);
    // modifiers that are not permanent end with the ownership; a country without provinces loses all of its own
    const auto drop = [&](Ent e, bool all) {
        const std::vector<EntMod> l = mods_[static_cast<size_t>(e)];
        for (const EntMod& m : l) if (all || !m.permanent) remMod(e, m.mod);
    };
    drop(prov, false);
    ops_.ceded(prov);
    if (onAction.ownerChange != NONE) runNested(onAction.ownerChange, prov, old);
    if (old == NONE) return;
    if (w_.c(old).owned.empty()) {
        drop(old, true);
        annexed(old, who);
    }
    if (w_.c(old).capital != capital && onAction.capitalMoved != NONE) runNested(onAction.capitalMoved, w_.c(old).capital, capital);
}

// The last province of `dead` went to `by`. MEIOU's on_annexed hands over most kinds of subjects itself; what it leaves (warlords) passes to the
// annexing country (SHU in POP_Init: communication over all of China, no flag POP_Init). Then the dead country stops being a subject, while
// its kind can still be asked for (Vassal_Type 14 of the 16 fallen warlords).
void Machine::annexed(Ent dead, Ent by) {
    if (onAction.annexed != NONE) runReaction(onAction.annexed, by, dead);
    for (const Ent s : std::vector<Ent>(w_.c(dead).subjects)) {
        const Id type = w_.c(s).subjectType;
        subject(s, w_.c(s).owned.empty() || s == by ? NONE : by, type);
    }
    if (w_.c(dead).overlord != NONE) subject(dead, NONE, NONE);
}

void Machine::subject(Ent who, Ent lord, Id type) {
    const Ent old = w_.c(who).overlord;
    if (old != NONE && old != lord) {
        if (onAction.dependencyLost != NONE) runReaction(onAction.dependencyLost, old, who);
        ops_.setOverlord(who, NONE, NONE);
    }
    if (lord == NONE || lord == who) return;
    ops_.setOverlord(who, lord, type);
    if (old != lord && onAction.dependencyGained != NONE) runReaction(onAction.dependencyGained, lord, who);
}

void Machine::effect(const EffectRec& e, const Frame& f) {
    const bool prov = w_.isProvince(f.ent);
    auto need = [&](bool province) { if (prov == province) return true; ++stats.wrongScope; return false; };
    switch (e.type) {
        case EffectRec::CedeProvince: {
            const Ent who = resolve(e.who, f);
            if (need(true) && who != NONE && !w_.isProvince(who)) cede(f.ent, who);
            return;
        }
        case EffectRec::SetCapital: if (need(false)) ops_.setCapital(f.ent, e.a); return;
        case EffectRec::AddReform: if (need(false)) ops_.addReform(f.ent, e.id); return;
        case EffectRec::AddInstitution: if (need(true)) ops_.addInstitution(f.ent, e.id, e.a); return;
        case EffectRec::AddFaction: if (need(false)) ops_.addFactionInfluence(f.ent, e.id, e.a); return;
        case EffectRec::SetBuilding: if (need(true)) ops_.setBuilding(f.ent, e.id, e.on); return;
        case EffectRec::DefineRuler:
            if (!need(false)) return;
            ops_.defineRuler(f.ent, e.a, e.b, e.c);
            if (onAction.newMonarch != NONE) runReaction(onAction.newMonarch, f.ent, f.ent);
            return;
        case EffectRec::ChangeGovernment: if (need(false)) ops_.changeGovernment(f.ent, e.id); return;
        case EffectRec::CreateSubject:
            if (const Ent who = resolve(e.who, f); need(false) && who != NONE && !w_.isProvince(who) && who != f.ent) subject(who, f.ent, e.id);
            return;
        case EffectRec::RemoveOpinion:
            if (const Ent who = resolve(e.who, f); need(false) && who != NONE && !w_.isProvince(who)) w_.removeOpinion(f.ent, who, e.id);
            return;
        case EffectRec::GrantIndependence: if (need(false)) subject(f.ent, NONE, NONE); return;
        case EffectRec::AddTradeMod: {
            const Ent who = resolve(e.who, f);
            if (need(true) && who != NONE) ops_.addTradeModifier(f.ent, who, e.a, e.id);
            return;
        }
        case EffectRec::ChangeGoods: if (need(true)) { w_.p(f.ent).tradeGood = e.id; ++w_.epoch; } return;
        case EffectRec::AddCardinal: if (need(true)) { w_.p(f.ent).cardinal = true; } return;
        case EffectRec::AddToTradeCompany:
            if (need(true) && resolve(e.who, f) == w_.p(f.ent).owner) { w_.p(f.ent).tradeCompany = true; ++w_.epoch; }
            return;
        case EffectRec::Ignore: return;
    }
}

Fx Machine::mulSlow(Fx a, Fx b) {
    const Fx r = fx::mul(a, b);
    if (r == FX_MAX || r == FX_MIN) ++stats.saturated; else ++stats.wrapped;
    return r;
}
Fx Machine::divSlow(Fx a, Fx b) {
    if (b == 0) ++stats.divZero;
    const int64_t t = static_cast<int64_t>(a) * 1000 / (b == 0 ? 1 : b);
    const Fx r = fx::div(a, b);
    if (t != r) { if (r == FX_MAX || r == FX_MIN) ++stats.saturated; else ++stats.wrapped; }
    return r;
}

// ---------------------------------------------------------------------------------------------------- tracing

std::string Machine::scopeName(Ent e) const {
    if (e == NONE) return "none";
    return w_.isProvince(e) ? std::to_string(e) : w_.c(e).tag;
}

void Machine::trace(int32_t text, bool in) {
    if (!in) --traceDepth_;
    if (traceOut) {
        std::string s(static_cast<size_t>(std::max(0, traceDepth_)) * 2, ' ');
        const Frame& f = frames_[static_cast<size_t>(fp_)];
        s += (in ? "> " : "< ") + comp_.library().strings.name(text) + " [" + scopeName(f.ent) + "]";
        for (const auto& q : opt_.show) {
            const Ent e = q.ent == NONE ? f.ent : q.ent;
            s += "  " + (q.ent == NONE ? "" : scopeName(e) + ".") + sym_.varName(q.var) + "=" + fx::str(var(e, q.var));
        }
        traceOut(s);
    }
    if (in) ++traceDepth_;
}

void Machine::checkWatch(int32_t pc) {
    if (watched_.size() != opt_.watch.size()) {
        watched_.clear();
        for (const auto& q : opt_.watch) watched_.push_back(var(q.ent, q.var));
    }
    for (size_t i = 0; i < watched_.size(); ++i) {
        const auto& q = opt_.watch[i];
        const Fx now = var(q.ent, q.var);
        if (now == watched_[i]) continue;
        if (traceOut) {
            std::string chain;
            for (int32_t c = cp_ - 1; c >= 0 && c > cp_ - 7; --c) {
                const int32_t ret = calls_[static_cast<size_t>(c)].ret;
                if (ret > 0) if (const FuncRec* fn = p_.funcAt(ret - 1)) chain += " < " + fn->name + ":" + std::to_string(p_.sites[static_cast<size_t>(ret - 1)].line);
            }
            traceOut(scopeName(q.ent) + "." + sym_.varName(q.var) + ": " + fx::str(watched_[i]) + " -> " + fx::str(now) + "  [" + scopeName(frames_[static_cast<size_t>(fp_)].ent) + "] at " + p_.siteText(lastPc_) + chain);
        }
        watched_[i] = now;
    }
    lastPc_ = pc;
}

// ---------------------------------------------------------------------------------------------------- the interpreter

void Machine::run(int32_t entry, Ent ent, Ent from, uint32_t seed, int32_t event) {
    grow();
    fp_ = lp_ = cp_ = 0;
    top_ = 0;
    whiles_.clear();
    push(ent, -1, seed, seed, ent, from);
    calls_[static_cast<size_t>(cp_++)] = {-1, -1};
    if (opt_.watch.empty() && !profile) { exec<false>(entry); return; }
    if (profile) open(NONE, entry, event);
    exec<true>(entry);
}

void Machine::runNested(int32_t entry, Ent ent, Ent from) {
    const int32_t fp = fp_, lp = lp_, cp = cp_;
    const size_t top = top_;
    push(ent, -1, 0, 0, ent, from);
    if (cp_ >= MAX_CALLS) throw Fatal("calls are nested too deeply");
    calls_[static_cast<size_t>(cp_++)] = {-1, -1};
    if (opt_.watch.empty() && !profile) { exec<false>(entry); fp_ = fp; lp_ = lp; cp_ = cp; top_ = top; return; }
    if (profile) open(NONE, entry, NONE);
    exec<true>(entry);
    fp_ = fp; lp_ = lp; cp_ = cp; top_ = top;
}

void Machine::runReaction(int32_t entry, Ent ent, Ent from) {
    grow();
    ++reaction_;
    runNested(entry, ent, from);
    --reaction_;
}

void Machine::runWhileLoading(int32_t entry, Ent ent) {
    loading_ = true;
    runReaction(entry, ent, ent);
    loading_ = false;
}

void Machine::runEvent(int32_t event, Ent ent, Ent from, uint32_t seed) {
    const int32_t entry = comp_.compileEvent(event);
    run(entry, ent, from, seed, event);
    if (!p_.events[static_cast<size_t>(event)].options.empty()) deferred_.push_back({event, ent, ent, from, seed, false});
}

void Machine::runDeferred(const std::function<bool(const std::string&)>& skip) {
    while (!deferred_.empty()) {
        std::vector<Deferred> now;
        now.swap(deferred_);
        for (const Deferred& d : now)
            if (!skip(p_.events[static_cast<size_t>(d.event)].id)) answer(d);
    }
}

// The AI answers with the option of the largest weight. The game draws among them, with dice of its own; in the script of the start all but one weight
// is 0 or tiny (flavor_spa.8001 of CAS, PTM_Politics.005 of YUA: the same answer in nine versions of POP_Init).
void Machine::answer(const Deferred& d) {
    const auto go = [&](int32_t entry) {
        if (entry == NONE) return;
        reaction_ += d.reaction;
        if (d.reaction) runNested(entry, d.ent, d.from); else run(entry, d.ent, d.from, d.base);
        reaction_ -= d.reaction;
    };
    const auto event = static_cast<size_t>(d.event);
    size_t pick = 0;
    if (p_.events[event].weigh != NONE) {
        ++reaction_;                                 // conditions the engine does not know (is_rival) count as no
        go(p_.events[event].weigh);
        --reaction_;
        Fx best = -1000;
        for (size_t i = 0; i < p_.events[event].weights.size(); ++i) {
            Fx& w = vars_[index(d.ent, p_.events[event].weights[i])];
            if (w > best) { best = w; pick = i; }
            w = 0;
        }
        if (best < 0) pick = p_.events[event].weights.size();                // no option is open
    }
    const std::vector<int32_t> options = p_.events[event].options;           // running them can compile more events
    const auto n = static_cast<size_t>(p_.events[event].choices);
    if (n > 0 && pick < n) go(options[pick]);
    for (size_t i = n; i < options.size(); ++i) go(options[i]);
}

#if (defined(__GNUC__) || defined(__clang__)) && !defined(SIMLAB_SWITCH)          // SIMLAB_SWITCH: test the portable form
#define SIMLAB_GOTO 1
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wpedantic"
#else
#define SIMLAB_GOTO 0
#endif

template <bool Slow> void Machine::exec(int32_t start) {
    const Ins* code = p_.code.data();
    const Ins* pc = code + start;
    Frame* f = &frames_[static_cast<size_t>(fp_)];
    Fx* v = f->v;
    Fx acc = 0;
#define FRAME() (f = &frames_[static_cast<size_t>(fp_)], v = f->v)

#if SIMLAB_GOTO
    static const void* const labels[] = {
#define X(n) &&L_##n,
        SIMLAB_OPS(X)
#undef X
    };
#define DISPATCH()                                                                                                 \
    do {                                                                                                           \
        if constexpr (Slow) { ++stats.instructions; if (profile) count(static_cast<int32_t>(pc - code)); if (!opt_.watch.empty()) checkWatch(static_cast<int32_t>(pc - code)); } \
        goto *labels[static_cast<size_t>(pc->op)];                                                                 \
    } while (0)
#define CASE(n) L_##n
#define NEXT() do { ++pc; DISPATCH(); } while (0)
#define JUMP() do { pc += pc->c; DISPATCH(); } while (0)
    DISPATCH();
#else
#define CASE(n) case Op::n
#define DISPATCH() goto again
#define NEXT() do { ++pc; goto again; } while (0)
#define JUMP() do { pc += pc->c; goto again; } while (0)
again:
    {
        if constexpr (Slow) { ++stats.instructions; if (profile) count(static_cast<int32_t>(pc - code)); if (!opt_.watch.empty()) checkWatch(static_cast<int32_t>(pc - code)); }
        switch (pc->op) {
#endif
#define COND(test) do { if (test) JUMP(); NEXT(); } while (0)

    CASE(Nop): NEXT();
    CASE(Jmp): JUMP();
    CASE(Call):
        if (cp_ >= MAX_CALLS) throw Fatal("calls are nested too deeply");
        calls_[static_cast<size_t>(cp_++)] = {static_cast<int32_t>(pc - code) + 1, -1};
        if constexpr (Slow) if (profile) open(static_cast<int32_t>(pc - code), pc->a, NONE);
        pc = code + pc->a;
        DISPATCH();
    CASE(Ret): {
        const CallRec r = calls_[static_cast<size_t>(--cp_)];
        if (r.event >= 0) {
            const EventRec& ev = p_.events[static_cast<size_t>(r.event)];
            if (pc->a != 2 && !ev.options.empty())   // 2 = the trigger failed
                deferred_.push_back({r.event, f->ent, f->root, f->from, f->base, reaction_ > 0});
            if (r.event == hookEvent && onEvent) onEvent(r.event);
            --fp_;
            FRAME();
        }
        if constexpr (Slow) if (profile) close();
        if (r.ret < 0) return;
        pc = code + r.ret;
        DISPATCH();
    }
    CASE(Halt): return;

    CASE(SetI): v[pc->a] = pc->b; NEXT();
    CASE(SetK): v[pc->a] = v[pc->b]; NEXT();
    CASE(SetA): v[pc->a] = acc; NEXT();
    CASE(AddI): v[pc->a] = fx::add(v[pc->a], pc->b); NEXT();
    CASE(AddK): v[pc->a] = fx::add(v[pc->a], v[pc->b]); NEXT();
    CASE(AddA): v[pc->a] = fx::add(v[pc->a], acc); NEXT();
    CASE(SubI): v[pc->a] = fx::sub(v[pc->a], pc->b); NEXT();
    CASE(SubK): v[pc->a] = fx::sub(v[pc->a], v[pc->b]); NEXT();
    CASE(SubA): v[pc->a] = fx::sub(v[pc->a], acc); NEXT();
#define MUL(rhs)                                                                                                   \
    do {                                                                                                           \
        const Fx x_ = v[pc->a], y_ = (rhs);                                                                        \
        const int64_t r_ = static_cast<int64_t>(x_) * y_ / 1000;                                                   \
        v[pc->a] = r_ == static_cast<int32_t>(r_) ? static_cast<Fx>(r_) : mulSlow(x_, y_);                         \
    } while (0)
#define DIV(rhs)                                                                                                   \
    do {                                                                                                           \
        const Fx x_ = v[pc->a], y_ = (rhs);                                                                        \
        if (y_ >= 1000 || y_ <= -1000) v[pc->a] = static_cast<Fx>(static_cast<int64_t>(x_) * 1000 / y_);           \
        else v[pc->a] = divSlow(x_, y_);                                                                           \
    } while (0)
    CASE(MulI): MUL(pc->b); NEXT();
    CASE(MulK): MUL(v[pc->b]); NEXT();
    CASE(MulA): MUL(acc); NEXT();
    CASE(DivI): DIV(pc->b); NEXT();
    CASE(DivK): DIV(v[pc->b]); NEXT();
    CASE(DivA): DIV(acc); NEXT();
    CASE(Sqrt): v[pc->a] = fx::sqrt(v[pc->a]); NEXT();

    CASE(LdVar): {
        const Ent e = resolve(p_.refs[static_cast<size_t>(pc->b)], *f);
        acc = e == NONE ? 0 : vars_[index(e, pc->a)];
        NEXT();
    }
    CASE(LdVal): acc = ops_.value(pc->a, f->ent); NEXT();
    CASE(LdValOf): {
        const Ent e = resolve(p_.refs[static_cast<size_t>(pc->b)], *f);
        if (e == NONE) JUMP();                       // over the assignment: the variable keeps its value
        acc = ops_.value(pc->a, e);
        NEXT();
    }
    CASE(LdOpinion): {
        const Ent e = resolve(p_.refs[static_cast<size_t>(pc->a)], *f);
        if (e == NONE) JUMP();
        acc = w_.opinion(f->ent, e);
        NEXT();
    }

    CASE(JGeI): COND(v[pc->a] >= pc->b);
    CASE(JLtI): COND(v[pc->a] < pc->b);
    CASE(JEqI): COND(v[pc->a] == pc->b);
    CASE(JNeI): COND(v[pc->a] != pc->b);
    CASE(JGeK): COND(v[pc->a] >= v[pc->b]);
    CASE(JLtK): COND(v[pc->a] < v[pc->b]);
    CASE(JEqK): COND(v[pc->a] == v[pc->b]);
    CASE(JNeK): COND(v[pc->a] != v[pc->b]);
    CASE(JGeA): COND(v[pc->a] >= acc);
    CASE(JLtA): COND(v[pc->a] < acc);
    CASE(JEqA): COND(v[pc->a] == acc);
    CASE(JNeA): COND(v[pc->a] != acc);
    CASE(JFlag): COND((column(pc->a)[f->ent >> 6] >> (f->ent & 63)) & 1);
    CASE(JNFlag): COND(!((column(pc->a)[f->ent >> 6] >> (f->ent & 63)) & 1));
    CASE(JFlagOf): CASE(JNFlagOf): {
        const Ent e = resolve(p_.refs[static_cast<size_t>(pc->b)], *f);
        bool on = false;
        if (e != NONE) on = flag(f->ent, scopedFlag(pc->a, e));
        COND(on == (pc->op == Op::JFlagOf));
    }
    CASE(JGlob): COND(globals_[static_cast<size_t>(pc->a)]);
    CASE(JNGlob): COND(!globals_[static_cast<size_t>(pc->a)]);
    CASE(JMod): COND((modBits_[static_cast<size_t>(f->ent) * modWords_ + static_cast<size_t>(pc->a >> 6)] >> (pc->a & 63)) & 1);
    CASE(JNMod): COND(!((modBits_[static_cast<size_t>(f->ent) * modWords_ + static_cast<size_t>(pc->a >> 6)] >> (pc->a & 63)) & 1));
    CASE(JSet): COND(testSet(pc->a, f->ent));
    CASE(JNSet): COND(!testSet(pc->a, f->ent));
    CASE(JTrig): COND(testTrig(p_.trigs[static_cast<size_t>(pc->a)], *f));
    CASE(JNTrig): COND(!testTrig(p_.trigs[static_cast<size_t>(pc->a)], *f));
    CASE(JEnt): COND(f->ent == pc->b);
    CASE(JNEnt): COND(f->ent != pc->b);
    CASE(JValGe): COND(ops_.value(pc->a, f->ent) >= pc->b);
    CASE(JValLt): COND(ops_.value(pc->a, f->ent) < pc->b);

    CASE(SetFlag): column(pc->a)[f->ent >> 6] |= uint64_t{1} << (f->ent & 63); NEXT();
    CASE(ClrFlag): column(pc->a)[f->ent >> 6] &= ~(uint64_t{1} << (f->ent & 63)); NEXT();
    CASE(SetFlagOf): CASE(ClrFlagOf): {
        const Ent e = resolve(p_.refs[static_cast<size_t>(pc->b)], *f);
        if (e != NONE) {
            const int32_t i = scopedFlag(pc->a, e);
            const uint64_t bit = uint64_t{1} << (f->ent & 63);
            if (pc->op == Op::SetFlagOf) column(i)[f->ent >> 6] |= bit; else column(i)[f->ent >> 6] &= ~bit;
        }
        NEXT();
    }
    CASE(SetGlob): globals_[static_cast<size_t>(pc->a)] = 1; NEXT();
    CASE(ClrGlob): globals_[static_cast<size_t>(pc->a)] = 0; NEXT();
    CASE(AddMod): CASE(RemMod): {
        const size_t n = Slow ? mods_[static_cast<size_t>(f->ent)].size() : 0;
        if (pc->op == Op::AddMod) addMod(f->ent, pc->a, pc->x); else remMod(f->ent, pc->a);
        if constexpr (Slow) if (profile && n != mods_[static_cast<size_t>(f->ent)].size()) { ++work.changed[static_cast<size_t>(pc - code)]; ++work.total[Work::Modifier]; --work.total[Work::Idle]; }
        NEXT();
    }
    CASE(SaveTarget): targets_[static_cast<size_t>(pc->a)] = f->ent; NEXT();
    CASE(SaveGlobalTarget): globalTargets_[static_cast<size_t>(pc->a)] = f->ent; NEXT();

    CASE(Enter): {
        ScopeRef r;
        r.kind = static_cast<Ref>(pc->x);
        r.arg = pc->a;
        const Ent e = resolve(r, *f);
        if (e == NONE) JUMP();
        push(e, fp_, f->base, f->base, f->root, f->from);
        FRAME();
        NEXT();
    }
    CASE(Leave): --fp_; FRAME(); NEXT();

    CASE(Loop): {
        const size_t top = top_;
        const Ent *p, *end;
        const uint64_t* mask = nullptr;
        const uint64_t* const only = pc->b >> 1 ? column((pc->b >> 1) - 1) : nullptr;                 // a flag every visited member must have
        int32_t recheck = -1;
        const auto kind = static_cast<List>(pc->x);
        if (kind == List::Set) {
            setLoop(pc->a, (pc->b & 1) != 0, mask, *f, p, end);
            if (pc->b & 1) recheck = pc->a;
        } else {
            findList(kind, pc->a, *f, p, end);
            if (kind == List::Provinces) mask = provinceBits_.data();
        }
        Ent first = NONE;
        if (only && mask && recheck < 0) {
            first = scan(mask, only, 0);
            p = end = nullptr;
        } else {
            mask = nullptr;
            const auto skip = [&](Ent e) { return (only && !((only[e >> 6] >> (e & 63)) & 1)) || (recheck >= 0 && !testSet(recheck, e)); };
            while (p != end && skip(*p)) ++p;
            if (p != end) first = *p;
        }
        if (first == NONE) { top_ = top; collBegin_ = collEnd_ = nullptr; JUMP(); }
        if (lp_ >= MAX_FRAMES) throw Fatal("loops are nested too deeply");
        loops_[static_cast<size_t>(lp_++)] = {p, end, recheck, top, only, mask, nullptr, nullptr};
        push(first, fp_, f->base, f->base, f->root, f->from);
        FRAME();
        NEXT();
    }
    CASE(Next): {
        LoopRec& l = loops_[static_cast<size_t>(lp_ - 1)];
        Ent e = NONE;
        if (l.mask) e = scan(l.mask, l.flag, f->ent + 1);
        else {
            ++l.p;
            if (l.flag) while (l.p != l.end && !((l.flag[*l.p >> 6] >> (*l.p & 63)) & 1)) ++l.p;
            if (l.recheck >= 0) while (l.p != l.end && ((l.flag && !((l.flag[*l.p >> 6] >> (*l.p & 63)) & 1)) || !testSet(l.recheck, *l.p))) ++l.p;
            if (l.p != l.end) e = *l.p;
        }
        if (e != NONE) {
            f->ent = e;
            f->v = v = vars_.get() + static_cast<size_t>(e) * stride_;
            JUMP();
        }
        collBegin_ = l.coll;
        collEnd_ = l.collEnd;
        top_ = l.top;
        --lp_;
        --fp_;
        FRAME();
        NEXT();
    }
    CASE(EndLoop): top_ = loops_[static_cast<size_t>(--lp_)].top; --fp_; FRAME(); NEXT();
    CASE(Collect): {
        // behind the list that is being walked; loops inside the limit are finished by now
        if (top_ >= ARENA) throw Fatal("loops are nested too deeply");
        LoopRec& l = loops_[static_cast<size_t>(lp_ - 1)];
        if (!l.coll) l.coll = arena_.data() + top_;
        arena_[top_++] = f->ent;
        l.collEnd = arena_.data() + top_;
        NEXT();
    }
    CASE(LoopCollected): {
        if (collBegin_ == collEnd_) JUMP();
        const size_t top = top_;
        top_ = static_cast<size_t>(collEnd_ - arena_.data());
        loops_[static_cast<size_t>(lp_++)] = {collBegin_, collEnd_, -1, top, nullptr, nullptr, nullptr, nullptr};
        push(*collBegin_, fp_, f->base, f->base, f->root, f->from);
        FRAME();
        NEXT();
    }
    CASE(PickCollected): {
        if (collBegin_ == collEnd_) JUMP();
        ++stats.draws;
        const auto n = static_cast<uint32_t>(collEnd_ - collBegin_);
        const Ent* p = collBegin_ + fx::draw(f->state) % n;
        const size_t top = top_;
        top_ = static_cast<size_t>(collEnd_ - arena_.data());
        loops_[static_cast<size_t>(lp_++)] = {p, p + 1, -1, top, nullptr, nullptr, nullptr, nullptr};
        push(*p, fp_, f->base, f->base, f->root, f->from);
        FRAME();
        NEXT();
    }

    CASE(WhileBegin): whiles_.push_back(0); NEXT();
    CASE(WhileTest):
        if (++whiles_.back() > WHILE_LIMIT) { longLoop(static_cast<int32_t>(pc - code)); JUMP(); }
        NEXT();
    CASE(WhileEnd): whiles_.pop_back(); NEXT();
    CASE(Random):
        ++stats.draws;
        COND(!(fx::draw(f->state) % 100 < static_cast<uint32_t>(pc->a)));
    CASE(RandomList): {
        const RandomListRec& r = p_.randoms[static_cast<size_t>(pc->a)];
        if (r.total <= 0) JUMP();
        ++stats.draws;
        auto d = static_cast<int32_t>(fx::draw(f->state) % static_cast<uint32_t>(r.total));
        size_t i = 0;
        while (d >= r.weights[i]) d -= r.weights[i++];
        pc += r.jumps[i];
        DISPATCH();
    }

    CASE(Event): {
        if (w_.isProvince(f->ent) != (pc->x == 1)) { ++stats.wrongScope; NEXT(); }
        if (loading_) NEXT();
        EventRec& r = p_.events[static_cast<size_t>(pc->a)];
        const uint32_t seed = fx::draw(f->state);
        const int32_t index = pc->a;
        int32_t entry = r.entry;
        if (entry < 0) {
            const auto here = pc - code;
            entry = comp_.compileEvent(index);
            grow();
            code = p_.code.data();
            pc = code + here;
        }
        if (cp_ >= MAX_CALLS) throw Fatal("events call each other without end");
        calls_[static_cast<size_t>(cp_++)] = {static_cast<int32_t>(pc - code) + 1, index};
        push(f->ent, -1, seed, seed, f->ent, f->root);
        FRAME();
        if constexpr (Slow) if (profile) open(static_cast<int32_t>(pc - code), entry, index);
        pc = code + entry;
        DISPATCH();
    }
    CASE(Apply): ops_.apply(pc->a, f->ent, pc->b); NEXT();
    CASE(Effect): {
        const auto here = pc - code;                 // an effect can run script of its own, which may compile more
        const Work::Sum before = Slow ? work.total : Work::Sum{};
        effect(p_.effects[static_cast<size_t>(pc->a)], *f);
        if constexpr (Slow) if (profile && work.total != before) for (size_t i = 0; i < before.size(); ++i) work.inside[static_cast<int32_t>(here)][i] += work.total[i] - before[i];
        code = p_.code.data();
        pc = code + here;
        NEXT();
    }
    CASE(Log): {
        const LogRec& l = p_.logs[static_cast<size_t>(pc->a)];
        if (l.series >= 0) series[static_cast<size_t>(l.series)] = l.ent == NONE ? v[l.var] : vars_[static_cast<size_t>(l.ent) * stride_ + static_cast<size_t>(l.var)];
        NEXT();
    }
    CASE(Unsupported): {
        ++stats.unsupported;
        const UnsupportedRec& u = p_.unsupported[static_cast<size_t>(pc->a)];
        if (reaction_ > 0) {
            const auto it = std::find_if(skipped.begin(), skipped.end(), [&](const auto& k) { return k.first == pc->a; });
            if (it == skipped.end()) skipped.emplace_back(pc->a, 1); else ++it->second;
        } else if (!opt_.lenient)
            throw Fatal("statement the engine does not support: " + u.what + " in " + u.where + " (" + p_.siteText(static_cast<int32_t>(pc - code)) + "), scope " + scopeName(f->ent));
        NEXT();
    }
    CASE(TraceIn): trace(pc->a, true); NEXT();
    CASE(TraceOut): trace(pc->a, false); NEXT();
    CASE(SetRun): {
        const auto* r = p_.runs.data() + pc->a;
        for (int32_t i = 0; i < pc->b; ++i) v[r[i].first] = r[i].second;
        NEXT();
    }
    CASE(SetZeroRun): std::fill_n(v + pc->a, pc->b, 0); NEXT();
#if !SIMLAB_GOTO
            case Op::Count: throw Fatal("internal: bad instruction");
        }
    }
#endif
}
#if SIMLAB_GOTO
#pragma GCC diagnostic pop
#endif

// ---- profiling

const char* Work::name(int kind) {
    static const char* const names[] = {"arith", "check", "scope", "modifier", "idle", "flag", "export", "event", "other"};
    return names[kind];
}

Work::Kind Work::kind(const Ins& i, const Ins* before) {
    if (i.op >= Op::SetI && i.op <= Op::Sqrt)        // the A form behind a figure belongs to the export
        return before && (before->op == Op::LdVal || before->op == Op::LdValOf || before->op == Op::LdOpinion) ? None : Arith;
    if (i.op >= Op::JGeI && i.op <= Op::JValLt) return Check;
    switch (i.op) {
        case Op::LdVal: case Op::LdValOf: case Op::LdOpinion: return Export;
        case Op::SetFlag: case Op::ClrFlag: case Op::SetFlagOf: case Op::ClrFlagOf: case Op::SetGlob: case Op::ClrGlob: case Op::SaveTarget: case Op::SaveGlobalTarget: return Flag;
        case Op::Enter: case Op::Loop: case Op::Next: case Op::LoopCollected: case Op::PickCollected: return Scope;
        case Op::Event: return Fire;
        case Op::AddMod: case Op::RemMod: return Idle;
        case Op::Random: case Op::RandomList: case Op::WhileTest: case Op::Apply: case Op::Effect: case Op::Log: return Other;
        default: return None;
    }
}

void Machine::count(int32_t pc) {
    ++hits[static_cast<size_t>(pc)];
    if (const uint8_t k = work.kinds[static_cast<size_t>(pc)]; k != Work::None) ++work.total[k];
}

void Machine::open(int32_t site, int32_t entry, int32_t event) {
    int32_t place = p_.sites[static_cast<size_t>(entry)].in;
    while (p_.places[static_cast<size_t>(place)].up >= 0) place = p_.places[static_cast<size_t>(place)].up;
    if (event != NONE && work.onEvent) {
        int32_t by = NONE;
        for (auto o = work.open.rbegin(); o != work.open.rend() && by == NONE; ++o) by = o->event;
        work.onEvent(event, by, true);
    }
    ++work.depth[p_.places[static_cast<size_t>(place)].def];
    ++work.funcs[place].entered;
    work.open.push_back({site, place, event, work.total});
}

void Machine::close() {
    const Work::Open o = work.open.back();
    work.open.pop_back();
    Work::Func& f = work.funcs[o.place];
    const bool outer = --work.depth[p_.places[static_cast<size_t>(o.place)].def] == 0;
    Work::Sum* in = o.site == NONE ? nullptr : &work.inside[o.site];
    for (size_t i = 0; i < Work::KINDS; ++i) {
        const uint64_t n = work.total[i] - o.before[i];
        if (outer) f.all[i] += n;
        if (in) (*in)[i] += n;
    }
    if (o.event != NONE && work.onEvent) {
        int32_t by = NONE;
        for (auto p = work.open.rbegin(); p != work.open.rend() && by == NONE; ++p) by = p->event;
        work.onEvent(o.event, by, false);
    }
}

void Machine::longLoop(int32_t pc) {
    ++stats.longWhile;
    const auto it = std::find_if(longLoops.begin(), longLoops.end(), [&](const LongLoop& l) { return l.pc == pc; });
    if (it != longLoops.end()) { ++it->count; return; }
    longLoops.push_back({pc, iteration, 1});
    if (onLongLoop) onLongLoop(longLoops.back());
}

// ---------------------------------------------------------------------------------------------------- Program helpers

const FuncRec* Program::funcAt(int32_t pc) const {
    auto it = std::upper_bound(funcs.begin(), funcs.end(), pc, [](int32_t p, const FuncRec& f) { return p < f.entry; });
    return it == funcs.begin() ? nullptr : &*std::prev(it);
}

std::string Program::siteText(int32_t pc) const {
    const Site s = sites[static_cast<size_t>(pc)];
    const FuncRec* f = funcAt(pc);
    return (s.file >= 0 ? files[static_cast<size_t>(s.file)] : std::string("?")) + ":" + std::to_string(s.line) + (f ? " in " + f->name : "");
}

std::string Program::disassemble(int32_t from, int32_t to, const Symbols& sym) const {
    std::string r;
    for (int32_t i = from; i < to; ++i) {
        const Ins& n = code[static_cast<size_t>(i)];
        r += std::to_string(i) + "\t" + opName(n.op) + "\t";
        const auto name = [&](int32_t v) { return sym.varName(v); };
        if (n.op >= Op::SetI && n.op <= Op::Sqrt) {
            r += name(n.a);
            const int k = (static_cast<int>(n.op) - static_cast<int>(Op::SetI)) % 3;
            if (n.op != Op::Sqrt) r += k == 0 ? " " + fx::str(n.b) : k == 1 ? " " + name(n.b) : "";
        } else if (n.op >= Op::JGeI && n.op <= Op::JNeA) {
            r += name(n.a) + (n.op <= Op::JNeI ? " " + fx::str(n.b) : n.op <= Op::JNeK ? " " + name(n.b) : "");
        } else r += std::to_string(n.a) + " " + std::to_string(n.b) + " x" + std::to_string(n.x);
        if (n.c) r += " ->" + std::to_string(i + n.c);
        r += "\t" + siteText(i) + "\n";
    }
    return r;
}

}  // namespace simlab
