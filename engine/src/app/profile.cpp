#include "app/profile.hpp"

#include <cstdio>
#include <set>

#include "app/json.hpp"

namespace simlab {

Profiler::Profiler(Sim& s, int32_t skip) : s_(s), skip_(skip) {}

void Profiler::run() {
    s_.prepare();
    Machine& m = *s_.machine;
    m.profile = true;
    const auto name = [&](int32_t event) { return s_.program.events[static_cast<size_t>(event)].id; };
    Phase phase = Start, last = Start;               // Finalise sets up a lot when it runs for the first time: the second time counts
    m.work.onEvent = [&](int32_t event, int32_t by, bool begin) {
        const std::string id = name(event), up = by == NONE ? "" : name(by);
        if (up != Sim::LOOP && up != Sim::FINAL) return;
        if (begin) phase = up == Sim::FINAL ? last : s_.iteration() < skip_ ? Start : Year;          // the last event of an iteration ends in the next one
        harvest(phase, begin ? up : id);
        if (!begin) ++parts_[phase][id].n;
    };
    s_.run();
    harvest(Start, Sim::FINAL);
    last = Final;
    s_.finaliseAgain();
    harvest(Final, Sim::FINAL);
    years_ = s_.iteration() - skip_;
}

void Profiler::harvest(Phase phase, const std::string& part) {
    Machine& m = *s_.machine;
    const Program& p = s_.program;
    std::vector<Count> places(p.places.size());
    auto& calls = parts_[phase][part].calls;
    const auto add = [](Work::Sum& a, const Work::Sum& b) { for (size_t i = 0; i < a.size(); ++i) a[i] += b[i]; };
    const auto def = [&](int32_t place) { return p.places[static_cast<size_t>(place)].def; };
    for (const auto& [at, sum] : m.work.inside) {
        const Ins& i = p.code[static_cast<size_t>(at)];
        const int32_t place = p.sites[static_cast<size_t>(at)].in, entry = i.op == Op::Call ? i.a : i.op == Op::Event ? p.events[static_cast<size_t>(i.a)].entry : NONE;
        add(places[static_cast<size_t>(place)].all, sum);
        if (entry == NONE) continue;                 // an effect with an on_action
        int32_t to = p.sites[static_cast<size_t>(entry)].in;
        while (p.places[static_cast<size_t>(to)].up >= 0) to = p.places[static_cast<size_t>(to)].up;
        Count& c = calls[{def(place), def(to)}];
        c.n += m.hits[static_cast<size_t>(at)];
        add(c.all, sum);
    }
    m.work.inside.clear();
    for (size_t i = 0; i < m.hits.size(); ++i) {
        const uint64_t n = m.hits[i];
        if (!n) continue;
        m.hits[i] = 0;
        Count& c = places[static_cast<size_t>(p.sites[i].in)];
        if (const uint8_t k = m.work.kinds[i]; k != Work::None) c.own[k] += n;
        if (p.code[i].op == Op::Nop && p.code[i].x == 1) c.n += n;
        c.own[Work::Modifier] += m.work.changed[i];
        c.own[Work::Idle] -= m.work.changed[i];
        m.work.changed[i] = 0;
    }
    auto& defs = parts_[phase][part].defs;
    for (size_t i = 0; i < places.size(); ++i) {
        const Count& c = places[i];
        Work::Sum with = c.own;
        add(with, c.all);
        if (with == Work::Sum{} && !c.n) continue;
        Count& d = defs[p.places[i].def];
        d.n += c.n;
        add(d.own, c.own);
        std::set<int32_t> seen;                      // pasted definitions up to the function; the function counts its calls itself
        if (p.places[i].up >= 0) calls[{def(p.places[i].up), p.places[i].def}].n += c.n;
        for (Place at = p.places[i]; at.up >= 0; at = p.places[static_cast<size_t>(at.up)]) {
            if (seen.insert(at.def).second) add(defs[at.def].all, with);
            add(calls[{def(at.up), at.def}].all, with);
        }
    }
    for (const auto& [place, f] : m.work.funcs) {
        Count& d = defs[p.places[static_cast<size_t>(place)].def];
        d.n += f.entered;
        add(d.all, f.all);
    }
    m.work.funcs.clear();
}

std::string Profiler::text(const std::string& version) const {
    const auto number = [](uint64_t n, uint64_t per) {
        char b[32];
        std::snprintf(b, sizeof b, "%.10g", static_cast<double>(n) / static_cast<double>(per));
        return std::string(b);
    };
    static const char* const names[] = {"start", "year", "final"};
    std::string r = "{\"format\":1,\"engine\":" + json::quote(version) + ",\"years\":" + std::to_string(years_) + ",\"kinds\":[";
    for (int k = 0; k < Work::KINDS; ++k) r += (k ? ",\"" : "\"") + std::string(Work::name(k)) + "\"";
    r += "]";
    for (int ph = 0; ph < PHASES; ++ph) {
        const uint64_t per = ph == Year ? static_cast<uint64_t>(std::max(years_, 1)) : 1;
        r += std::string(",\n\"") + names[ph] + "\":{";
        bool firstPart = true;
        for (const auto& [part, x] : parts_[ph]) {
            r += (firstPart ? "\n" : ",\n") + json::quote(part) + ":{\"n\":" + number(x.n, per) + ",\"defs\":{";
            firstPart = false;
            bool first = true;
            for (const auto& [def, c] : x.defs) {
                r += (first ? "\n" : ",\n") + json::quote(s_.program.placeNames[static_cast<size_t>(def)]) + ":[" + number(c.n, per);
                first = false;
                for (const Work::Sum* s : {&c.own, &c.all}) {
                    r += ",[";
                    for (size_t k = 0; k < s->size(); ++k) r += (k ? "," : "") + number((*s)[k], per);
                    r += "]";
                }
                r += "]";
            }
            r += "},\"calls\":[";
            first = true;
            for (const auto& [e, c] : x.calls) {
                r += (first ? "\n[" : ",\n[") + json::quote(s_.program.placeNames[static_cast<size_t>(e.first)]) + "," + json::quote(s_.program.placeNames[static_cast<size_t>(e.second)]) + "," + number(c.n, per) + ",[";
                first = false;
                for (size_t k = 0; k < c.all.size(); ++k) r += (k ? "," : "") + number(c.all[k], per);
                r += "]]";
            }
            r += "]}";
        }
        r += "}";
    }
    return r + "}\n";
}

}  // namespace simlab
