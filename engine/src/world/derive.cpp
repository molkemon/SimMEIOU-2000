// What the engine derives from the history before any script runs (B-start-state.md sections 2-4)
#include <algorithm>
#include <chrono>
#include <future>

#include "start.hpp"

namespace world {

namespace {

template <class T> bool has(const std::vector<T>& v, const T& x) { return std::find(v.begin(), v.end(), x) != v.end(); }

// Country triggers of the idea groups and province triggers of the institutions. Unknown ones are false and reported.
struct Triggers {
    Start& s;
    const std::vector<std::pair<Sym, int>>* picked = nullptr;      // idea groups taken so far
    int depth = 0;
    bool vars = false;                                             // check_key sees the variables of the history
    bool late = false;                                             // after the start steps: absolutism, the country's own keys, its kind of government
    bool missed = false;                                           // a trigger was not understood

    bool miss(std::string_view k) { missed = true; s.unknown_triggers[std::string(k)]++; return false; }
    bool logic(std::string_view k, const Block& b, bool& r, const auto& all, const auto& one) {
        if (k == "AND") r = all(b);
        else if (k == "OR") { r = false; for (const Node& n : b) if (n.has_key && one(b, n)) { r = true; break; } }
        else if (k == "NOT") { r = true; for (const Node& n : b) if (n.has_key && one(b, n)) { r = false; break; } }   // none of them
        else return false;
        return true;
    }
    bool all(const Block& b, const Country& c) { for (const Node& n : b) if (n.has_key && !one(b, n, c)) return false; return true; }
    bool one(const Block& p, const Node& n, const Country& c) {
        std::string_view k = n.key, v = n.val; bool r, yes = v == "yes"; int x = 0;
        if (logic(k, p.of(n), r, [&](const Block& b) { return all(b, c); }, [&](const Block& b, const Node& m) { return one(b, m, c); })) return r;
        const Defs& D = s.defs; Sym y = s.syms.find(v);
        auto lookup = [&](const Table<Sym>& t, Sym a) { auto g = t.get(a); return g && *g == y; };
        if (k == "always") return yes;
        if (k == "tag") return c.tag == y;
        if (k == "primary_culture") return c.primary_culture == y;
        if (k == "culture_group") return lookup(D.culture_group, c.primary_culture);
        if (k == "religion") return c.religion == y;
        if (k == "religion_group") return lookup(D.religion_group, c.religion);
        if (k == "government") return late ? kind(c) == v : c.government == y;
        if (late && k == "absolutism") return whole(v, x) && c.absolutism >= x * 1000;
        if (late && (k == "check_key" || k == "is_key_equal") && p.of(n).find("value")) {
            const Sym key = s.syms.find(p.of(n).get("lhs")); int32_t a = 0;
            for (auto& e : c.vars) if (e.key == key) a = e.value;
            const int32_t b = fixed(p.of(n).get("value"));
            return k == "check_key" ? a >= b : a == b;
        }
        if (k == "technology_group") return c.tech_group == y;
        if (k == "government_rank") return whole(v, x) && std::max(1, c.government_rank) >= x;
        if (k == "has_country_flag") return has(c.flags, y);
        if (k == "has_reform") return has(c.reform_stack, y);
        if (k == "has_government_attribute") return has(c.government_attributes, y);
        if (k == "is_nomad") return c.is_nomad == yes;
        if (k == "is_tribal") return c.is_tribal == yes;
        if (k == "exists") { if (yes || v == "no") return c.exists == yes; const Country* o = s.countries.get(y); return o ? o->exists : c.exists; }
        if (k == "is_colonial_nation" || k == "is_client_nation" || k == "is_former_colonial_nation" || k == "is_revolutionary") return !yes;
        if (k == "is_subject") return (c.overlord >= 0) == yes;
        if (k == "has_idea_group") { if (picked) for (auto& g : *picked) if (g.first == y) return true; return false; }
        if (k == "num_of_ports") { int q = 0; for (int i : c.owned) q += s.map.provinces[(size_t)i].has_port; return whole(v, x) && q >= x; }
        if (k == "num_of_cities") return whole(v, x) && (int)c.owned.size() >= x;
        if (k == "adm_tech") return whole(v, x) && c.adm_tech >= x;
        if (k == "dip_tech") return whole(v, x) && c.dip_tech >= x;
        if (k == "mil_tech") return whole(v, x) && c.mil_tech >= x;
        if (k == "is_year") return whole(v, x) && s.date.y >= x;
        if (k == "total_development") { int64_t q = 0; for (int i : c.owned) { const Province& o = s.provinces[(size_t)i]; q += o.base_tax + o.base_production + o.base_manpower; } return whole(v, x) && q >= x * int64_t{1000}; }
        if (k == "is_subject_of_type") return c.subject_type == y;
        if (k == "capital_scope") {
            if (c.capital <= 0 || c.capital >= s.map.max_provinces) return false;
            const MapProvince& q = s.map.provinces[(size_t)c.capital]; Block b = p.of(n);
            if (vars) return all(b, c.capital);
            for (const Node& m : b) if (m.has_key) {
                Sym w = s.syms.find(m.val);
                bool ok = m.key == "continent" ? q.continent == w : m.key == "region" ? q.region == w : m.key == "area" ? q.area == w
                        : m.key == "superregion" ? q.superregion == w : m.key == "colonial_region" ? q.colonial_region == w : miss(m.key);
                if (!ok) return false;
            }
            return true;
        }
        if (yes || v == "no") if (const Block* b = D.scripted_triggers.get(s.syms.find(k))) {
            if (depth > 50) return miss("(scripted trigger calls itself)");
            ++depth; bool a = all(*b, c); --depth;
            return a == yes;
        }
        return miss(k);
    }
    // what `government = X` answers while the game runs: the attributes of the reforms decide (simlab::governmentOf)
    std::string_view kind(const Country& c) const {
        static constexpr std::string_view names[][2] = {{"dictatorship", "dictatorship"}, {"republic", "republic"}, {"religion", "theocracy"}, {"tribal", "tribal"}, {"monarchy", "monarchy"}, {"native_mechanic", "native"}};
        for (const auto& [a, name] : names)
            if (Sym y = s.syms.find(a); y > 0 && has(c.government_attributes, y)) return name;
        return {};
    }
    // 1 holds, 0 does not, -1 cannot be decided here
    int decide(const Block& b, const Country& c, char op = '&') {      // & all, | any, ! none
        int r = 1;
        if (op == '|') r = 0;
        for (const Node& n : b) if (n.has_key && n.key != "tooltip") {
            int x;
            if (n.key == "AND" || n.key == "custom_trigger_tooltip" || n.key == "hidden_trigger") x = decide(b.of(n), c);
            else if (n.key == "OR") x = decide(b.of(n), c, '|');
            else if (n.key == "NOT") x = decide(b.of(n), c, '!');
            else if (const Block* t = late && !n.block && n.val == "yes" && depth < 50 ? s.defs.scripted_triggers.get(s.syms.find(n.key)) : nullptr) { ++depth; x = decide(*t, c); --depth; }
            else {
                auto before = s.unknown_triggers;
                missed = false; x = one(b, n, c);
                if (missed) { x = -1; s.unknown_triggers = std::move(before); }
            }
            if (op == '!' && x >= 0) x = !x;
            if (op == '|') { if (x == 1) return 1; if (x < 0) r = -1; }
            else { if (x == 0) return 0; if (x < 0) r = -1; }
        }
        return r;
    }
    bool weight(const Block& b, const Country& c) {               // ai_will_do is not zero
        if (!b) return true;
        if (is_zero_number(b.get("factor", "1"))) return false;
        for (const Node& n : b) if (n.key == "modifier" && n.block) {
            Block m = b.of(n); bool ok = true;
            for (const Node& t : m) if (t.has_key && t.key != "factor" && !one(m, t, c)) { ok = false; break; }
            if (ok && is_zero_number(m.get("factor", "1"))) return false;
        }
        return true;
    }

