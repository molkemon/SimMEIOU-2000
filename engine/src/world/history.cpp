// history/: provinces, countries, diplomacy, wars, applied up to the start date (B-start-state.md section 2)
#include <algorithm>

#include "start.hpp"

namespace world {

namespace {

struct Entry { Date date; Block parent; const Node* n; };

// undated entries first, then the date blocks up to the start by date (same date: file order)
void flatten(const Block& r, const Date& start, std::vector<Entry>& out) {
    out.clear();
    struct Dated { Date d; const Node* n; };
    std::vector<Dated> dated;
    for (const Node& n : r) {
        Date d;
        if (n.block && n.has_key && parse_date(n.key, d)) { if (d <= start) dated.push_back({d, &n}); }
        else out.push_back({Date{}, r, &n});
    }
    std::stable_sort(dated.begin(), dated.end(), [](const Dated& a, const Dated& b) { return a.d < b.d; });
    for (auto& x : dated) { Block b = r.of(*x.n); for (const Node& n : b) out.push_back({x.d, b, &n}); }
}

template <class T> bool has(const std::vector<T>& v, const T& x) { return std::find(v.begin(), v.end(), x) != v.end(); }
template <class T> void add_once(std::vector<T>& v, const T& x) { if (!has(v, x)) v.push_back(x); }
template <class T> void drop(std::vector<T>& v, const T& x) { v.erase(std::remove(v.begin(), v.end(), x), v.end()); }

struct Reader {
    Start& s;
    int32_t num(std::string_view v) {
        bool ok; int32_t x = fixed(v, &ok);
        if (!ok) s.unsupported["malformed number " + to_utf8(v)]++;       // the digits before the rest are used
        return x;
    }
    int integer(std::string_view v) {
        int x = 0;
        if (!whole(v, x)) { s.unsupported["not a whole number: " + to_utf8(v)]++; x = fixed(v) / 1000; }
        return x;
    }
    void set_var(std::vector<KeyValue>& v, Sym k, int32_t x) {
        for (auto& e : v) if (e.key == k) { e.value = x; return; }
        v.push_back({k, x});
    }
    Modifier modifier(const Block& p, const Node& n) {
        Modifier m;
        if (!n.block) { m.name = s.sym(n.val); return m; }
        Block b = p.of(n);
        m.name = s.sym(b.get("name")); m.hidden = b.get("hidden") == "yes";
        if (const Node* d = b.find("duration")) m.duration = fixed(d->val) / 1000;
        return m;
    }
};

// `add_government_reform` in a history file runs the reform's `effect` when the country already has another reform of the same level or one of a
// later level of its government; reforms given in the order of the levels, or twice, run nothing (Pol_Nobility, Pol_Organisation, Pol_Family and
// Pol_Centralisation of 206 countries, the same in nine versions of POP_Init). The effects are one set_key; anything else is reported.
void add_reform(Start& s, Reader& R, Country& c, Sym r) {
    const Government* g = c.government ? s.defs.governments.get(c.government) : nullptr;
    const auto level = [&](Sym x) { for (size_t k = 0; g && k < g->levels.size(); ++k) if (has(g->levels[k], x)) return (int)k; return -1; };
    const int at = level(r);
    Sym held = 0;
    bool later = false;
    for (Sym x : c.reforms) { const int k = level(x); if (k == at) held = x; later = later || k >= at; }
    const bool runs = at >= 0 && later && held != r;
    c.reforms.push_back(r);
    const Block* b = runs ? s.defs.reforms.get(r) : nullptr;
    if (!b) return;
    Block e = b->sub("effect");
    if (!e) return;
    for (const Node& n : e) {
        Block h = n.key == "hidden_effect" ? e.of(n) : e;
        const auto one = [&](const Block& p, const Node& x) {
            Block k = p.of(x);
            if (x.key == "set_key" && k.find("value")) R.set_var(c.vars, s.sym(k.get("lhs")), R.num(k.get("value")));
            else s.unsupported["effect of " + s.str(r) + " in a history file: " + to_utf8(x.key)]++;
        };
        if (n.key == "hidden_effect") for (const Node& x : h) one(h, x); else one(e, n);
    }
}

void load_provinces(const Files& f, Start& s, Reader& R) {
    auto files = f.folder("history/provinces");
    auto docs = f.docs(files);
    s.provinces.resize((size_t)s.map.max_provinces);
    std::vector<Entry> es;
    std::unordered_map<std::string_view, int32_t Province::*> nums = {
        {"base_tax", &Province::base_tax}, {"base_production", &Province::base_production}, {"base_manpower", &Province::base_manpower},
        {"unrest", &Province::unrest}, {"native_size", &Province::native_size}, {"native_ferocity", &Province::native_ferocity},
        {"native_hostileness", &Province::native_hostileness}, {"extra_cost", &Province::extra_cost}, {"citysize", &Province::citysize},
        {"center_of_trade", &Province::center_of_trade}, {"add_nationalism", &Province::nationalism}, {"set_local_autonomy", &Province::local_autonomy}};
    std::unordered_map<std::string_view, std::vector<Sym> Province::*> lists = {
        {"add_claim", &Province::claims}, {"add_permanent_claim", &Province::permanent_claims}, {"discovered_by", &Province::discovered_by},
        {"add_province_triggered_modifier", &Province::triggered_modifiers}};
    for (size_t k = 0; k < files.size(); ++k) {
        const std::string& nm = files[k].name;
        size_t e = 0; while (e < nm.size() && nm[e] >= '0' && nm[e] <= '9') ++e;
        int id;
        if (!e) continue;
        if (!whole(std::string_view(nm).substr(0, e), id) || id < 1 || id >= s.map.max_provinces) { s.problems["history/provinces: file without a valid id"]++; continue; }
        Province& p = s.provinces[(size_t)id];
        p.in_history = true;
        flatten(docs[k]->root(), s.date, es);
        for (auto& x : es) {
            const Node& n = *x.n; std::string_view key = n.key, v = n.val;
            if (!n.has_key) { s.unsupported["province bare token"]++; continue; }
            if (auto it = nums.find(key); it != nums.end() && !n.block) {
                p.*(it->second) = R.num(v);
                if (key == "add_nationalism") p.nationalism = std::clamp(p.nationalism, s.min_nationalism, s.max_nationalism);
                continue;
            }
            if (auto it = lists.find(key); it != lists.end() && !n.block) { (p.*(it->second)).push_back(s.sym(v)); continue; }
            Sym y = n.block ? 0 : s.sym(v == "---" ? std::string_view() : v);
            if (key == "owner") { p.owner = p.controller = y; p.owner_history.push_back({x.date, y}); }   // takes the control too
            else if (key == "controller") p.controller = y;
            else if (key == "spawn_rebels") p.rebels = true;
            else if (key == "culture") p.culture = y;
            else if (key == "religion") p.religion = y;
            else if (key == "trade_goods") p.trade_goods = y;
            else if (key == "capital") p.capital = std::string(v);
            else if (key == "hre") p.hre = v == "yes";
            else if (key == "is_city") p.is_city = v == "yes";
            else if (key == "tribal_owner" || key == "rename_capital" || key == "change_province_name" || key == "revolt") {}   // no reader
            else if (key == "add_core") add_once(p.cores, y);
            else if (key == "remove_core") drop(p.cores, y);
            else if (key == "add_territorial_core") { p.territorial_cores.push_back(y); add_once(p.cores, y); }
            else if (key == "set_province_flag") add_once(p.flags, y);
            else if (key == "clr_province_flag") drop(p.flags, y);
            else if (key == "set_key" && x.parent.of(n).find("value")) {
                Block b = x.parent.of(n);
                R.set_var(p.vars, s.sym(b.get("lhs")), R.num(b.get("value")));
            } else if (key == "add_permanent_province_modifier" || key == "add_province_modifier") {
                Modifier m = R.modifier(x.parent, n); m.permanent = key == "add_permanent_province_modifier";
                if (std::none_of(p.modifiers.begin(), p.modifiers.end(), [&](auto& o) { return o.name == m.name; })) p.modifiers.push_back(m);
            } else if (key == "save_global_event_target_as") s.province_targets.push_back({y, id});
            else if (s.defs.buildings.find(s.sym(key)) >= 0) { if (v == "yes") add_once(p.buildings, s.sym(key)); else drop(p.buildings, s.sym(key)); }
            else { p.effects.push_back({x.date, s.sym(key), node_json(x.parent, n)}); s.unsupported["province " + to_utf8(key)]++; }
        }
    }
}

struct Add { int32_t Scalars::*what; int32_t lo, hi; };

void load_countries(const Files& f, Start& s, Reader& R) {
    for (const char* t : {"---", "REB", "PIR", "NAT"}) s.countries.put(s.sym(t));
    std::vector<std::string> file(4);
    for (auto& d : f.docs("common/country_tags")) for (const Node& n : d->root()) if (n.has_key && !n.block) {
        s.countries.put(s.sym(n.key));
        file.resize(s.countries.size());
        file[(size_t)s.countries.find(s.sym(n.key))] = std::string(n.val);
    }
    auto hist = f.folder("history/countries");
    size_t nh = hist.size();
    for (size_t i = 0; i < file.size(); ++i) {                       // the countries' own files, parsed along with the history
        if (file[i].empty()) { hist.push_back({"", ""}); continue; }
        std::string rel = "common/" + file[i];
        if (f.has(rel)) hist.push_back({"", rel});
        else { hist.push_back({"", ""}); s.problems["missing country file " + rel]++; }
    }
    std::vector<std::unique_ptr<Doc>> docs(hist.size());
    parallel(hist.size(), [&](size_t i) { docs[i] = std::make_unique<Doc>(hist[i].rel.empty() ? std::string() : f.text(hist[i].rel)); });

    const std::unordered_map<std::string_view, Add> adds = {
        {"add_stability", {&Scalars::stability, -3000, 3000}}, {"add_corruption", {&Scalars::corruption, 0, 100000}},
        {"add_prestige", {&Scalars::prestige, -100000, 100000}}, {"add_legitimacy", {&Scalars::legitimacy, 0, 100000}},
        {"add_war_exhaustion", {&Scalars::war_exhaustion, 0, 20000}}, {"add_horde_unity", {&Scalars::horde_unity, 0, 100000}},
        {"add_army_tradition", {&Scalars::army_tradition, 0, 100000}}, {"add_navy_tradition", {&Scalars::navy_tradition, 0, 100000}},
        {"add_piety", {&Scalars::piety, -1000, 1000}}, {"add_meritocracy", {&Scalars::meritocracy, -100000, 0}}, {"add_mandate", {&Scalars::mandate, -100000, 0}}, {"add_treasury", {&Scalars::treasury, -1000000000, 1000000000}}};
    const std::unordered_map<std::string_view, Sym Country::*> syms = {
        {"government", &Country::government}, {"primary_culture", &Country::primary_culture}, {"religion", &Country::religion},
        {"unit_type", &Country::unit_type}, {"national_focus", &Country::national_focus}, {"religious_school", &Country::religious_school},
        {"secondary_religion", &Country::secondary_religion}, {"technology_group", &Country::tech_group}};
    const std::unordered_map<std::string_view, int Country::*> nums = {
        {"government_rank", &Country::government_rank}, {"capital", &Country::capital}, {"set_capital", &Country::capital}, {"fixed_capital", &Country::fixed_capital}};

    std::vector<std::vector<size_t>> of(s.countries.size());
    for (size_t i = 0; i < nh; ++i) {
        int c = s.country(std::string_view(hist[i].name).substr(0, 3));
        if (c >= 0) of[(size_t)c].push_back(i); else s.problems["history/countries: file of an undefined tag"]++;
    }
    std::vector<Entry> es;
    for (size_t ci = 0; ci < s.countries.size(); ++ci) {
        Country& c = s.countries.data[ci];
        c.tag = s.countries.names[ci]; c.index = (int)ci;
        for (auto g : docs[nh + ci]->root().sub("historical_idea_groups").items()) c.historical_idea_groups.push_back(s.sym(g));
        for (size_t fi : of[ci]) {
            flatten(docs[fi]->root(), s.date, es);
            for (auto& x : es) {
                const Node& n = *x.n; std::string_view key = n.key, v = n.val;
                if (!n.has_key) { s.unsupported["country bare token"]++; continue; }
                Block b = x.parent.of(n);
                Sym y = n.block ? 0 : s.sym(v);
                if (auto it = syms.find(key); it != syms.end()) c.*(it->second) = y;
                else if (auto i2 = nums.find(key); i2 != nums.end()) c.*(i2->second) = R.integer(v);
                else if (auto i3 = adds.find(key); i3 != adds.end()) {
                    int32_t& q = c.scalars.*(i3->second.what);
                    q = (int32_t)std::clamp<int64_t>((int64_t)q + R.num(v), i3->second.lo, i3->second.hi);
                }
                else if (key == "mercantilism") { c.mercantilism = R.num(v); c.has_mercantilism = true; }
                else if (key == "add_government_reform") add_reform(s, R, c, y);
                else if (key == "add_absolutism") c.absolutism = std::clamp(c.absolutism + R.num(v), 0, 100000);
                else if (key == "add_adm_tech") c.techs[0] += R.integer(v);
                else if (key == "add_dip_tech") c.techs[1] += R.integer(v);
                else if (key == "add_mil_tech") c.techs[2] += R.integer(v);
                else if (v == "yes" && ((key.size() == 9 && key.substr(0, 8) == "Stab_Add") || (key.size() == 14 && key.substr(0, 13) == "Stab_Subtract")) && digits(key.substr(key.size() - 1)))
                    c.scalars.stability = std::clamp(c.scalars.stability + (key[5] == 'A' ? 1000 : -1000) * (key.back() - '0'), -3000, 3000);
                else if (key == "add_accepted_culture") { if (!has(c.accepted_cultures, y)) c.accepted_cultures.push_back(y); }
                else if (key == "remove_accepted_culture") drop(c.accepted_cultures, y);
                else if (key == "set_country_flag") add_once(c.flags, y);
                else if (key == "clr_country_flag") drop(c.flags, y);
                else if (key == "set_key" && b.find("value")) R.set_var(c.vars, s.sym(b.get("lhs")), R.num(b.get("value")));
                else if (key == "add_country_modifier" || key == "add_ruler_modifier") c.modifiers.push_back(R.modifier(x.parent, n));
                else if (key == "remove_country_modifier") c.modifiers.erase(std::remove_if(c.modifiers.begin(), c.modifiers.end(), [&](auto& m) { return m.name == y; }), c.modifiers.end());
                else if (key == "decision") s.decisions.push_back({y, c.tag});                   // its effect runs, whatever its conditions say
                else if (key == "historical_friend") c.historical_friends.push_back(y);
                else if (key == "historical_rival") c.historical_rivals.push_back(y);
                else if (n.block && (key == "add_opinion" || key == "reverse_add_opinion" || key == "add_mutual_opinion_modifier_effect")) {
                    const bool mutual = key[4] == 'm';
                    const Sym other = s.sym(b.get(mutual ? "scope_country" : "who")), mod = s.sym(b.get(mutual ? "opinion_modifier" : "modifier"));
                    if (key[0] == 'a') c.opinions.push_back({c.tag, other, mod});
                    if (key[0] == 'r' || mutual) c.opinions.push_back({other, c.tag, mod});
                }
                else if (key == "elector") c.elector = v == "yes";
                else if (key == "historical_neutral" || key == "leader" || key == "clear_scripted_personalities") {
                    if (key[0] == 'c') c.monarch.personalities.clear();
                }
                else if (key == "hire_advisor") {
                    if (!n.block) continue;
                    int skill = 1;
                    whole(b.get("skill"), skill);
                    c.hired.push_back({s.sym(b.get("type")), skill});
                }
                else if (key == "monarch" || key == "heir" || key == "queen") {
                    if (!n.block) continue;
                    Character r; r.present = true; r.date = x.date;
                    for (const Node& q : b) if (q.has_key && !q.block) {
                        std::string k(q.key); for (char& ch : k) if (ch >= 'A' && ch <= 'Z') ch += 32;
                        auto at = std::find_if(r.fields.begin(), r.fields.end(), [&](auto& e) { return e.first == k; });
                        if (at == r.fields.end()) r.fields.push_back({k, std::string(q.val)}); else at->second = std::string(q.val);
                    }
                    if (key == "monarch") { c.monarch = std::move(r); c.heir = c.queen = Character(); }
                    else if (key == "heir") c.heir = std::move(r);
                    else c.queen = std::move(r);
                }
                else if (key == "add_ruler_personality" || key == "add_heir_personality" || key == "add_queen_personality") {
                    Character& r = key[4] == 'r' ? c.monarch : key[4] == 'h' ? c.heir : c.queen;
                    if (r.present) r.personalities.push_back(n.block ? s.sym(b.get("personality")) : y);
                }
                else if (key == "save_global_event_target_as") s.country_targets.push_back({y, c.tag});
                else { c.effects.push_back({x.date, s.sym(key), node_json(x.parent, n)}); s.unsupported["country " + to_utf8(key)]++; }
            }
        }
    }
}

void load_relations(const Files& f, Start& s) {
    std::vector<std::pair<Date, Sym>> emp, cel;
    auto files = f.folder("history/diplomacy"); auto docs = f.docs(files);
    for (size_t k = 0; k < files.size(); ++k) {
        Block r = docs[k]->root();
        for (const Node& n : r) {
            Date d; Block b = r.of(n);
            if (!n.has_key || !n.block) continue;
            if (parse_date(n.key, d)) {
                for (const Node& x : b) {
                    if (x.key == "emperor") emp.push_back({d, s.sym(x.val)});
                    else if (x.key == "celestial_emperor") cel.push_back({d, s.sym(x.val)});
                    else s.unsupported["diplomacy dated " + to_utf8(x.key)]++;
                }
                continue;
            }
            Relation q{};
            if (!parse_date(b.get("start_date", "1.1.1"), q.start) || !parse_date(b.get("end_date", "9999.1.1"), q.end)) { s.problems["history/diplomacy: bad date"]++; continue; }
            if (!(q.start <= s.date && s.date < q.end)) continue;
            q.kind = s.sym(n.key); q.first = s.sym(b.get("first")); q.second = s.sym(b.get("second")); q.subject_type = s.sym(b.get("subject_type"));
            q.file = files[k].name;
            { int x = 0; q.league = whole(b.get("trade_league"), x) && x > 0; }
            s.relations.push_back(std::move(q));
        }
    }
    auto last = [&](std::vector<std::pair<Date, Sym>>& v) {
        std::stable_sort(v.begin(), v.end(), [](auto& a, auto& b) { return a.first < b.first; });
        Sym r = 0;
        for (auto& [d, t] : v) if (d <= s.date) r = t;
        return r;
    };
    s.emperor = last(emp); s.celestial_emperor = last(cel);

    files = f.folder("history/wars"); docs = f.docs(files);
    for (size_t k = 0; k < files.size(); ++k) {
        Block r = docs[k]->root(); War w;
        w.name = std::string(r.get("name")); w.file = files[k].name;
        std::vector<std::pair<Date, const Node*>> ds;
        for (const Node& n : r) { Date d; if (n.block && n.has_key && parse_date(n.key, d) && d <= s.date) ds.push_back({d, &n}); }
        std::stable_sort(ds.begin(), ds.end(), [](auto& a, auto& b) { return a.first < b.first; });
        for (auto& [d, n] : ds) for (const Node& x : r.of(*n)) {
            Sym t = s.sym(x.val);
            auto rem = [&](std::vector<Sym>& v) { auto it = std::find(v.begin(), v.end(), t); if (it != v.end()) v.erase(it); };
            if (x.key == "add_attacker") w.attackers.push_back(t);
            else if (x.key == "add_defender") w.defenders.push_back(t);
            else if (x.key == "rem_attacker") rem(w.attackers);
            else if (x.key == "rem_defender") rem(w.defenders);
        }
        s.wars.push_back(std::move(w));
    }
}

}  // namespace

void load_history(const Files& f, Start& s) {
    Reader R{s};
    load_provinces(f, s, R);
    load_countries(f, s, R);
    load_relations(f, s);
}

}  // namespace world
