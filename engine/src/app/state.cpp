// Goes on from a saved game: a text file of tools/save_state.py, one fact per line, fields separated by tabs. The first day is built as always (map,
// definitions, what no line mentions), then this replaces the state of the script and the figures of the engine.
//   var ENTITY CODE VALUE      flag ENTITY NAME      mod ENTITY NAME HIDDEN PERMANENT      gflag NAME      target NAME ENTITY
//   prov ID FIELD VALUE        inst ID V V V ...     building ID NAME                      cores ID TAG ...
//   ctry TAG FIELD VALUE       own TAG ID ID ...     reforms TAG NAME ...                  faction TAG NAME VALUE     embraced TAG 0 1 ...
// ENTITY = province id or country tag, VALUE in thousandths, names as the game writes them.
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <sstream>

#include "app/sim.hpp"

namespace simlab {

void Sim::loadState(const std::string& path) {
    std::ifstream in(std::filesystem::path(std::u8string(path.begin(), path.end())), std::ios::binary);
    if (!in) throw Fatal("cannot read the state " + path);
    World& w = world;
    auto entity = [&](const std::string& s) { return s.empty() ? NONE : s[0] >= '0' && s[0] <= '9' ? static_cast<Ent>(std::atoi(s.c_str())) : w.tag(s); };
    auto bad = [&](const std::string& what) { diags.add(Level::Warn, "state: " + what); };
    static const std::pair<const char*, Fx Country::*> FIGURES[] = {
        {"stability", &Country::stability}, {"legitimacy", &Country::legitimacy}, {"horde_unity", &Country::hordeUnity}, {"republican_tradition", &Country::republicanTradition},
        {"devotion", &Country::devotion}, {"meritocracy", &Country::meritocracy}, {"mandate", &Country::mandate}, {"prestige", &Country::prestige}, {"corruption", &Country::corruption},
        {"war_exhaustion", &Country::warExhaustion}, {"absolutism", &Country::absolutism}, {"mercantilism", &Country::mercantilism}, {"innovativeness", &Country::innovativeness},
        {"army_tradition", &Country::armyTradition}, {"navy_tradition", &Country::navyTradition}, {"power_projection", &Country::powerProjection}, {"treasury", &Country::treasury},
        {"manpower", &Country::manpower}, {"papal_influence", &Country::papalInfluence}, {"average_autonomy", &Country::averageAutonomy},
        {"raw_development", &Country::totalDevelopment}};
    static const std::pair<const char*, int32_t Country::*> COUNTS[] = {
        {"government_rank", &Country::rank}, {"adm_tech", &Country::admTech}, {"dip_tech", &Country::dipTech}, {"mil_tech", &Country::milTech},
        {"heavy_ship", &Country::heavyShips}, {"light_ship", &Country::lightShips}, {"galley", &Country::galleys}, {"transport", &Country::transports}};
    static const std::pair<const char*, Fx Province::*> PLACE[] = {
        {"base_tax", &Province::baseTax}, {"base_production", &Province::baseProduction}, {"base_manpower", &Province::baseManpower}, {"local_autonomy", &Province::localAutonomy},
        {"devastation", &Province::devastation}, {"nationalism", &Province::nationalism}, {"unrest", &Province::unrest}};

    for (Country& c : world.country) c.totalDevelopment = -1;                // older state files do not have it: then the sum of the provinces
    // political lines first: a change of the owner moves figures and modifiers, which the later lines set
    std::vector<std::vector<std::string>> lines;
    for (std::string l; std::getline(in, l);) {
        if (!l.empty() && l.back() == '\r') l.pop_back();
        std::vector<std::string> f;
        std::istringstream s(l);
        for (std::string x; std::getline(s, x, '\t');) f.push_back(x);
        if (!f.empty()) lines.push_back(std::move(f));
    }
    machine->reset();
    for (const auto& f : lines) if (f[0] == "own" && f.size() > 1) {
        const Ent c = w.tag(f[1]);
        if (c == NONE) { bad("no country " + f[1]); continue; }
        for (size_t i = 2; i < f.size(); ++i) if (const Ent p = entity(f[i]); p > 0 && p < w.nProv && w.p(p).owner != c) ops->cedeProvince(p, c);
    }
    for (const auto& f : lines) if (f[0] == "own" && f.size() > 1) if (const Ent c = w.tag(f[1]); c != NONE) {
        std::vector<Ent> order;
        for (size_t i = 2; i < f.size(); ++i) order.push_back(entity(f[i]));
        auto& owned = w.c(c).owned;
        if (order.size() != owned.size()) bad(f[1] + " owns another number of provinces");
        else std::copy(order.begin(), order.end(), owned.begin());
    }
    for (const auto& f : lines) {
        const std::string& k = f[0];
        if (f.size() < 2 || k == "own") continue;
        if (k == "gflag") { machine->setGlobalFlag(sym.globalFlags.intern(f[1]), true); continue; }
        const Ent e = entity(k == "target" ? f.back() : f[1]);
        if (e == NONE || e < 0 || e >= w.entities()) { bad("no such place or country: " + f[1]); continue; }
        const auto value = [&](size_t i) { return i < f.size() ? static_cast<Fx>(std::strtoll(f[i].c_str(), nullptr, 10)) : 0; };
        if (k == "target") machine->setGlobalTarget(f[1], e);
        else if (k == "var") { machine->setVar(e, sym.vars.intern(f[2]), value(3)); }
        else if (k == "flag") machine->setFlag(e, f[2]);
        else if (k == "mod") machine->putModifier(e, f[2], value(3) != 0, value(4) != 0);
        else if (w.isProvince(e)) {
            Province& p = w.p(e);
            if (k == "inst") { for (size_t i = 0; i < p.institutions.size() && i + 2 < f.size(); ++i) p.institutions[i] = value(i + 2); }
            else if (k == "building") { if (const Id b = w.buildings.find(f[2]); b != NONE) p.buildings[static_cast<size_t>(b)] = 1; }
            else if (k == "cores") { p.cores.clear(); for (size_t i = 2; i < f.size(); ++i) if (const Ent c = w.tag(f[i]); c != NONE) p.cores.push_back(c); }
            else if (k == "prov" && f.size() > 3) {
                const std::string& what = f[2];
                if (what == "controller") p.controller = f[3] == "---" ? NONE : w.tag(f[3]);
                else if (what == "trade_goods") p.tradeGood = w.tradeGoods.find(f[3]);
                else if (what == "culture") p.culture = w.cultures.find(f[3]);
                else if (what == "religion") p.religion = w.religions.find(f[3]);
                else for (const auto& [n, field] : PLACE) if (what == n) p.*field = value(3);
            }
        } else {
            Country& c = w.c(e);
            if (k == "reforms") {
                std::vector<Id> r;
                for (size_t i = 2; i < f.size(); ++i) if (const Id x = w.reforms.find(f[i]); x != NONE) r.push_back(x);
                ops->setReforms(e, r);
            } else if (k == "faction" && f.size() > 3) { if (const Id x = w.factions.find(f[2]); x != NONE) c.factionInfluence[static_cast<size_t>(x)] = value(3); }
            else if (k == "embraced") { for (size_t i = 0; i < c.embraced.size() && i + 2 < f.size(); ++i) c.embraced[i] = value(i + 2) != 0; }
            else if (k == "ctry" && f.size() > 3) {
                const std::string& what = f[2];
                if (what == "capital") ops->setCapital(e, entity(f[3]));
                else if (what == "top_faction") c.topFaction = w.factions.find(f[3]);
                else {
                    for (const auto& [n, field] : FIGURES) if (what == n) c.*field = value(3);
                    for (const auto& [n, field] : COUNTS) if (what == n) c.*field = static_cast<int32_t>(value(3) / 1000);
                }
            }
        }
    }
    ++w.epoch;
    ops->recompute();
}

}  // namespace simlab