    bool all(const Block& b, int i) { for (const Node& n : b) if (n.has_key && !one(b, n, i)) return false; return true; }
    bool one(const Block& p, const Node& n, int i) {
        std::string_view k = n.key, v = n.val; bool r, yes = v == "yes"; int x = 0;
        if (logic(k, p.of(n), r, [&](const Block& b) { return all(b, i); }, [&](const Block& b, const Node& m) { return one(b, m, i); })) return r;
        const Province& q = s.provinces[(size_t)i]; const MapProvince& m = s.map.provinces[(size_t)i]; const Defs& D = s.defs; Sym y = s.syms.find(v);
        auto lookup = [&](const Table<Sym>& t, Sym a) { auto g = t.get(a); return g && *g == y; };
        if (k == "always") return yes;
        if (k == "is_year") return whole(v, x) && s.date.y >= x;
        if (k == "area") return m.area == y;
        if (k == "region") return m.region == y;
        if (k == "superregion") return m.superregion == y;
        if (k == "continent") return m.continent == y;
        if (k == "province_id") return whole(v, x) && i == x;
        if (k == "owned_by") return q.owner == y;
        if (k == "culture") return q.culture == y;
        if (k == "culture_group") return lookup(D.culture_group, q.culture);
        if (k == "religion") return q.religion == y;
        if (k == "religion_group") return lookup(D.religion_group, q.religion);
        if (k == "has_port") return m.has_port == yes;
        if (k == "province_group") return has(m.groups, y);
        if (k == "check_key" && p.of(n).find("value")) {
            if (vars) { Sym key = s.syms.find(p.of(n).get("lhs")); int32_t a = 0; for (auto& e : q.vars) if (e.key == key) a = e.value; return a >= fixed(p.of(n).get("value")); }
            // these blocks are evaluated before the history sets any variable (27 capitals with Prov_TRPow >= 12 have Legalism)
            return 0 >= fixed(p.of(n).get("value"));
        }
        return miss(k);
    }
};

// every_owned_province order: the undated owners of all provinces in id order, then province by province its dated owner
// changes; a gained province goes to the end of the new owner's list
void replay_owners(Start& s) {
    std::vector<Sym> cur(s.provinces.size());
    for (int pass = 0; pass < 2; ++pass)
        for (size_t i = 1; i < s.provinces.size(); ++i) {
            std::vector<OwnerChange> ev;
            for (auto& e : s.provinces[i].owner_history) if ((e.date == Date{}) == (pass == 0)) ev.push_back(e);
            for (auto& e : ev) {
                if (cur[i] == e.owner) continue;
                if (Country* o = s.countries.get(cur[i]); o && cur[i]) o->owned.erase(std::find(o->owned.begin(), o->owned.end(), (int)i));
                cur[i] = e.owner;
                if (Country* o = s.countries.get(e.owner); o && e.owner) o->owned.push_back((int)i);
            }
        }
}

void find_problems(Start& s) {
    const Defs& D = s.defs;
    std::set<Sym> keys;
    for (auto& [k, v] : s.keys) { Sym y = s.syms.find(k); if (y > 0) keys.insert(y); }
    auto bad = [&](const char* what, Sym x) { s.problems[std::string("undefined ") + what + " " + to_utf8(s.str(x))]++; };
    auto mod = [&](Sym m) { if (D.event_modifiers.find(m) < 0 && D.static_modifiers.find(m) < 0) bad("modifier", m); };
    const Sym unknown = s.syms.find("unknown");
    for (auto& p : s.provinces) if (p.in_history) {
        for (auto& m : p.modifiers) mod(m.name);
        for (auto& v : p.vars) if (!keys.count(v.key)) bad("key", v.key);
        if (p.culture && p.culture != unknown && D.culture_group.find(p.culture) < 0) bad("culture", p.culture);
        if (p.religion && p.religion != unknown && D.religion_group.find(p.religion) < 0) bad("religion", p.religion);
        if (p.trade_goods && p.trade_goods != unknown && D.trade_goods.find(p.trade_goods) < 0) bad("trade_goods", p.trade_goods);
        for (Sym t : p.cores) if (t && s.countries.find(t) < 0) bad("tag", t);
        for (Sym t : {p.owner, p.controller}) if (t && s.countries.find(t) < 0) bad("tag", t);
    }
    for (auto& c : s.countries.data) {
        for (auto& m : c.modifiers) mod(m.name);
        for (auto& v : c.vars) if (!keys.count(v.key)) bad("key", v.key);
        for (Sym r : c.reforms) if (D.reforms.find(r) < 0) bad("reform", r);
    }
    for (size_t i = 1; i < s.map.provinces.size(); ++i) if (s.map.provinces[i].pixels) {
        const MapProvince& m = s.map.provinces[i];
        if (m.kind == Kind::land && (!m.area || !m.region || !m.superregion || !m.continent)) s.problems["land province without area, region, superregion or continent"]++;
    }
}

}  // namespace

int decide(Start& s, const Block& trigger, const Country& c, bool late) { Triggers t{s}; t.vars = true; t.late = late; return t.decide(trigger, c); }

void derive(const Files&, Start& s, const Inputs& in) {
    Defs& D = s.defs; auto& C = s.countries.data;
    replay_owners(s);
    for (auto& c : C) { c.exists = !c.owned.empty(); c.history_cultures = (int)c.accepted_cultures.size(); }
    const Sym REB = s.sym("REB");
    for (size_t i = 1; i < s.provinces.size(); ++i) if (Province& p = s.provinces[i]; p.in_history) {
        p.is_city = p.owner != 0;
        if (int k = s.country(p.controller); k >= 0) C[(size_t)k].controlled.push_back((int)i);
        for (Sym t : p.cores) if (int k = s.country(t); k >= 0) C[(size_t)k].core_of.push_back((int)i);
        p.occupied_by_rebels = p.owner && p.controller == REB;
    }
    auto owner_of = [&](int i) { return i > 0 && i < (int)s.provinces.size() ? s.provinces[(size_t)i].owner : 0; };
    for (int i : in.islands) if (i > 0 && i < s.map.max_provinces) s.map.provinces[(size_t)i].is_island = true;
    for (auto& [i, name] : in.terrain) if (i > 0 && i < s.map.max_provinces && s.map.provinces[(size_t)i].terrain_from_bitmap) s.map.provinces[(size_t)i].terrain = s.sym(name);

    for (auto& c : C) {
        c.history_capital = c.capital;
        auto it = in.capitals.find(s.str(c.tag));
        int moved = it == in.capitals.end() ? 0 : it->second;
        if (!c.capital || (owner_of(c.capital) == c.tag && !moved)) continue;
        if (moved && (!c.exists || owner_of(moved) == c.tag)) { c.capital = moved; c.capital_rule = "input"; }
        else if (c.exists && owner_of(c.capital) != c.tag) {
            auto rank = [&](int i) { const Province& p = s.provinces[(size_t)i]; return std::array<int64_t, 3>{p.culture == c.primary_culture, (int64_t)p.base_tax + p.base_production + p.base_manpower, -i}; };
            c.capital = *std::max_element(c.owned.begin(), c.owned.end(), [&](int a, int b) { return rank(a) < rank(b); });
            c.capital_rule = "GUESS";
            s.problems["capital of " + s.str(c.tag) + " guessed: " + std::to_string(c.capital)]++;
        }
    }
    const Sym vassal = s.sym("vassal"), uni = s.sym("union"), march = s.sym("march"), dep = s.sym("dependency"), pu = s.sym("personal_union"), alliance = s.sym("alliance"), marriage = s.sym("royal_marriage");
    for (auto& r : s.relations) {
        int a = s.country(r.first), b = s.country(r.second);
        if (a < 0 || b < 0 || !C[(size_t)a].exists || !C[(size_t)b].exists) continue;
        if (r.kind == dep || r.kind == vassal || r.kind == uni || r.kind == march) {
            C[(size_t)a].subjects.push_back(b); C[(size_t)b].overlord = a;
            C[(size_t)b].subject_type = r.subject_type ? r.subject_type : r.kind == vassal ? vassal : r.kind == uni ? pu : r.kind == march ? march : 0;
        } else if (r.kind == alliance) {
            C[(size_t)a].allies.push_back(b); C[(size_t)b].allies.push_back(a);
        } else if (r.kind == marriage) for (int k : {a, b}) C[(size_t)k].start_prestige += 3000;
    }
    if (const int k = s.country(s.emperor); k >= 0) C[(size_t)k].start_prestige += 18000;                 // BOH; why is unknown
    for (size_t i = 1; i < s.provinces.size(); ++i)                          // -5 for a province in the hands of rebels (KOR 2, CMN, YUE, SDB 1)
        if (const auto& p = s.provinces[i]; p.occupied_by_rebels) if (const int k = s.country(p.owner); k >= 0) C[(size_t)k].start_prestige -= 5000;
    for (auto& r : s.relations) if (r.league) {                             // only free countries of a single province are members (not MAG, MKL, LUN)
        const int a = s.country(r.first), b = s.country(r.second);
        if (a < 0 || b < 0 || !C[(size_t)a].exists || !C[(size_t)b].exists || C[(size_t)a].overlord >= 0 || C[(size_t)b].overlord >= 0 || C[(size_t)b].owned.size() != 1) continue;
        C[(size_t)a].league += C[(size_t)a].league ? 1 : 2; C[(size_t)a].in_league = C[(size_t)b].in_league = true;
    }
    for (auto& w : s.wars) {
        for (auto* v : {&w.attackers, &w.defenders})
            v->erase(std::remove_if(v->begin(), v->end(), [&](Sym t) { int k = s.country(t); return k < 0 || !C[(size_t)k].exists; }), v->end());
        w.active = !w.attackers.empty() && !w.defenders.empty();
        if (w.active) for (auto* v : {&w.attackers, &w.defenders}) for (Sym t : *v) C[(size_t)s.country(t)].at_war = true;
    }
    // The autonomy a new game gives every province (save of the first day, 2,900 provinces without an exception): by culture, religion group and
    // cores. A culture the history accepts counts even when it is over the limit and dropped below. A value of the history file replaces all of it.
    for (auto& c : C) for (int i : c.owned) {
        Province& p = s.provinces[(size_t)i];
        if (p.local_autonomy) continue;
        const bool core = has(p.cores, c.tag);
        const Sym *mine = D.religion_group.get(c.religion), *theirs = D.religion_group.get(p.religion);
        const Sym *group = D.culture_group.get(c.primary_culture), *other = D.culture_group.get(p.culture);
        const bool accepted = has(c.accepted_cultures, p.culture) || ((c.government_rank >= 6 || c.tag == s.emperor) && group && other && *group == *other);      // an empire accepts its group
        p.local_autonomy = 2000 * (int32_t)(p.cores.size() - (core ? 1 : 0)) + (core ? 0 : 30000)
                         + (p.culture == c.primary_culture ? 0 : accepted ? 5000 : 10000) + (mine && theirs && *mine == *theirs ? 0 : 10000);
    }
    const Sym nomad = s.sym("nomad"), monarchy = s.sym("monarchy"), republic = s.sym("republic"), devotion = s.sym("has_devotion"), tribal = s.sym("tribal");
    for (auto& c : C) {
        std::sort(c.subjects.begin(), c.subjects.end());                 // every_subject_country: country order
        const int* lvl = D.tech_start_level.get(c.tech_group); int l = lvl && c.tech_group ? *lvl : 0;
        c.adm_tech = l + c.techs[0]; c.dip_tech = l + c.techs[1]; c.mil_tech = l + c.techs[2];
        if (auto it = in.cultures_dropped.find(s.str(c.tag)); it != in.cultures_dropped.end() && c.exists)
            c.accepted_cultures.resize((size_t)std::max(0, (int)c.accepted_cultures.size() - it->second));
        if (const Government* g = c.government ? D.governments.get(c.government) : nullptr) {
            std::vector<Sym> slot(g->levels.size()), extra;              // one reform per level, the last one added wins
            for (Sym r : c.reforms) {
                int at = -1;
                for (size_t k = 0; k < g->levels.size(); ++k) if (has(g->levels[k], r)) at = (int)k;
                if (at >= 0) slot[(size_t)at] = r; else if (!has(extra, r)) extra.push_back(r);
            }
            c.reform_stack.push_back(g->basic_reform);
            c.reform_stack.insert(c.reform_stack.end(), slot.begin(), slot.end());
            c.reform_stack.insert(c.reform_stack.end(), extra.begin(), extra.end());
        }
        auto attributes = [&] {
            auto& att = c.government_attributes;
            att.clear();
            for (Sym r : c.reform_stack) if (const Block* b = r ? D.reforms.get(r) : nullptr) {
                std::unordered_map<std::string_view, bool> on;           // the last entry of a name counts
                for (const Node& n : *b) if (n.has_key && !n.block) on[n.key] = n.val == "yes";
                for (auto& [k, y] : on) if (y && !has(att, s.sym(k))) att.push_back(s.sym(k));
            }
            std::sort(att.begin(), att.end(), [&](Sym a, Sym b) { return s.str(a) < s.str(b); });
            c.is_nomad = has(att, nomad); c.is_tribal = c.government == tribal;
        };
        attributes();
        // The game takes away a reform whose potential or trigger does not hold (Pol_Identity1 and 2 of settled tribes: NM_Ratio of the
        // capital; Horde_Monarchy of CHU, which is not one of its tags)
        if (c.exists) {
            Triggers V{s}; V.vars = true;
            bool lost = false;
            for (size_t k = 1; k < c.reform_stack.size(); ++k) if (const Block* b = c.reform_stack[k] ? D.reforms.get(c.reform_stack[k]) : nullptr)
                if (Block tr = b->sub("trigger"), po = b->sub("potential"); (tr && V.decide(tr, c) == 0) || (po && V.decide(po, c) == 0)) { c.lost_reforms.push_back(c.reform_stack[k]); c.reform_stack[k] = 0; lost = true; }
            if (lost) attributes();
        }
        auto& att = c.government_attributes;
        if (c.is_nomad || !has(att, monarchy)) c.scalars.legitimacy = 0; // only the value its government uses exists
        if (!c.is_nomad) c.scalars.horde_unity = 0;
        if (!has(att, republic)) c.scalars.republican_tradition = 0;
        if (!has(att, devotion)) c.scalars.devotion = 0;
    }

    // ideas: the first free group whose trigger holds; then one historical group per slot
    Triggers T{s};
    const Sym def = s.sym("default_ideas");
    std::vector<std::vector<std::pair<Sym, int>>> ideas(C.size());
    for (size_t ci = 0; ci < C.size(); ++ci) {
        Country& c = C[ci];
        if (!c.government) continue;
        Sym nat = def;
        for (size_t g = 0; g < D.idea_groups.size(); ++g) {
            const IdeaGroup& G = D.idea_groups.data[g];
            if (G.free && D.idea_groups.names[g] != def && G.trigger && T.all(G.trigger, c)) { nat = D.idea_groups.names[g]; break; }
        }
        size_t slots = 0;
        for (int lv : D.idea_slot_techs) slots += lv <= c.adm_tech;
        std::vector<Sym> left, own;
        for (Sym g : c.historical_idea_groups) if (D.idea_groups.find(g) >= 0 && !has(left, g)) left.push_back(g);
        while (!left.empty() && own.size() < slots) {
            std::vector<std::pair<Sym, int>> now;
            for (Sym g : own) now.push_back({g, 7});
            T.picked = &now;
            Sym pick = left[0];
            for (Sym g : left) {
                const IdeaGroup& G = *D.idea_groups.get(g);
                if ((!G.trigger || T.all(G.trigger, c)) && T.weight(G.ai_will_do, c) &&
                    std::none_of(own.begin(), own.end(), [&](Sym o) { return D.idea_groups.get(o)->category == G.category; })) { pick = g; break; }
            }
            T.picked = nullptr;
            own.push_back(pick); left.erase(std::find(left.begin(), left.end(), pick));
        }
        // 7 at tech 6, 11 at tech 8, all 14 from 11 on (observed; 2 per tech level in between assumed)
        int total = std::max(0, 2 * c.adm_tech - 5);
        const IdeaGroup* N = D.idea_groups.get(nat);
        ideas[ci].push_back({nat, total >= 7 && N ? (int)N->ideas.size() : 0});
        for (Sym g : own) { ideas[ci].push_back({g, std::min(7, total)}); total -= std::min(7, total); }
    }
    for (size_t ci = 0; ci < C.size(); ++ci) {
        C[ci].ideas = std::move(ideas[ci]);
        if (C[ci].government) C[ci].scalars.prestige = std::clamp(C[ci].scalars.prestige + 2000 * C[ci].history_cultures + C[ci].start_prestige, -100000, 100000);
    }
    for (size_t i = 1; i < s.provinces.size(); ++i) if (s.provinces[i].in_history && s.map.provinces[i].kind == Kind::land)
        for (size_t k = 0; k < D.institutions.size(); ++k) {
            Block h = D.institutions.data[k].sub("history");
            if (h && !h.empty() && T.all(h, (int)i)) s.provinces[i].institutions.push_back(D.institutions.names[k]);
        }

    // a country has embraced what is present in provinces with a tenth of its development (719 of 719 countries)
    for (auto& c : C) {
        auto dev = [&](int i) { const Province& p = s.provinces[(size_t)i]; return (int64_t)p.base_tax + p.base_production + p.base_manpower; };
        int64_t total = 0;
        for (int i : c.owned) total += dev(i);
        for (Sym n : D.institutions.names) {
            int64_t with = 0; bool some = false;
            for (int i : c.owned) if (has(s.provinces[(size_t)i].institutions, n)) { with += dev(i); some = true; }
            if (some && 10 * with >= total) c.embraced.push_back(n);
        }
    }

    auto put = [&](int i, Sym MapProvince::*m, Sym v, bool first) { if (i > 0 && i < s.map.max_provinces) { Sym& x = s.map.provinces[(size_t)i].*m; if (!first || !x) x = v; } };
    for (size_t k = 0; k < D.trade_nodes.size(); ++k) for (int i : D.trade_nodes.data[k].members) put(i, &MapProvince::trade_node, D.trade_nodes.names[k], true);
    for (size_t k = 0; k < D.colonial_regions.size(); ++k) for (int i : D.colonial_regions.data[k]) put(i, &MapProvince::colonial_region, D.colonial_regions.names[k], false);
    for (size_t k = 0; k < D.trade_companies.size(); ++k) for (int i : D.trade_companies.data[k]) put(i, &MapProvince::trade_company_region, D.trade_companies.names[k], false);
    find_problems(s);
}

// The last value of a define: common/defines.lua, then common/defines/*.lua (vanilla's, then the mod's)
struct Defines {
    std::vector<std::string> text;
    explicit Defines(const Files& f) {
        if (f.has("common/defines.lua")) text.push_back(f.text("common/defines.lua"));
        for (auto& b : {f.vanilla(), f.src()}) for (auto& p : lua_files(b + "/common/defines")) text.push_back(read_file(p));
    }
    std::string get(std::string_view name) const {                     // text after "NAME =", quotes removed; "" = not there
        std::string r;
        for (auto& t : text) for (size_t at = 0; (at = t.find(name, at)) != std::string::npos; ++at) {
            size_t b = t.rfind('\n', at); b = b == std::string::npos ? 0 : b + 1;
            std::string_view pre = std::string_view(t).substr(b, at - b);
            if (pre.find("--") != std::string_view::npos) continue;                      // a comment
            if (!pre.empty() && (pre.back() == '_' || (pre.back() >= '0' && pre.back() <= '9') || ((pre.back() | 32) >= 'a' && (pre.back() | 32) <= 'z'))) continue;
            size_t q = at + name.size();
            while (q < t.size() && (t[q] == ' ' || t[q] == '\t')) ++q;
            if (q >= t.size() || t[q] != '=') continue;
            for (++q; q < t.size() && (t[q] == ' ' || t[q] == '\t' || t[q] == '"');) ++q;
            size_t e = q;
            while (e < t.size() && std::string_view(" \t\r\n\",-").find(t[e]) == std::string_view::npos) ++e;
            if (e == q && t[q] == '-') { ++e; while (e < t.size() && t[e] >= '0' && t[e] <= '9') ++e; }
            r = t.substr(q, e - q);
        }
        return r;
    }
};

std::unique_ptr<Start> load_start(const Files& f, const Inputs& in, Date date) {
    auto s = std::make_unique<Start>();
    s->inputs = in;
    const Defines defs(f);
    s->date = date;
    if (date == Date{} && !parse_date(defs.get("START_DATE"), s->date)) { s->date = {1356, 12, 31}; s->problems["START_DATE not found in common/defines, 1356.12.31 taken"]++; }
    auto number = [&](const char* name, int32_t& v) { auto x = defs.get(name); if (!x.empty()) v = fixed(x); };
    number("OVERSEAS_DISTANCE", s->overseas_distance);
    number("EQUATOR_COORDINATE_Y", s->equator_y); s->equator_y /= 1000;
    number("MIN_LATITUDE_FOR_MAP", s->min_latitude); number("MAX_LATITUDE_FOR_MAP", s->max_latitude); number("TRADE_WIND_STRENGTH", s->wind_strength);
    number("MIN_NATIONALISM", s->min_nationalism); number("MAX_NATIONALISM", s->max_nationalism); number("YEARS_OF_NATIONALISM", s->years_of_nationalism); number("MONARCH_GOV_CHANGE_LEGITIMACY_PENALTY", s->monarchy_penalty);
    number("INNOVATIVENESS_FIRST_REACHED_TECH_LEVEL", s->first_tech); number("INNOVATIVENESS_AHEAD_OF_TIME_BONUS", s->ahead_bonus);
    number("FORT_PER_DEV_RATIO", s->fort_per_dev); number("OVEREXTENSION_FACTOR", s->overextension);
    load_map(f, *s);
    load_defs(f, *s);
    load_history(f, *s);
    derive(f, *s, in);
    return s;
}

}  // namespace world
