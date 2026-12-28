#include "vm/compile.hpp"
#include "vm/run.hpp"

#include <algorithm>
#include <array>
#include <utility>

namespace simlab {

namespace {

std::string_view unquote(std::string_view s) { return s.size() >= 2 && s.front() == '"' && s.back() == '"' ? s.substr(1, s.size() - 2) : s; }
bool isInt(std::string_view s) {
    if (!s.empty() && s[0] == '-') s.remove_prefix(1);
    return !s.empty() && s.size() < 10 && std::all_of(s.begin(), s.end(), [](char c) { return c >= '0' && c <= '9'; });
}
int toInt(std::string_view s) { Fx v = 0; fx::parse(s, v); return v / 1000; }

// Effects without a reader in the simulation: names, tooltips, units and relations nothing looks at (recon A 2, C 6)
constexpr std::array IGNORED = {
    std::string_view("custom_tooltip"), std::string_view("tooltip"), std::string_view("set_saved_name"), std::string_view("clear_saved_name"),
    std::string_view("override_country_name"), std::string_view("add_yearly_sailors"), std::string_view("remove_historical_rival"),
    std::string_view("add_historical_rival"), std::string_view("add_rival"), std::string_view("reverse_add_opinion"), std::string_view("add_opinion"), std::string_view("infantry"),
    std::string_view("cavalry"), std::string_view("artillery"),
    std::string_view("hide_ambient_object"), std::string_view("show_ambient_object"), std::string_view("swap_non_generic_missions"),
    std::string_view("change_country_color"), std::string_view("restore_country_color"),
    std::string_view("add_estate_loyalty"), std::string_view("change_estate_land_share"),      // the estate window as a display of keys
    std::string_view("add_province_triggered_modifier"), std::string_view("remove_province_triggered_modifier"),      // their effects wait for a siege or a peace
    std::string_view("random_events"),               // of on_actions: the game picks one with its own dice; popups for the player
};
constexpr int INLINE_LIMIT = 12;
constexpr int MAX_DEPTH = 400;                       // nesting of blocks and calls in the source
constexpr size_t MAX_CODE = size_t{96} << 20;        // instructions

}  // namespace

Compiler::Compiler(Library& lib, Symbols& sym, World& w, WorldOps& ops, Program& p, Diags& d, CompileOptions o)
    : lib_(lib), sym_(sym), w_(w), ops_(ops), p_(p), d_(d), opt_(std::move(o)) {}

// ---------------------------------------------------------------------------------------------------- writing code

int32_t Compiler::emit(Op op, Site s, int32_t a, int32_t b, int32_t c, uint16_t x) {
    if (o_->fixedSite) s = *o_->fixedSite;
    if (s.in < 0) s.in = in_;
    Ins i;
    i.op = op; i.x = x; i.a = a; i.b = b; i.c = c;
    o_->code.push_back(i);
    o_->sites.push_back(s);
    return at() - 1;
}

int32_t Compiler::finish(Out& o) {
    if (p_.code.size() + o.code.size() > MAX_CODE) throw Fatal("the expanded script is too large");
    const auto entry = static_cast<int32_t>(p_.code.size());
    p_.code.insert(p_.code.end(), o.code.begin(), o.code.end());
    p_.sites.insert(p_.sites.end(), o.sites.begin(), o.sites.end());
    return entry;
}

void Compiler::record(int32_t entry, std::string name, std::string args) {
    p_.funcs.push_back({std::move(name), std::move(args), entry, static_cast<int32_t>(p_.code.size()) - entry});
}

int32_t Compiler::fileId(const pdx::File* f) {
    auto [it, fresh] = fileIds_.emplace(f, static_cast<int32_t>(p_.files.size()));
    if (fresh) p_.files.push_back(f->path);
    return it->second;
}

Site Compiler::site(const Stm& s) {
    if (s.def) return {fileId(s.def->file), s.n->line, in_};
    return {o_ ? o_->sites.empty() ? -1 : o_->sites[0].file : -1, s.n->line, in_};
}

int32_t Compiler::place(std::string_view def, bool function) {
    if (!opt_.profile) return -1;
    if (def.substr(0, 6) == "event:") def = def.substr(0, def.find(':', 6));     // options and `after` belong to their event
    const int32_t up = function ? -1 : in_;
    const auto [it, fresh] = placeIds_.emplace(std::to_string(up) + " " + std::string(def), static_cast<int32_t>(p_.places.size()));
    if (fresh) {
        auto n = static_cast<int32_t>(std::find(p_.placeNames.begin(), p_.placeNames.end(), def) - p_.placeNames.begin());
        if (n == static_cast<int32_t>(p_.placeNames.size())) p_.placeNames.emplace_back(def);
        p_.places.push_back({n, up});
    }
    return it->second;
}

// statements of a call that is pasted into the statements around it
void Compiler::pasted(const Def& d, const Stm& call, Stms& in) {
    if (!opt_.profile || in.empty()) return;
    const Inside inside(in_, call.in >= 0 ? call.in : level_);
    const int32_t at = place(d.name, false);
    for (Stm& s : in) s.in = at;
    in[0].first = true;
}

// ---------------------------------------------------------------------------------------------------- source statements

void Compiler::collect(const pdx::Block& b, const Env& env, const Def* def, Stms& out) {
    for (const pdx::Node& n : b) {
        if (n.op == '[') {
            if (Library::has(env, n.key, lib_.strings)) collect(*n.block, env, def, out);
            continue;
        }
        out.push_back({&n, &env, n.key.empty() ? std::string_view{} : lib_.subst(n.key, env), n.block ? std::string_view{} : lib_.subst(n.text, env), def});
    }
}

const pdx::Block* Compiler::blockOf(const Stm& s, const Env*& env) {
    if (s.n->block) { env = s.env; return s.n->block; }
    if (!s.text.empty() && s.text.front() == '{') { env = &none_; return &lib_.textBlock(s.text); }
    return nullptr;
}

Compiler::Stms Compiler::kids(const Stm& s) {
    Stms r;
    const Env* env = nullptr;
    if (const pdx::Block* b = blockOf(s, env)) collect(*b, *env, s.def, r);
    return r;
}

std::string Compiler::textOf(const Stm& s) {
    std::string r(s.key);
    if (!r.empty()) r += " = ";
    const Env* env = nullptr;
    if (!blockOf(s, env)) return r + std::string(s.text);
    r += "{";
    for (const Stm& k : kids(s)) {
        r += ' ' + textOf(k);
        if (r.size() > 300) return r + " ...";
    }
    return r + " }";
}

// key of the first / last statement after expansion (for `else` that arrives through a call)
std::string_view Compiler::edgeKey(const Stm& s, bool first) {
    Stm cur = s;
    for (int n = 0; n < MAX_DEPTH; ++n) {
        Def* d = cur.key.empty() ? nullptr : lib_.def(cur.key);
        if (!d || cur.text == "no") return cur.key;
        if (d->core || d->trigger) return cur.key;
        lib_.body(*d);
        Stms v;
        const Env& e = keep(lib_.args(*cur.n, *cur.env));
        collect(d->body, e, d, v);
        if (v.empty()) return {};
        cur = first ? v.front() : v.back();
    }
    return {};
}

// ---------------------------------------------------------------------------------------------------- operands

ScopeRef Compiler::scopeRef(std::string_view t) {
    if (t == "PREV" || t == "prev") return {Ref::Prev, 0};
    if (t == "PREV_PREV") return {Ref::PrevPrev, 0};
    if (t == "ROOT" || t == "root") return {Ref::Root, 0};
    if (t == "FROM" || t == "from") return {Ref::From, 0};
    if (t == "THIS" || t == "this") return {Ref::This, 0};
    if (t == "owner" || t == "OWNER") return {Ref::Owner, 0};
    if (t == "controller" || t == "CONTROLLER") return {Ref::Controller, 0};
    if (t == "overlord" || t == "OVERLORD") return {Ref::Overlord, 0};
    if (t == "emperor" || t == "EMPEROR") return {Ref::Emperor, 0};
    if (t == "capital_scope" || t == "capital" || t == "CAPITAL") return {Ref::Capital, 0};
    if (t == "sea_zone") return {Ref::SeaZone, 0};
    if (t.substr(0, 13) == "event_target:") return {Ref::Target, sym_.targets.intern(t.substr(13))};
    if (isInt(t) && t[0] != '-') {
        const int id = toInt(t);
        if (id > 0 && id < w_.nProv && w_.p(id).kind != Kind::None) return {Ref::Fixed, id};
        return {};
    }
    if (t.size() == 3) {
        const Ent e = w_.tag(std::string(t));
        if (e != NONE) return {Ref::Fixed, e};
    }
    return {};
}

Compiler::Operand Compiler::operand(std::string_view t) {
    Operand r;
    t = unquote(t);
    if (t.empty() || t.find('$') != std::string_view::npos) return r;
    r.ref = scopeRef(t);
    if (r.ref.kind != Ref::None) { r.kind = Operand::Scope; return r; }
    if (isInt(t)) return r;
    r.kind = Operand::Var;
    r.var = sym_.vars.intern(t);
    return r;
}

// `{ which = a value = N }` or `{ which = a which = b }`
bool Compiler::fields(const Stm& s, TwoOperands& r) {
    int n = 0;
    for (const Stm& k : kids(s)) {
        if (k.key == "which") {
            const Operand o = operand(k.text);
            if (++n == 1) {
                if (o.kind != Operand::Var) return false;
                r.var = o.var;
            } else r.rhs = o;
        } else if (k.key == "value") {
            Fx v;
            if (!fx::parse(unquote(k.text), v)) {        // read like atoi: "Tmp_1" is 0
                if (k.text.empty() || k.text.find('$') != std::string_view::npos) return false;
                const Site st = o_->fixedSite ? *o_->fixedSite : site(s);
                d_.add(Level::Warn, "a word where a number belongs counts as " + fx::str(v) + ": " + textOf(s) + " (in " + o_->where + ")", st.file >= 0 ? p_.files[static_cast<size_t>(st.file)] : "", st.line);
            }
            r.rhs.kind = Operand::Number;
            r.rhs.value = v;
            ++n;
        } else return false;
    }
    return n == 2 && r.var >= 0 && r.rhs.kind != Operand::None;
}

bool Compiler::scopedFlag(bool province, std::string_view name, int32_t& a, int32_t& b) {
    const size_t at = name.find('@');
    if (at == std::string_view::npos) return false;
    const ScopeRef r = scopeRef(name.substr(at + 1));
    if (r.kind == Ref::None) return false;           // an ordinary name with an @ in it
    const std::string base = (province ? "p:" : "c:") + std::string(name.substr(0, at));
    a = static_cast<int32_t>(std::find(p_.flagBases.begin(), p_.flagBases.end(), base) - p_.flagBases.begin());
    if (a == static_cast<int32_t>(p_.flagBases.size())) p_.flagBases.push_back(base);
    b = refIndex(r);
    return true;
}

int32_t Compiler::refIndex(ScopeRef r) {
    for (size_t i = 0; i < p_.refs.size(); ++i)
        if (p_.refs[i].kind == r.kind && p_.refs[i].arg == r.arg) return static_cast<int32_t>(i);
    p_.refs.push_back(r);
    return static_cast<int32_t>(p_.refs.size()) - 1;
}

int32_t Compiler::listIndex(const EntList& l, const std::string& key) {
    auto [it, fresh] = lists_.emplace(key, static_cast<int32_t>(p_.lists.size()));
    if (fresh) p_.lists.push_back(l);
    return it->second;
}

bool Compiler::findList(std::string_view name, int32_t& index) {
    if (auto it = lists_.find(std::string(name)); it != lists_.end()) { index = it->second; return true; }
    struct T { const Interner& names; const std::vector<EntList>& lists; };
    for (const T& t : {T{w_.groups, w_.groupProvinces}, T{w_.areas, w_.areaProvinces}, T{w_.regions, w_.regionProvinces},
                       T{w_.superregions, w_.superregionProvinces}, T{w_.continents, w_.continentProvinces}}) {
        const Id id = t.names.find(name);
        if (id == NONE) continue;
        index = listIndex(t.lists[static_cast<size_t>(id)], std::string(name));
        return true;
    }
    if (name == "sea_starts") { index = listIndex(w_.seaStarts, "sea_starts"); return true; }
    return false;
}

// ---------------------------------------------------------------------------------------------------- effects

void Compiler::effects(Stms v) {
    if (++depth_ > MAX_DEPTH) throw Fatal("the script is nested too deeply");
    const int32_t level = std::exchange(level_, in_);
    for (size_t i = 0; i < v.size(); ++i) effect(v[i], v, i);
    level_ = level;
    --depth_;
}

void Compiler::unsupported(const Stm& s, const std::string& why) { emit(Op::Unsupported, site(s), unsupportedRec(s, why)); }

int32_t Compiler::unsupportedRec(const Stm& s, const std::string& why) {
    UnsupportedRec u;
    u.what = textOf(s) + (why.empty() ? "" : "  (" + why + ")");
    u.where = o_ ? o_->where : "";
    u.site = site(s);
    for (size_t i = 0; i < p_.unsupported.size(); ++i)
        if (p_.unsupported[i].site.line == u.site.line && p_.unsupported[i].site.file == u.site.file && p_.unsupported[i].what == u.what) {
            ++p_.unsupported[i].compiled;
            return static_cast<int32_t>(i);
        }
    u.compiled = 1;
    p_.unsupported.push_back(std::move(u));
    return static_cast<int32_t>(p_.unsupported.size()) - 1;
}

void Compiler::call(Def& d, const Stm& s) {
    lib_.body(d);
    Env env = lib_.args(*s.n, *s.env);
    std::string key(d.name);
    for (const Arg& a : env) { key += '\x01'; key += std::to_string(a.name); key += '\x02'; key += std::to_string(a.value); }
    Fn& f = memo_[key];                              // references into the map stay valid
    if (f.busy) throw Fatal("recursive scripted call: " + std::string(d.name));
    if (f.entry < 0) {
        f.busy = true;
        if (d.uses++ == 0) usedDefs_.push_back(std::string(d.name));
        std::string args;
        for (const Arg& a : env) args += (args.empty() ? "" : " ") + lib_.strings.name(a.name) + "=" + lib_.strings.name(a.value);
        const Env& e = keep(std::move(env));
        const Inside inside(in_, place(d.name, true));
        Out out;
        out.where = d.name;
        out.def = &d;
        Out* outer = o_;
        o_ = &out;
        const bool trace = opt_.traceDefs.count(d.name) > 0;
        if (trace) emit(Op::TraceIn, {fileId(d.file), d.line}, static_cast<int32_t>(lib_.strings.intern(std::string(d.name) + (args.empty() ? "" : " { " + args + " }"))));
        Stms v;
        collect(d.body, e, &d, v);
        effects(std::move(v));
        if (trace) emit(Op::TraceOut, {fileId(d.file), d.line}, o_->code[0].a);
        emit(Op::Ret, {fileId(d.file), d.line});
        o_ = outer;
        f.entry = finish(out);
        f.size = static_cast<int32_t>(out.code.size()) - 1;
        f.changesEpoch = out.changesEpoch;
        f.wrote = std::move(out.wrote);
        record(f.entry, std::string(d.name), args);
        f.busy = false;
    }
    if (f.changesEpoch) o_->changesEpoch = true;
    if (f.size == 0) return;
    for (const Id v : f.wrote) noteWrite(v);         // what a key wrapper writes is written by its caller
    const Site here = site(s);
    if (opt_.inlineSmall && (d.core || !opt_.profile) && f.size <= INLINE_LIMIT && p_.code[static_cast<size_t>(f.entry)].op != Op::TraceIn) {
        const bool core = d.core && !(s.def && s.def->core);
        for (int32_t i = 0; i < f.size; ++i) {
            const Ins ins = p_.code[static_cast<size_t>(f.entry + i)];
            o_->code.push_back(ins);
            o_->sites.push_back(o_->fixedSite ? *o_->fixedSite : core ? here : p_.sites[static_cast<size_t>(f.entry + i)]);
        }
    } else emit(Op::Call, here, f.entry);
}

void Compiler::effect(const Stm& s, Stms& v, size_t& i) {
    const std::string_view k = s.key;
    if (k.empty()) { unsupported(s, "bare word"); return; }
    const Inside inside(in_, s.in);
    if (s.first && k != "if") emit(Op::Nop, site(s), 0, 0, 0, 1);

    if (Def* d = lib_.def(k)) {
        if (s.text == "no") { unsupported(s, "NOT in an effect"); return; }
        // an `else` that arrives through a call, or follows one: paste the call
        if (!d->core && !d->trigger) {
            const bool elseNext = i + 1 < v.size() && isElse(edgeKey(v[i + 1], true));
            if (elseNext || isElse(edgeKey(s, true))) {
                lib_.body(*d);
                if (d->uses++ == 0) usedDefs_.push_back(std::string(d->name));
                Stms in;
                const Env& e = keep(lib_.args(*s.n, *s.env));
                collect(d->body, e, d, in);
                pasted(*d, s, in);
                v.erase(v.begin() + static_cast<std::ptrdiff_t>(i));
                v.insert(v.begin() + static_cast<std::ptrdiff_t>(i), in.begin(), in.end());
                --i;
                return;
            }
        }
        call(*d, s);
        return;
    }
    if (k == "if") { ifChain(v, i); return; }
    if (isElse(k)) { unsupported(s, "else without if"); return; }
    if (k == "hidden_effect") { effects(kids(s)); return; }

    if (k == "set_variable") { variableEffect(s, Op::SetI); return; }
    if (k == "change_variable") { variableEffect(s, Op::AddI); return; }
    if (k == "subtract_variable") { variableEffect(s, Op::SubI); return; }
    if (k == "multiply_variable") { variableEffect(s, Op::MulI); return; }
    if (k == "divide_variable") { variableEffect(s, Op::DivI); return; }
    if (k == "sqrt_variable") {
        const Stms f = kids(s);
        const Operand o = f.size() == 1 && f[0].key == "which" ? operand(f[0].text) : Operand{};
        if (o.kind != Operand::Var) { unsupported(s, "fields"); return; }
        if (o_->def) noteWrite(o.var);
        emit(Op::Sqrt, site(s), o.var);
        return;
    }
    if (k == "export_to_variable") { exportEffect(s); return; }

    const std::string_view text = unquote(s.text);
    if (k == "set_province_flag" || k == "clr_province_flag" || k == "set_country_flag" || k == "clr_country_flag") {
        const bool on = k[0] == 's', province = k[4] == 'p';
        int32_t a, b;
        if (scopedFlag(province, text, a, b)) emit(on ? Op::SetFlagOf : Op::ClrFlagOf, site(s), a, b);
        else emit(on ? Op::SetFlag : Op::ClrFlag, site(s), flag(province, text));
        return;
    }
    if (k == "set_global_flag" || k == "clr_global_flag") { emit(k[0] == 's' ? Op::SetGlob : Op::ClrGlob, site(s), sym_.globalFlags.intern(text)); return; }
    if (k == "save_event_target_as") { emit(Op::SaveTarget, site(s), sym_.targets.intern(text)); return; }
    if (k == "save_global_event_target_as") { emit(Op::SaveGlobalTarget, site(s), sym_.targets.intern(text)); return; }
    if (modifierEffect(s)) return;
    if (k == "country_event" || k == "province_event") { eventCall(s); return; }
    if (k == "while") { whileLoop(s); return; }
    if (k == "trigger_switch") { triggerSwitch(s); return; }
    if (k == "random_list") { randomList(s); return; }
    if (k == "random") {
        Stms in = kids(s);
        int32_t chance = -1;
        for (size_t j = 0; j < in.size(); ++j)
            if (in[j].key == "chance") {
                Fx c;
                if (fx::parse(in[j].text, c)) chance = c / 1000;
                in.erase(in.begin() + static_cast<std::ptrdiff_t>(j--));
            }
        if (chance < 0) { unsupported(s, "chance"); return; }
        std::vector<int32_t> out;
        const int32_t r = emit(Op::Random, site(s), chance);
        effects(std::move(in));
        patch(r, at());
        return;
    }
    if (k == "log") {
        LogRec l;
        const size_t a = text.find(": ["), b = text.find(']');
        if (a != std::string_view::npos && b == text.size() - 1 && b > a) {
            std::string_view what = text.substr(a + 3, b - a - 3);
            bool ok = true;
            if (const size_t dot = what.find('.'); dot != std::string_view::npos) {                 // a province by number
                Fx id = 0;
                ok = fx::parse(what.substr(0, dot), id) && id > 0 && w_.isProvince(id / 1000);
                l.ent = ok ? id / 1000 : NONE;
                what.remove_prefix(dot + 1);
            }
            const Id var = ok && what.substr(0, 3) == "GV_" ? sym_.varOfKey(std::string(what.substr(3))) : NONE;
            if (var != NONE) {
                l.name = text.substr(0, a);
                while (!l.name.empty() && l.name.back() == ' ') l.name.pop_back();
                l.var = var;
                auto [it, fresh] = seriesIds_.emplace(l.name, static_cast<int32_t>(p_.series.size()));
                if (fresh) p_.series.push_back(l.name);
                l.series = it->second;
            }
        }
        if (l.var < 0) l.name = text;
        p_.logs.push_back(std::move(l));
        emit(Op::Log, site(s), static_cast<int32_t>(p_.logs.size()) - 1);
        return;
    }
    if (k == "events" && s.def == nullptr) {         // on_actions: a list of events to fire
        for (const Stm& e : kids(s)) {
            const int32_t index = eventIndex(unquote(e.text));
            if (index == NONE) unsupported(e, "no such event");
            else emit(Op::Event, site(s), index, 0, 0, p_.events[static_cast<size_t>(index)].province ? 1 : 0);
        }
        return;
    }
    if (scopeEffect(s)) return;
    if (std::find(IGNORED.begin(), IGNORED.end(), k) != IGNORED.end()) return;
    if (worldEffect(s)) return;
    unsupported(s, k.find('$') != std::string_view::npos ? "argument missing" : "unknown effect");
}

void Compiler::noteWrite(Id v) {
    if (o_->def && o_->def->core) o_->wrote.push_back(v);
    else writes[o_->where].insert(v);
}

void Compiler::variableEffect(const Stm& s, Op opI) {
    TwoOperands f;
    if (!fields(s, f)) { unsupported(s, "fields"); return; }
    if (o_->def) {
        noteWrite(f.var);
    }
    const Site st = site(s);
    const auto base = static_cast<uint16_t>(opI);    // the I, K and A forms follow each other
    switch (f.rhs.kind) {
        case Operand::Number: emit(opI, st, f.var, f.rhs.value); break;
        case Operand::Var: emit(static_cast<Op>(base + 1), st, f.var, f.rhs.var); break;
        case Operand::Scope:
            emit(Op::LdVar, st, f.var, refIndex(f.rhs.ref));
            emit(static_cast<Op>(base + 2), st, f.var);
            break;
        case Operand::None: break;
    }
}

void Compiler::exportEffect(const Stm& s) {
    std::string_view which, value, who, with;
    for (const Stm& k : kids(s)) {
        if (k.key == "which") which = unquote(k.text);
        else if (k.key == "value") value = unquote(k.text);
        else if (k.key == "who") who = unquote(k.text);
        else if (k.key == "with") with = unquote(k.text);
        else { unsupported(s, "field"); return; }
    }
    const Operand dst = operand(which);
    if (dst.kind != Operand::Var || !with.empty()) { unsupported(s, "fields"); return; }
    const Site st = site(s);
    if (value == "opinion") {
        const ScopeRef r = scopeRef(who);
        if (r.kind == Ref::None) { unsupported(s, "who"); return; }
        emit(Op::LdOpinion, st, refIndex(r), 0, 2);  // no such country: nothing is written
    } else {
        const int h = ops_.bind(value);
        if (h == NONE) { unsupported(s, "unknown figure"); return; }
        if (who.empty()) emit(Op::LdVal, st, h);
        else {
            const ScopeRef r = scopeRef(who);
            if (r.kind == Ref::None) { unsupported(s, "who"); return; }
            emit(Op::LdValOf, st, h, refIndex(r), 2);
        }
    }
    if (o_->def) noteWrite(dst.var);
    emit(Op::SetA, st, dst.var);
}

bool Compiler::modifierEffect(const Stm& s) {
    const std::string_view k = s.key;
    const bool perm = k == "add_permanent_province_modifier";
    if (k == "remove_province_modifier" || k == "remove_country_modifier") {
        const Id m = sym_.modifiers.intern(unquote(s.text));
        usedMods_.insert(m);
        emit(Op::RemMod, site(s), m);
        return true;
    }
    if (!perm && k != "add_province_modifier" && k != "add_country_modifier" && k != "add_ruler_modifier") return false;
    std::string_view name;
    bool hidden = false;
    for (const Stm& f : kids(s)) {
        if (f.key == "name") name = unquote(f.text);
        else if (f.key == "hidden") hidden = f.text == "yes";
        else if (f.key != "duration" && f.key != "desc") { unsupported(s, "field"); return true; }
    }
    if (name.empty()) { unsupported(s, "name"); return true; }
    const Id m = sym_.modifiers.intern(name);
    usedMods_.insert(m);
    if (!ops_.modifierExists(m)) d_.add(Level::Warn, "modifier is not defined, nothing is added: " + std::string(name), p_.files[static_cast<size_t>(std::max(0, site(s).file))], s.n->line);
    else emit(Op::AddMod, site(s), m, 0, 0, static_cast<uint16_t>((hidden ? 1 : 0) | (perm ? 2 : 0) | (k == "add_country_modifier" || k == "add_ruler_modifier" ? 4 : 0)));
    return true;
}

void Compiler::eventCall(const Stm& s) {
    std::string_view id;
    int32_t days = 0;
    for (const Stm& f : kids(s)) {
        if (f.key == "id") id = unquote(f.text);
        else if (f.key == "days") days = std::max(1, toInt(f.text));
        else if (f.key != "random" && f.key != "tooltip") { unsupported(s, "field"); return; }
    }
    if (days > 0) return;                            // its day never comes while the game is paused
    const int32_t e = eventIndex(id);
    if (e == NONE) { unsupported(s, "no such event"); return; }
    emit(Op::Event, site(s), e, 0, 0, s.key == "province_event" ? 1 : 0);
}

bool Compiler::worldEffect(const Stm& s) {
    const std::string_view k = s.key, text = unquote(s.text);
    const Site st = site(s);
    auto put = [&](EffectRec r, bool epoch) {
        p_.effects.push_back(r);
        emit(Op::Effect, st, static_cast<int32_t>(p_.effects.size()) - 1);
        if (epoch) o_->changesEpoch = true;
    };
    EffectRec r;
    if (k == "cede_province") {
        r.type = EffectRec::CedeProvince;
        r.who = scopeRef(text);
        if (r.who.kind == Ref::None) return false;
        put(r, true);
        return true;
    }
    if (k == "set_capital") { r.type = EffectRec::SetCapital; r.a = toInt(text); put(r, true); return true; }
    if (k == "add_government_reform") {
        r.type = EffectRec::AddReform;
        r.id = w_.reforms.find(text);
        if (r.id == NONE) return false;
        const auto it = reforms_.find(text);
        std::vector<int32_t> have;                   // a reform the country already has changes nothing and runs no effect (Pol_* of 54 countries in POP_Init)
        if (it != reforms_.end()) branch(simplify(trigger(s, "has_reform", text, nullptr, nullptr)), true, have);
        put(r, true);
        if (it != reforms_.end()) {
            Stms v;
            collect(*it->second.first->block, none_, nullptr, v);
            const Site here = st;                    // its statements count as part of this line
            const Site* outer = o_->fixedSite;
            if (!outer) o_->fixedSite = &here;
            effects(std::move(v));
            o_->fixedSite = outer;
            for (const int32_t j : have) patch(j, at());
        }
        return true;
    }
    if (k == "change_government") {
        r.type = EffectRec::ChangeGovernment;
        r.id = w_.governments.find(text);
        if (r.id == NONE) return false;
        put(r, true);
        return true;
    }
    if (k == "create_subject") {
        r.type = EffectRec::CreateSubject;
        for (const Stm& f : kids(s)) {
            if (f.key == "subject_type") r.id = w_.subjectTypes.find(unquote(f.text));
            else if (f.key == "subject") r.who = scopeRef(f.text);
        }
        if (r.id == NONE || r.who.kind == Ref::None) return false;
        put(r, true);
        return true;
    }
    if (k == "grant_independence") { r.type = EffectRec::GrantIndependence; put(r, true); return true; }
    if (k == "add_institution_embracement") {
        r.type = EffectRec::AddInstitution;
        for (const Stm& f : kids(s)) {
            if (f.key == "which") r.id = w_.institutions.find(f.text);
            else if (f.key == "value") fx::parse(f.text, r.a);
        }
        if (r.id == NONE) return false;
        put(r, true);
        return true;
    }
    if (k == "add_faction_influence") {
        r.type = EffectRec::AddFaction;
        for (const Stm& f : kids(s)) {
            if (f.key == "faction") r.id = w_.factions.find(f.text);
            else if (f.key == "influence") fx::parse(f.text, r.a);
        }
        if (r.id == NONE) return false;
        put(r, false);
        return true;
    }
    if (k == "add_building" || k == "remove_building") {
        r.type = EffectRec::SetBuilding;
        r.id = w_.buildings.find(text);
        r.on = k == "add_building";
        if (r.id == NONE) return false;
        put(r, false);
        return true;
    }
    if (k == "define_ruler") {
        r.type = EffectRec::DefineRuler;
        for (const Stm& f : kids(s)) {
            if (f.key == "ADM" || f.key == "adm") r.a = toInt(f.text);
            else if (f.key == "DIP" || f.key == "dip") r.b = toInt(f.text);
            else if (f.key == "MIL" || f.key == "mil") r.c = toInt(f.text);
        }
        put(r, true);
        return true;
    }
    if (k == "remove_opinion") {
        r.type = EffectRec::RemoveOpinion;
        for (const Stm& f : kids(s)) {
            if (f.key == "who") r.who = scopeRef(f.text);
            else if (f.key == "modifier") r.id = sym_.modifiers.intern(unquote(f.text));
        }
        if (r.who.kind == Ref::None || r.id == NONE) return false;
        put(r, false);
        return true;
    }
    if (k == "add_trade_modifier") {
        r.type = EffectRec::AddTradeMod;
        for (const Stm& f : kids(s)) {
            if (f.key == "who") r.who = scopeRef(f.text);
            else if (f.key == "power") fx::parse(f.text, r.a);
            else if (f.key == "key") r.id = sym_.modifiers.intern(unquote(f.text));
        }
        if (r.who.kind == Ref::None) return false;
        put(r, false);
        return true;
    }
    if (k == "change_trade_goods") {
        r.type = EffectRec::ChangeGoods;
        r.id = w_.tradeGoods.find(text);
        if (r.id == NONE) return false;
        put(r, true);
        return true;
    }
    if (k == "add_to_trade_company") {
        r.type = EffectRec::AddToTradeCompany;
        r.who = scopeRef(text);
        put(r, true);
        return true;
    }
    if (k == "add_cardinal") { r.type = EffectRec::AddCardinal; put(r, true); return true; }
    Fx v;
    const int h = ops_.bindEffect(k);
    // `galley = PREV` in a country: one ship more. The province it lies in has no reader.
    if (h != NONE && (k == "galley" || k == "light_ship" || k == "heavy_ship" || k == "transport")) { emit(Op::Apply, st, h, 1000); return true; }
    if (h != NONE && fx::parse(text, v)) { emit(Op::Apply, st, h, v); return true; }
    return false;
}

// ---- control

void Compiler::ifChain(Stms& v, size_t& i) {
    std::vector<int32_t> ends;
    bool last = false;
    for (;;) {
        const Stm s = v[i];
        const Inside inside(in_, s.in);
        if (s.first) emit(Op::Nop, site(s), 0, 0, 0, 1);
        Stms in = kids(s);
        if (s.key == "else" && std::any_of(in.begin(), in.end(), [](const Stm& x) { return x.key == "limit"; }))
            d_.add(Level::Info, "else with a limit is taken as else_if (assumed)", s.def ? s.def->file->path : "", s.n->line);
        const Cond c = limitOf(in);
        const bool dead = last || (c.type == Cond::Const && !c.val);
        std::vector<int32_t> skip;
        if (!dead) {
            branch(c, false, skip);
            effects(std::move(in));
        }
        if (c.type == Cond::Const && c.val) last = true;                     // nothing after this branch can run
        // the next member of the chain, also when it sits at the start of a call
        while (i + 1 < v.size()) {
            const Stm& n = v[i + 1];
            Def* d = n.key.empty() ? nullptr : lib_.def(n.key);
            if (!d || d->core || d->trigger || !isElse(edgeKey(n, true))) break;
            lib_.body(*d);
            Stms sub;
            const Env& e = keep(lib_.args(*n.n, *n.env));
            collect(d->body, e, d, sub);
            pasted(*d, n, sub);
            v.erase(v.begin() + static_cast<std::ptrdiff_t>(i) + 1);
            v.insert(v.begin() + static_cast<std::ptrdiff_t>(i) + 1, sub.begin(), sub.end());
        }
        const bool more = i + 1 < v.size() && isElse(v[i + 1].key);
        if (more && !dead && !last) ends.push_back(emit(Op::Jmp, site(s)));
        for (const int32_t j : skip) patch(j, at());
        if (!more) break;
        ++i;
    }
    for (const int32_t j : ends) patch(j, at());
}

void Compiler::whileLoop(const Stm& s) {
    Stms in = kids(s);
    const bool hasLimit = std::any_of(in.begin(), in.end(), [](const Stm& k) { return k.key == "limit"; });
    if (!hasLimit) { unsupported(s, "while without limit"); return; }
    const Site st = site(s);
    emit(Op::WhileBegin, st);
    const int32_t top = at();
    const int32_t test = emit(Op::WhileTest, st);
    std::vector<int32_t> out;
    branch(limitOf(in), false, out);
    effects(std::move(in));
    patch(emit(Op::Jmp, st), top);
    for (const int32_t j : out) patch(j, at());
    patch(test, at());
    emit(Op::WhileEnd, st);
}

void Compiler::triggerSwitch(const Stm& s) {
    std::string_view on;
    const Stms in = kids(s);
    for (const Stm& k : in)
        if (k.key == "on_trigger") on = unquote(k.text);
    if (on.empty()) { unsupported(s, "on_trigger"); return; }
    std::vector<int32_t> ends;
    for (const Stm& k : in) {
        if (k.key == "on_trigger") continue;
        const Cond c = simplify(trigger(k, on, k.key, nullptr, nullptr));
        if (c.type == Cond::Const && !c.val) continue;
        std::vector<int32_t> skip;
        branch(c, false, skip);
        effects(kids(k));
        ends.push_back(emit(Op::Jmp, site(k)));
        for (const int32_t j : skip) patch(j, at());
    }
    for (const int32_t j : ends) patch(j, at());
}

void Compiler::randomList(const Stm& s) {
    RandomListRec r;
    const Stms in = kids(s);
    int64_t total = 0;
    for (const Stm& k : in) {
        if (!isInt(k.key)) { unsupported(s, "weight"); return; }
        for (const Stm& f : kids(k))
            if (f.key == "modifier" || f.key == "trigger") { unsupported(s, "random_list with modifiers"); return; }
        r.weights.push_back(std::max(0, toInt(k.key)));
        total += r.weights.back();
    }
    if (total > 1000000) { unsupported(s, "weights"); return; }
    r.total = static_cast<int32_t>(total);
    const int32_t ins = emit(Op::RandomList, site(s), static_cast<int32_t>(p_.randoms.size()));
    p_.randoms.push_back({});
    const auto index = static_cast<size_t>(o_->code.back().a);
    std::vector<int32_t> ends;
    for (const Stm& k : in) {
        r.jumps.push_back(at() - ins);
        effects(kids(k));
        ends.push_back(emit(Op::Jmp, site(k)));
    }
    for (const int32_t j : ends) patch(j, at());
    patch(ins, at());                                // no draw when the weights are all 0
    p_.randoms[index] = std::move(r);
}

namespace {
struct LoopName { std::string_view name; List list; bool pre, pick; };
constexpr std::array LOOPS = {
    LoopName{"every_province", List::Provinces, false, false},
    LoopName{"every_country", List::Countries, false, false},
    LoopName{"every_owned_province", List::Owned, false, false},
    LoopName{"every_neighbor_province", List::Neighbors, false, false},
    LoopName{"every_neighbor_sea_zone", List::SeaNeighbors, false, false},
    LoopName{"every_subject_country", List::Subjects, false, false},
    LoopName{"every_ally", List::Allies, false, false},
    LoopName{"every_known_country", List::KnownCountries, false, false},
    LoopName{"every_trade_node_member_province", List::NodeProvinces, true, false},
    LoopName{"every_trade_node_member_country", List::NodeCountries, true, false},
    LoopName{"random_owned_province", List::Owned, true, true},
    LoopName{"random_province", List::Provinces, true, true},
    LoopName{"random_country", List::Countries, true, true},
};
constexpr std::array ANYS = {
    LoopName{"_province", List::Provinces, false, false},
    LoopName{"_country", List::Countries, false, false},
    LoopName{"_owned_province", List::Owned, false, false},
    LoopName{"_neighbor_province", List::Neighbors, false, false},
    LoopName{"_neighbor_sea_zone", List::SeaNeighbors, false, false},
    LoopName{"_subject_country", List::Subjects, false, false},
    LoopName{"_ally", List::Allies, false, false},
    LoopName{"_known_country", List::KnownCountries, false, false},
    LoopName{"_neighbor_country", List::NeighborCountries, false, false},
    LoopName{"_trade_node_member_province", List::NodeProvinces, false, false},
    LoopName{"_trade_node_member_country", List::NodeCountries, false, false},
};
}  // namespace

bool Compiler::scopeEffect(const Stm& s) {
    const std::string_view k = s.key;
    const Env* env = nullptr;
    if (!blockOf(s, env)) return false;
    for (const LoopName& l : LOOPS)
        if (k == l.name) { loop(l.list, 0, s, l.pre, l.pick); return true; }
    if (k == "area") { loop(List::Area, 0, s, false, false); return true; }
    if (k == "region") { loop(List::Region, 0, s, false, false); return true; }
    const ScopeRef r = scopeRef(k);
    if (r.kind != Ref::None) {
        Stms in = kids(s);
        const Cond c = limitOf(in);
        const int32_t e = emit(Op::Enter, site(s), r.arg, 0, 0, static_cast<uint16_t>(r.kind));
        std::vector<int32_t> skip;
        branch(c, false, skip);
        effects(std::move(in));
        for (const int32_t j : skip) patch(j, at());
        emit(Op::Leave, site(s));
        patch(e, at());
        return true;
    }
    if (isInt(k)) {                                  // a province id the map does not have: an empty scope
        d_.add(Level::Info, "scope of a province that does not exist: " + std::string(k), {}, s.n->line);
        return true;
    }
    int32_t list;
    if (findList(k, list)) { loop(List::Fixed, list, s, false, false); return true; }
    return false;
}

int32_t Compiler::takeFlag(Cond& c) {
    if (c.type == Cond::Leaf && c.test.op == Op::JFlag) {
        const int32_t f = c.test.a;
        c = constant(true);
        return f + 1;
    }
    if (c.type == Cond::And)
        for (size_t i = 0; i < c.kids.size(); ++i)
            if (c.kids[i].type == Cond::Leaf && c.kids[i].test.op == Op::JFlag) {
                const int32_t f = c.kids[i].test.a;
                c.kids.erase(c.kids.begin() + static_cast<std::ptrdiff_t>(i));
                c = simplify(std::move(c));
                return f + 1;
            }
    return 0;
}

void Compiler::loop(List list, int32_t arg, const Stm& s, bool pre, bool pick) {
    Stms in = kids(s);
    Cond c = limitOf(in);
    const Site st = site(s);
    if (c.type == Cond::Const && !c.val) return;
    std::vector<int32_t> skip;
    if (pre) {
        const int32_t l = emit(Op::Loop, st, arg, opt_.profile ? 0 : takeFlag(c) << 1, 0, static_cast<uint16_t>(list));
        const int32_t top = at();
        branch(c, false, skip);
        emit(Op::Collect, st);
        for (const int32_t j : skip) patch(j, at());
        patch(emit(Op::Next, st), top);
        patch(l, at());
        const int32_t l2 = emit(pick ? Op::PickCollected : Op::LoopCollected, st, l - at());
        const int32_t top2 = at();
        effects(std::move(in));
        patch(emit(Op::Next, st), top2);
        patch(l2, at());
        return;
    }
    // a limit (or its first part) that only depends on the map or on political state becomes a ready-made list
    const bool base = !opt_.profile && (list == List::Provinces || list == List::Countries || list == List::Fixed);
    int32_t set = -1;
    if (base) {
        if (c.type == Cond::Set) { set = setIndex(c.set); c = constant(true); }
        else if (c.type == Cond::And && !c.kids.empty() && c.kids[0].type == Cond::Set) {
            set = setIndex(c.kids[0].set);
            c.kids.erase(c.kids.begin());
            c = simplify(std::move(c));
        }
    }
    const int32_t only = opt_.profile ? 0 : takeFlag(c) << 1;                     // the loop itself skips members without this flag
    int32_t l;
    if (set >= 0) {
        SetRec copy = p_.sets[static_cast<size_t>(set)];                    // a list belongs to one base list
        const int32_t b = static_cast<int32_t>(list) | arg << 8;
        if (copy.base != -1 && copy.base != b) {
            const std::string key = "list:" + std::to_string(set) + ":" + std::to_string(b);
            auto [it, fresh] = setIds_.emplace(key, static_cast<int32_t>(p_.sets.size()));
            if (fresh) { copy.base = b; copy.listEpoch = -1; copy.list.clear(); p_.sets.push_back(std::move(copy)); }
            set = it->second;
        } else p_.sets[static_cast<size_t>(set)].base = b;
        l = emit(Op::Loop, st, set, only, 0, static_cast<uint16_t>(List::Set));
    } else l = emit(Op::Loop, st, arg, only, 0, static_cast<uint16_t>(list));
    const int32_t top = at();
    const bool before = o_->changesEpoch;
    o_->changesEpoch = false;
    branch(c, false, skip);
    effects(std::move(in));
    if (o_->changesEpoch && set >= 0) o_->code[static_cast<size_t>(l)].b |= 1;                      // walk the base list, test each member
    o_->changesEpoch = o_->changesEpoch || before;
    for (const int32_t j : skip) patch(j, at());
    patch(emit(Op::Next, st), top);
    patch(l, at());
}

// ---------------------------------------------------------------------------------------------------- conditions

Compiler::Cond Compiler::limitOf(Stms& v) {
    Cond c;
    c.type = Cond::And;
    for (size_t i = 0; i < v.size(); ++i)
        if (v[i].key == "limit") {
            c.kids.push_back(condList(kids(v[i]), Cond::And));
            v.erase(v.begin() + static_cast<std::ptrdiff_t>(i--));
        }
    return simplify(std::move(c));
}

Compiler::Cond Compiler::condList(const Stms& v, Cond::Type t) {
    if (++depth_ > MAX_DEPTH) throw Fatal("the script is nested too deeply");
    Cond c;
    c.type = t == Cond::Not ? Cond::Or : t;
    for (size_t i = 0; i < v.size(); ++i) c.kids.push_back(cond(v, i));
    if (t == Cond::Not) {                            // none of them holds
        Cond n;
        n.type = Cond::Not;
        n.kids.push_back(simplify(std::move(c)));
        c = std::move(n);
    }
    --depth_;
    return simplify(std::move(c));
}

// `if` among triggers: limit -> its body as AND, else the next branch, no branch -> yes
Compiler::Cond Compiler::condIf(const Stms& v, size_t& i) {
    Stms in = kids(v[i]);
    Cond lim = v[i].key == "else" ? constant(true) : limitOf(in);
    Cond body = condList(in, Cond::And);
    Cond rest = constant(true);
    if (i + 1 < v.size() && isElse(v[i + 1].key)) { ++i; rest = condIf(v, i); }
    Cond yes, no, both, inv;
    yes.type = no.type = Cond::And;
    inv.type = Cond::Not;
    inv.kids.push_back(lim);
    yes.kids = {std::move(lim), std::move(body)};
    no.kids = {std::move(inv), std::move(rest)};
    both.type = Cond::Or;
    both.kids = {std::move(yes), std::move(no)};
    return simplify(std::move(both));
}

Compiler::Cond Compiler::cond(const Stms& v, size_t& i) {
    const Stm& s = v[i];
    const std::string_view k = s.key;
    if (k.empty()) return unknown(s, "bare word");
    if (Def* d = lib_.def(k)) {
        lib_.body(*d);
        if (d->uses++ == 0) usedDefs_.push_back(std::string(d->name));
        const Env& e = keep(lib_.args(*s.n, *s.env));
        const Inside inside(in_, d->core ? -1 : place(d->name, false));
        Stms in;
        collect(d->body, e, d, in);
        if (depth_ > MAX_DEPTH - 5) throw Fatal("recursive scripted trigger: " + std::string(d->name));
        // several statements belong together: the build wraps them in AND
        Cond c = condList(in, Cond::And);
        if (opt_.profile && !d->core && c.type != Cond::Const) {
            Cond n;
            n.type = Cond::Called;
            n.site = site(s);
            n.kids.push_back(std::move(c));
            c = std::move(n);
        }
        if (s.text != "no") return c;
        Cond n;
        n.type = Cond::Not;
        n.kids.push_back(std::move(c));
        return simplify(std::move(n));
    }
    if (k == "AND" || k == "and" || k == "custom_trigger_tooltip" || k == "hidden_trigger") {
        Stms in = kids(s);
        std::erase_if(in, [](const Stm& t) { return t.key == "tooltip"; });
        return condList(in, Cond::And);
    }
    if (k == "OR" || k == "or") return condList(kids(s), Cond::Or);
    if (k == "NOT" || k == "not") return condList(kids(s), Cond::Not);
    if (k == "if") return condIf(v, i);
    if (isElse(k)) return unknown(s, "else without if");
    if (k == "tooltip" || k == "custom_tooltip") return constant(true);
    if (k == "always") {
        if (s.text != "yes" && s.text != "no")
            d_.add(Level::Info, "always = " + std::string(s.text) + " counts as no", s.def ? s.def->file->path : std::string(), s.n->line);
        return constant(s.text == "yes");
    }
    if (k == "calc_true_if") {
        Stms in = kids(s);
        int amount = -1;
        for (size_t j = 0; j < in.size(); ++j)
            if (in[j].key == "amount") { amount = toInt(in[j].text); in.erase(in.begin() + static_cast<std::ptrdiff_t>(j--)); }
        if (amount >= 0 && in.size() < static_cast<size_t>(amount)) return constant(false);
        if (amount == 0) return constant(true);
        if (amount == 1) return condList(in, Cond::Or);
        if (amount == static_cast<int>(in.size())) return condList(in, Cond::And);
        return unknown(s, "calc_true_if");
    }
    if (k == "check_variable") return variableTrigger(s, false);
    if (k == "is_variable_equal") return variableTrigger(s, true);
    bool known = false;
    const Env* env = nullptr;
    const pdx::Block* b = blockOf(s, env);
    if (b) {
        Cond c = scopeTrigger(s, known);
        if (known) return c;
    }
    return trigger(s, k, unquote(s.text), b, env);
}

namespace {
bool neverChanges(const SetNode& s) {
    return s.type == SetNode::Leaf ? s.leaf.change == 0 : std::all_of(s.kids.begin(), s.kids.end(), neverChanges);
}
}  // namespace

Compiler::Cond Compiler::scopeTrigger(const Stm& s, bool& known) {
    std::string_view k = s.key;
    known = true;
    const bool any = k.substr(0, 4) == "any_", all = k.substr(0, 4) == "all_";
    if (any || all) {
        for (const LoopName& l : ANYS)
            if (k.substr(3) == l.name) {
                Cond c;
                c.type = any ? Cond::Any : Cond::All;
                c.list = l.list;
                c.site = site(s);
                c.kids.push_back(condList(kids(s), Cond::And));
                return simplify(std::move(c));
            }
    }
    const ScopeRef r = scopeRef(k);
    if (r.kind != Ref::None) {
        Cond c;
        c.type = Cond::Scoped;
        c.ref = r;
        c.site = site(s);
        c.kids.push_back(condList(kids(s), Cond::And));
        if (r.kind == Ref::Fixed && (c.kids[0].type == Cond::Const || (c.kids[0].type == Cond::Set && neverChanges(c.kids[0].set))))
            return constant(c.kids[0].type == Cond::Const ? c.kids[0].val : evalSet(w_, ops_, c.kids[0].set, r.arg));
        return simplify(std::move(c));
    }
    known = false;
    return constant(false);
}

Compiler::Cond Compiler::unknown(const Stm& s, const std::string& why) {
    Cond c;
    c.type = Cond::Leaf;
    c.site = site(s);
    c.pre.op = Op::Unsupported;
    c.pre.a = unsupportedRec(s, why);
    c.test.op = Op::JEnt;
    c.test.b = NONE;                                 // never reached: the run ends before
    return c;
}

Compiler::Cond Compiler::variableTrigger(const Stm& s, bool equal) {
    TwoOperands f;
    if (!fields(s, f)) return unknown(s, "fields");
    Cond c;
    c.type = Cond::Leaf;
    c.site = site(s);
    c.test.a = f.var;
    switch (f.rhs.kind) {
        case Operand::Number: c.test.op = equal ? Op::JEqI : Op::JGeI; c.test.b = f.rhs.value; break;
        case Operand::Var: c.test.op = equal ? Op::JEqK : Op::JGeK; c.test.b = f.rhs.var; break;
        default:
            c.pre.op = Op::LdVar;
            c.pre.a = f.var;
            c.pre.b = refIndex(f.rhs.ref);
            c.test.op = equal ? Op::JEqA : Op::JGeA;
    }
    return c;
}

Compiler::Cond Compiler::trigger(const Stm& s, std::string_view name, std::string_view value, const pdx::Block* block, const Env* env) {
    Cond c;
    c.type = Cond::Leaf;
    c.site = site(s);
    if (name == "has_province_flag" || name == "has_country_flag") {
        const bool province = name == "has_province_flag";
        if (scopedFlag(province, value, c.test.a, c.test.b)) { c.test.op = Op::JFlagOf; return c; }
        c.test.op = Op::JFlag;
        c.test.a = flag(province, value);
        return c;
    }
    if (name == "has_global_flag") { c.test.op = Op::JGlob; c.test.a = sym_.globalFlags.intern(value); return c; }
    if (name == "has_province_modifier" || name == "has_country_modifier") { c.test.op = Op::JMod; c.test.a = sym_.modifiers.intern(value); return c; }
    TrigRec t;
    std::string why;
    if (compileTrig(name, value, block, env, t, why)) {
        if (t.kind == Trig::Never) return constant(!t.yes);
        if (t.change < 2) {
            c.type = Cond::Set;
            c.set.type = SetNode::Leaf;
            c.set.leaf = t;
            return c;
        }
        c.test.op = Op::JTrig;
        c.test.a = static_cast<int32_t>(p_.trigs.size());
        for (size_t i = 0; i < p_.trigs.size(); ++i) {
            const TrigRec& q = p_.trigs[i];
            if (q.kind == t.kind && q.yes == t.yes && q.id == t.id && q.who.kind == t.who.kind && q.who.arg == t.who.arg && q.value == t.value) c.test.a = static_cast<int32_t>(i);
        }
        if (c.test.a == static_cast<int32_t>(p_.trigs.size())) p_.trigs.push_back(t);
        return c;
    }
    if (!why.empty()) return unknown(s, why);
    Fx v;
    if (!block && fx::parse(value, v)) {
        const int h = ops_.bind(name);
        if (h != NONE) { c.test.op = Op::JValGe; c.test.a = h; c.test.b = v; return c; }
    }
    return unknown(s, name.find('$') != std::string_view::npos ? "argument missing" : "unknown trigger");
}

bool Compiler::pure(const Cond& c) { return c.type == Cond::Set; }

Compiler::Cond Compiler::simplify(Cond c) {
    switch (c.type) {
        case Cond::Const: case Cond::Leaf: case Cond::Set: return c;
        case Cond::Scoped: case Cond::Called: return c;
        case Cond::Any:
            if (c.kids[0].type == Cond::Const && !c.kids[0].val) return constant(false);
            return c;
        case Cond::All:
            if (c.kids[0].type == Cond::Const && c.kids[0].val) return constant(true);
            return c;
        case Cond::Not: {
            Cond& k = c.kids[0];
            if (k.type == Cond::Const) return constant(!k.val);
            if (k.type == Cond::Not) { Cond r = std::move(k.kids[0]); return r; }
            if (k.type == Cond::Set) {
                Cond r;
                r.type = Cond::Set;
                r.site = k.site;
                r.set.type = SetNode::Not;
                r.set.kids.push_back(std::move(k.set));
                return r;
            }
            return c;
        }
        case Cond::And: case Cond::Or: break;
    }
    const bool isAnd = c.type == Cond::And;
    std::vector<Cond> flat;
    for (Cond& k : c.kids) {
        if (k.type == c.type) for (Cond& g : k.kids) flat.push_back(std::move(g));
        else flat.push_back(std::move(k));
    }
    std::vector<Cond> out;
    Cond sets;
    sets.type = Cond::Set;
    sets.set.type = isAnd ? SetNode::And : SetNode::Or;
    int32_t setAt = -1;
    for (Cond& k : flat) {
        if (k.type == Cond::Const) {
            if (k.val == isAnd) continue;
            return constant(!isAnd);
        }
        if (k.type == Cond::Set && !opt_.profile) {  // no side effects: the ready-made sets may be asked first
            if (setAt < 0) { setAt = 0; sets.site = k.site; }
            if (k.set.type == sets.set.type) for (SetNode& g : k.set.kids) sets.set.kids.push_back(std::move(g));
            else sets.set.kids.push_back(std::move(k.set));
            continue;
        }
        out.push_back(std::move(k));
    }
    if (setAt == 0) {
        if (sets.set.kids.size() == 1) { SetNode only = std::move(sets.set.kids[0]); sets.set = std::move(only); }
        out.insert(out.begin(), std::move(sets));
    }
    if (out.empty()) return constant(isAnd);
    if (out.size() == 1) { Cond r = std::move(out[0]); return r; }
    c.kids = std::move(out);
    return c;
}

Op Compiler::negate(Op op) {
    switch (op) {
        case Op::JGeI: return Op::JLtI;
        case Op::JEqI: return Op::JNeI;
        case Op::JGeK: return Op::JLtK;
        case Op::JEqK: return Op::JNeK;
        case Op::JGeA: return Op::JLtA;
        case Op::JEqA: return Op::JNeA;
        case Op::JFlag: return Op::JNFlag;
        case Op::JFlagOf: return Op::JNFlagOf;
        case Op::JGlob: return Op::JNGlob;
        case Op::JMod: return Op::JNMod;
        case Op::JSet: return Op::JNSet;
        case Op::JTrig: return Op::JNTrig;
        case Op::JEnt: return Op::JNEnt;
        case Op::JValGe: return Op::JValLt;
        default: throw Fatal("internal: negate");
    }
}

void Compiler::branch(const Cond& c, bool when, std::vector<int32_t>& jumps) {
    switch (c.type) {
        case Cond::Const:
            if (c.val == when) jumps.push_back(emit(Op::Jmp, c.site));
            return;
        case Cond::Leaf: {
            if (c.pre.op != Op::Nop) emit(c.pre.op, c.site, c.pre.a, c.pre.b, 0, c.pre.x);
            jumps.push_back(emit(when ? c.test.op : negate(c.test.op), c.site, c.test.a, c.test.b, 0, c.test.x));
            return;
        }
        case Cond::Set: {
            const SetNode& n = c.set;
            if (n.type == SetNode::Leaf && n.leaf.kind == Trig::ProvinceId && n.leaf.id != NONE) {
                jumps.push_back(emit(when ? Op::JEnt : Op::JNEnt, c.site, 0, n.leaf.id));
                return;
            }
            jumps.push_back(emit(when ? Op::JSet : Op::JNSet, c.site, setIndex(n)));
            return;
        }
        case Cond::Not: branch(c.kids[0], !when, jumps); return;
        case Cond::Called:
            emit(Op::Nop, c.site, 0, 0, 0, 1);
            branch(c.kids[0], when, jumps);
            return;
        case Cond::And: case Cond::Or: {
            const bool isAnd = c.type == Cond::And;
            if (when == !isAnd) {                    // one deciding child is enough to jump
                for (const Cond& k : c.kids) branch(k, when, jumps);
                return;
            }
            std::vector<int32_t> stay;
            for (size_t i = 0; i + 1 < c.kids.size(); ++i) branch(c.kids[i], !when, stay);
            branch(c.kids.back(), when, jumps);
            for (const int32_t j : stay) patch(j, at());
            return;
        }
        case Cond::Scoped: {
            const int32_t e = emit(Op::Enter, c.site, c.ref.arg, 0, 0, static_cast<uint16_t>(c.ref.kind));
            std::vector<int32_t> no;
            branch(c.kids[0], false, no);
            emit(Op::Leave, c.site);
            if (when) {
                jumps.push_back(emit(Op::Jmp, c.site));
                for (const int32_t j : no) patch(j, at());
                emit(Op::Leave, c.site);
                patch(e, at());
            } else {
                const int32_t over = emit(Op::Jmp, c.site);
                for (const int32_t j : no) patch(j, at());
                emit(Op::Leave, c.site);
                patch(e, at());
                jumps.push_back(emit(Op::Jmp, c.site));
                patch(over, at());
            }
            return;
        }
        case Cond::Any: case Cond::All: {            // all = not any(not)
            const bool any = c.type == Cond::Any;
            Cond body = c.kids[0];
            const int32_t only = any && !opt_.profile ? takeFlag(body) << 1 : 0;
            const int32_t l = emit(Op::Loop, c.site, c.arg, only, 0, static_cast<uint16_t>(c.list));
            const int32_t top = at();
            std::vector<int32_t> found;
            branch(body, any, found);
            patch(emit(Op::Next, c.site), top);
            patch(l, at());
            // nothing found: any = no, all = yes
            std::vector<int32_t> over;
            if (any != when) jumps.push_back(emit(Op::Jmp, c.site));
            else over.push_back(emit(Op::Jmp, c.site));
            for (const int32_t j : found) patch(j, at());
            emit(Op::EndLoop, c.site);
            if (any == when) jumps.push_back(emit(Op::Jmp, c.site));
            for (const int32_t j : over) patch(j, at());
            return;
        }
    }
}

namespace {
void describe(const SetNode& s, std::string& out, uint8_t& change) {
    out += static_cast<char>('0' + s.type);
    if (s.type == SetNode::Leaf) {
        const TrigRec& t = s.leaf;
        out += std::to_string(static_cast<int>(t.kind)) + (t.yes ? "y" : "n") + std::to_string(t.id) + "," + std::to_string(static_cast<int>(t.who.kind)) + "," +
               std::to_string(t.who.arg) + "," + std::to_string(t.value) + ";";
        change = std::max(change, t.change);
    }
    out += '(';
    for (const SetNode& k : s.kids) describe(k, out, change);
    out += ')';
}
}  // namespace

int32_t Compiler::setIndex(const SetNode& s) {
    std::string key;
    uint8_t change = 0;
    describe(s, key, change);
    auto [it, fresh] = setIds_.emplace(key, static_cast<int32_t>(p_.sets.size()));
    if (fresh) {
        SetRec r;
        r.expr = s;
        r.isStatic = change == 0;
        p_.sets.push_back(std::move(r));
    }
    return it->second;
}

// ---------------------------------------------------------------------------------------------------- events

void Compiler::reformEffects(const pdx::File& f) {
    for (const pdx::Node& n : f.root)
        if (const pdx::Node* e = n.child("effect"); e && e->block) reforms_[n.key] = {e, &f};
}

int32_t Compiler::eventIndex(std::string_view id) {
    if (auto it = events_.find(std::string(id)); it != events_.end()) return it->second;
    Event* e = lib_.event(id);
    if (!e || !e->node || !e->node->block) return NONE;
    EventRec r;
    r.id = id;
    r.ev = e;
    r.province = e->province;
    const auto index = static_cast<int32_t>(p_.events.size());
    p_.events.push_back(std::move(r));
    events_.emplace(std::string(id), index);
    return index;
}

int32_t Compiler::compileEvent(int32_t index) {
    if (p_.events[static_cast<size_t>(index)].entry >= 0) return p_.events[static_cast<size_t>(index)].entry;
    const Event* ev = p_.events[static_cast<size_t>(index)].ev;
    const std::string name = "event:" + std::string(ev->id);
    const Inside inside(in_, place(name, true));
    Out out;
    out.where = name;
    Out* outer = o_;
    o_ = &out;
    const Site st{fileId(ev->file), ev->line};
    const bool trace = opt_.traceDefs.count(ev->id) > 0;
    // so that site() finds the file; also the target of the trace
    emit(trace ? Op::TraceIn : Op::Nop, st, static_cast<int32_t>(lib_.strings.intern(name)));
    Stms all, immediate, trig;
    collect(*ev->node->block, none_, nullptr, all);
    for (const Stm& s : all) {
        if (s.key == "trigger") for (const Stm& k : kids(s)) trig.push_back(k);
        else if (s.key == "immediate") for (const Stm& k : kids(s)) immediate.push_back(k);
    }
    std::vector<int32_t> no;
    // Leave gets its operand 1 when the trigger failed: then no option follows
    branch(condList(trig, Cond::And), false, no);
    if (std::any_of(all.begin(), all.end(), [](const Stm& s) { return s.key == "fire_only_once" && s.text == "yes"; })) {
        const Id fired = sym_.globalFlags.intern("event fired: " + std::string(ev->id));                 // once in a game, whoever gets it
        no.push_back(emit(Op::JGlob, st, fired));
        emit(Op::SetGlob, st, fired);
    }
    effects(std::move(immediate));
    if (trace) emit(Op::TraceOut, st, o_->code[0].a);
    emit(Op::Ret, st, 1);
    if (!no.empty()) {
        for (const int32_t j : no) patch(j, at());
        emit(Op::Ret, st, 2);
    }
    o_ = outer;
    const int32_t entry = finish(out);
    record(entry, name, "");
    std::vector<int32_t> options, weights;
    std::vector<const pdx::Node*> choices;
    for (const std::string_view part : {"option", "after"})
        for (const Stm& s : all) {
            if (s.key != part || opt_.popups.count(ev->id)) continue;
            bool content = false;
            for (const Stm& k : kids(s)) content = content || (k.key != "name" && k.key != "ai_chance" && k.key != "trigger" && k.key != "highlight");
            if (part == "option") choices.push_back(s.n);
            if (content || part == "option") options.push_back(content ? compileBlock(*s.n, name + ":" + std::string(s.key), ev->file) : NONE);
        }
    const int32_t weigh = choices.size() > 1 ? compileWeights(choices, name + ":ai_chance", ev->file, weights) : NONE;
    EventRec& r = p_.events[static_cast<size_t>(index)];
    r.entry = entry;
    r.choices = static_cast<int32_t>(choices.size());
    r.weigh = weigh;
    r.weights = std::move(weights);
    r.options = std::move(options);
    return entry;
}

// ai_chance = { factor = 30 modifier = { factor = 0.5 conditions } }
int32_t Compiler::compileWeights(const std::vector<const pdx::Node*>& options, const std::string& name, pdx::File* file, std::vector<int32_t>& vars) {
    const Inside inside(in_, place(name, true));
    Out out;
    out.where = name;
    Out* outer = o_;
    o_ = &out;
    const Site st{fileId(file), options[0]->line};
    emit(Op::Nop, st);
    for (size_t i = 0; i < options.size(); ++i) {
        const int32_t w = sym_.vars.intern("option weight " + std::to_string(i + 1));                // set back to 0 when it has been read
        vars.push_back(w);
        emit(Op::SetI, st, w, -1000);
        Stms in, trig;
        collect(*options[i]->block, none_, nullptr, in);
        for (const Stm& s : in) if (s.key == "trigger") for (const Stm& k : kids(s)) trig.push_back(k);
        std::vector<int32_t> no;
        branch(condList(trig, Cond::And), false, no);
        Fx base = 1000;
        const auto factor = [](const Stms& v, Fx d) { for (const Stm& s : v) if (s.key == "factor") fx::parse(s.text, d); return d; };
        for (const Stm& s : in) if (s.key == "ai_chance") {
            const Stms c = kids(s);
            base = factor(c, 1000);
            emit(Op::SetI, st, w, base);
            for (const Stm& m : c) if (m.key == "modifier") {
                Stms cond = kids(m);
                const Fx f = factor(cond, 1000);
                std::erase_if(cond, [](const Stm& x) { return x.key == "factor"; });
                std::vector<int32_t> skip;
                branch(condList(cond, Cond::And), false, skip);
                emit(Op::MulI, st, w, f);
                for (const int32_t j : skip) patch(j, at());
            }
        }
        if (std::none_of(in.begin(), in.end(), [](const Stm& s) { return s.key == "ai_chance"; })) emit(Op::SetI, st, w, base);
        for (const int32_t j : no) patch(j, at());
    }
    emit(Op::Ret, st);
    o_ = outer;
    const int32_t entry = finish(out);
    record(entry, name, "");
    return entry;
}

int32_t Compiler::compileBlock(const pdx::Node& node, const std::string& name, pdx::File* file) {
    const Inside inside(in_, place(name, true));
    Out out;
    out.where = name;
    Out* outer = o_;
    o_ = &out;
    const Site st{fileId(file), node.line};
    emit(Op::Nop, st);
    Stms v;
    collect(*node.block, none_, nullptr, v);
    std::erase_if(v, [](const Stm& s) { return s.key == "name" || s.key == "ai_chance" || s.key == "highlight" || s.key == "trigger"; });
    effects(std::move(v));
    emit(Op::Ret, st);
    o_ = outer;
    const int32_t entry = finish(out);
    record(entry, name, "");
    return entry;
}

void Compiler::compileAll() {
    for (size_t i = 0; i < p_.events.size(); ++i)
        if (p_.events[i].entry < 0) compileEvent(static_cast<int32_t>(i));
}

// ---------------------------------------------------------------------------------------------------- digest

namespace {
constexpr uint64_t P61 = (uint64_t{1} << 61) - 1;
uint64_t mulmod(uint64_t a, uint64_t b) {            // mod 2^61 - 1 without 128-bit types
    const uint64_t al = a & 0xffffffff, ah = a >> 32, bl = b & 0xffffffff, bh = b >> 32;
    const uint64_t ll = al * bl, hh = ah * bh, m1 = ah * bl, m2 = al * bh;
    uint64_t mid = m1 + m2;                          // < 2^62
    uint64_t lo = ll + (mid << 32);
    uint64_t hi = hh + (mid >> 32) + (lo < ll ? 1 : 0);
    uint64_t r = (lo & P61) + ((lo >> 61) | (hi << 3));
    r = (r & P61) + (r >> 61);
    return r == P61 ? 0 : r;
}
uint64_t powmod(uint64_t b, uint64_t e) {
    uint64_t r = 1;
    for (; e; e >>= 1, b = mulmod(b, b)) if (e & 1) r = mulmod(r, b);
    return r;
}
constexpr uint64_t BASE = 1000003;
}  // namespace

void Compiler::join(Digest& a, const Digest& b) {
    a.h = (mulmod(a.h, powmod(BASE, b.len)) + b.h) % P61;
    a.len += b.len;
}

Compiler::Digest Compiler::digestToken(std::string_view t, bool quoted) {
    uint64_t h = 14695981039346656037ull;
    auto add = [&](char c) { h = (h ^ static_cast<uint8_t>(c)) * 1099511628211ull; };
    if (quoted) add('"');
    for (const char c : t) add(c);
    if (quoted) add('"');
    return {h % P61, 1};
}

Compiler::Digest Compiler::digest(const Stms& v, bool) {
    Digest r;
    for (const Stm& s : v) {
        Def* d = s.key.empty() ? nullptr : lib_.def(s.key);
        if (d) {
            lib_.body(*d);
            Env env = s.n->block ? lib_.args(*s.n, *s.env) : Env{};
            std::string key(d->name);
            for (const Arg& a : env) { key += '\x01'; key += std::to_string(a.name); key += '\x02'; key += std::to_string(a.value); }
            auto it = digests_.find(key);
            if (it == digests_.end()) {
                Stms in;
                collect(d->body, keep(std::move(env)), d, in);
                Digest b = digest(in, false);
                if (d->trigger && d->body.size() > 1 && !d->file->path.ends_with("00-triggers.txt")) {
                    Digest wrapped;
                    for (const char* t : {"AND", "=", "{"}) join(wrapped, digestToken(t));
                    join(wrapped, b);
                    join(wrapped, digestToken("}"));
                    b = wrapped;
                }
                it = digests_.emplace(std::move(key), b).first;
            }
            if (s.text == "no") {
                for (const char* t : {"NOT", "=", "{"}) join(r, digestToken(t));
                join(r, it->second);
                join(r, digestToken("}"));
            } else join(r, it->second);
            continue;
        }
        if (!s.key.empty()) {
            join(r, digestToken(s.key));
            const char op = s.n->op;
            join(r, digestToken(op == 'l' ? "<=" : op == 'g' ? ">=" : op == '<' ? "<" : op == '>' ? ">" : op == 'n' ? "!=" : op == 'e' ? "==" : "="));
        }
        if (s.n->block) {
            join(r, digestToken("{"));
            Stms in;
            collect(*s.n->block, *s.env, s.def, in);
            join(r, digest(in, false));
            join(r, digestToken("}"));
        } else join(r, digestToken(s.text, s.n->quoted));
    }
    return r;
}

Compiler::Digest Compiler::digestEvent(std::string_view id) {
    const Event* e = lib_.event(id);
    Digest r;
    if (!e || !e->node || !e->node->block) return r;
    Stms all;
    collect(*e->node->block, none_, nullptr, all);
    for (const Stm& s : all)
        if (s.key == "immediate") {
            const Digest d = digest(kids(s), false);
            join(r, d);
        }
    return r;
}

}  // namespace simlab
