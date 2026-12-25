// The start state as JSON in the layout of tools/startstate.py --json, for tools/world_compare.py
#include "start.hpp"

namespace world {

namespace {
struct W {
    const Start& s; std::string o; bool comma = false;
    void sep() { if (comma) o += ','; comma = false; }
    void key(std::string_view k) { sep(); o += json_string(k); o += ':'; }
    void open(char c) { sep(); o += c; }
    void close(char c) { o += c; comma = true; }
    void raw(std::string_view v) { sep(); o += v; comma = true; }
    void num(int64_t v) { raw(std::to_string(v)); }
    void str(std::string_view v) { raw(json_string(v)); }
    void sym(Sym v) { if (v) str(s.str(v)); else raw("null"); }
    void boolean(bool v) { raw(v ? "true" : "false"); }
    void date(const Date& d) { raw("[" + std::to_string(d.y) + "," + std::to_string(d.m) + "," + std::to_string(d.d) + "]"); }
    void syms(const std::vector<Sym>& v) { open('['); for (Sym x : v) sym(x); close(']'); }
    void nums(const std::vector<int>& v) { open('['); for (int x : v) num(x); close(']'); }
    void ksyms(const char* k, const std::vector<Sym>& v) { key(k); syms(v); }
    void knums(const char* k, const std::vector<int>& v) { key(k); nums(v); }
    void ksym(const char* k, Sym v) { key(k); sym(v); }
    void knum(const char* k, int64_t v) { key(k); num(v); }
    void kbool(const char* k, bool v) { key(k); boolean(v); }
    void vars(const std::vector<KeyValue>& v) { key("vars"); open('{'); for (auto& e : v) { key(s.str(e.key)); num(e.value); } close('}'); }
    void mods(const std::vector<Modifier>& v, bool prov) {
        key("modifiers"); open('[');
        for (auto& m : v) { open('{'); ksym("name", m.name); knum("duration", m.duration); kbool("hidden", m.hidden); if (prov) kbool("permanent", m.permanent); close('}'); }
        close(']');
    }
    void effects(const std::vector<RawEffect>& v) { key("effects"); open('['); for (auto& e : v) { open('['); date(e.date); sym(e.key); raw(e.value); close(']'); } close(']'); }
    void lists(const char* k, const Table<std::vector<int>>& t, Sym but = 0) {
        key(k); open('{');
        for (size_t i = 0; i < t.size(); ++i) if (!but || t.names[i] != but) { key(s.str(t.names[i])); nums(t.data[i]); }
        close('}');
    }
    void slists(const char* k, const Table<std::vector<Sym>>& t) { key(k); open('{'); for (size_t i = 0; i < t.size(); ++i) { key(s.str(t.names[i])); syms(t.data[i]); } close('}'); }
    void counts(const char* k, const std::map<std::string, int>& m) { key(k); open('{'); for (auto& [a, n] : m) { sep(); o += '"'; for (char c : a) { if (c == '"' || c == '\\') o += '\\'; o += c; } o += "\":"; num(n); } close('}'); }
    void person(const char* k, const Character& c) {
        key(k);
        if (!c.present) { raw("null"); return; }
        open('{'); for (auto& f : c.fields) { key(f.first); str(f.second); } key("date"); date(c.date); ksyms("personalities", c.personalities); close('}');
    }
};
}  // namespace

std::string start_json(const Start& s) {
    W w{s, {}}; w.o.reserve(16u << 20);
    const MapData& M = s.map; const Defs& D = s.defs;
    w.open('{'); w.key("start_date"); w.date(s.date);
    w.key("map"); w.open('{');
    w.knum("max_provinces", M.max_provinces);
    w.key("provinces"); w.open('{');
    for (int i = 1; i < M.max_provinces; ++i) {
        const MapProvince& p = M.provinces[(size_t)i];
        w.key(std::to_string(i)); w.open('{');
        w.key("name"); w.str(p.name); w.key("kind"); w.str(kind_name(p.kind)); w.knum("pixels", p.pixels); w.knum("sum_x", p.sum_x); w.knum("sum_y", p.sum_y);
        w.ksym("area", p.area); w.ksym("region", p.region); w.ksym("superregion", p.superregion); w.ksym("continent", p.continent);
        w.ksyms("groups", p.groups); w.ksyms("climate", p.climate); w.ksym("terrain", p.terrain);
        w.key("terrain_src"); w.str(p.terrain && !p.terrain_from_bitmap ? "override" : "bitmap");
        w.knums("neighbors", p.neighbors); w.knums("straits", p.straits); w.knums("sea_neighbors", p.sea_neighbors);
        w.kbool("has_port", p.has_port); w.kbool("is_island", p.is_island);
        w.key("sea_zone"); if (p.sea_zone) w.num(p.sea_zone); else w.raw("null");
        w.ksym("trade_node", p.trade_node); w.ksym("colonial_region", p.colonial_region); w.ksym("trade_company_region", p.trade_company_region);
        w.close('}');
    }
    w.close('}');
    w.lists("areas", M.areas); w.slists("regions", M.regions); w.slists("superregions", M.superregions);
    w.lists("continents", M.continents, s.syms.find("island_check_provinces")); w.lists("provincegroups", M.provincegroups); w.lists("climate", M.climate);
    for (auto* v : {&M.straits, &M.canals}) {
        w.key(v == &M.straits ? "straits" : "canals"); w.open('[');
        for (auto& r : *v) { w.open('{'); w.knum("a", r.a); w.knum("b", r.b); w.key("type"); w.str(r.type); w.knum("through", r.through); w.close('}'); }
        w.close(']');
    }
    w.ksyms("terrain_categories", M.terrain_categories.names); w.knums("sea_starts", M.sea_starts); w.knums("lakes", M.lakes);
    w.key("size"); w.nums({M.width, M.height});
    w.close('}');

    w.key("defs"); w.open('{');
    w.ksyms("religions", D.religions); w.ksyms("cultures", D.cultures);
    auto map = [&](const char* k, const Table<Sym>& t) { w.key(k); w.open('{'); for (size_t i = 0; i < t.size(); ++i) { w.key(s.str(t.names[i])); w.sym(t.data[i]); } w.close('}'); };
    map("religion_group", D.religion_group); map("culture_group", D.culture_group); map("culture_primary", D.culture_primary);
    w.ksyms("trade_goods", D.trade_goods.names); w.ksyms("buildings", D.buildings.names); w.ksyms("subject_types", D.subject_types.names);
    w.ksyms("factions", D.factions.names); w.ksyms("institutions", D.institutions.names); w.ksyms("government_reforms", D.reforms.names);
    w.key("governments"); w.open('{');
    for (size_t i = 0; i < D.governments.size(); ++i) {
        const Government& g = D.governments.data[i];
        w.key(s.str(D.governments.names[i])); w.open('{'); w.ksym("basic_reform", g.basic_reform); w.key("levels"); w.open('[');
        for (size_t k = 0; k < g.levels.size(); ++k) { w.open('['); w.sym(g.level_names[k]); w.syms(g.levels[k]); w.close(']'); }
        w.close(']'); w.close('}');
    }
    w.close('}');
    w.key("tech_groups"); w.open('{'); for (size_t i = 0; i < D.tech_start_level.size(); ++i) { w.key(s.str(D.tech_start_level.names[i])); w.num(D.tech_start_level.data[i]); } w.close('}');
    w.key("tech_years"); w.open('{'); w.knums("ADM", D.tech_years[0]); w.knums("DIP", D.tech_years[1]); w.knums("MIL", D.tech_years[2]); w.close('}');
    w.knums("idea_slot_techs", D.idea_slot_techs);
    w.key("trade_nodes"); w.open('{');
    for (size_t i = 0; i < D.trade_nodes.size(); ++i) {
        const TradeNode& t = D.trade_nodes.data[i];
        w.key(s.str(D.trade_nodes.names[i])); w.open('{'); w.key("location"); if (t.location) w.num(t.location); else w.raw("null");
        w.knums("members", t.members); w.ksyms("outgoing", t.outgoing); w.kbool("inland", t.inland); w.kbool("end", t.end); w.close('}');
    }
    w.close('}');
    w.lists("colonial_regions", D.colonial_regions); w.lists("trade_companies", D.trade_companies);
    w.key("idea_groups"); w.open('{');
    for (size_t i = 0; i < D.idea_groups.size(); ++i) {
        const IdeaGroup& g = D.idea_groups.data[i];
        w.key(s.str(D.idea_groups.names[i])); w.open('{'); w.ksym("category", g.category); w.kbool("free", g.free); w.ksyms("ideas", g.ideas); w.close('}');
    }
    w.close('}');
    w.close('}');

    w.key("provinces"); w.open('{');
    for (size_t i = 1; i < s.provinces.size(); ++i) if (const Province& p = s.provinces[i]; p.in_history) {
        w.key(std::to_string(i)); w.open('{');
        w.ksym("owner", p.owner); w.ksym("controller", p.controller); w.ksym("culture", p.culture); w.ksym("religion", p.religion); w.ksym("trade_goods", p.trade_goods);
        w.key("capital"); w.str(p.capital); w.kbool("hre", p.hre); w.kbool("is_city", p.is_city); w.kbool("occupied_by_rebels", p.occupied_by_rebels);
        w.ksyms("cores", p.cores); w.ksyms("territorial_cores", p.territorial_cores); w.ksyms("claims", p.claims); w.ksyms("permanent_claims", p.permanent_claims);
        w.ksyms("buildings", p.buildings); w.ksyms("flags", p.flags); w.ksyms("triggered_modifiers", p.triggered_modifiers); w.ksyms("discovered_by", p.discovered_by);
        w.ksyms("institutions", p.institutions);
        w.vars(p.vars); w.mods(p.modifiers, true);
        w.knum("base_tax", p.base_tax); w.knum("base_production", p.base_production); w.knum("base_manpower", p.base_manpower); w.knum("unrest", p.unrest);
        w.knum("native_size", p.native_size); w.knum("native_ferocity", p.native_ferocity); w.knum("native_hostileness", p.native_hostileness);
        w.knum("extra_cost", p.extra_cost); w.knum("citysize", p.citysize); w.knum("center_of_trade", p.center_of_trade);
        w.knum("add_nationalism", p.nationalism); w.knum("set_local_autonomy", p.local_autonomy);
        w.effects(p.effects); w.close('}');
    }
    w.close('}');

    w.key("countries"); w.open('{');
    for (const Country& c : s.countries.data) {
        w.key(s.str(c.tag)); w.open('{');
        w.knum("index", c.index); w.ksym("government", c.government); w.ksym("tech_group", c.tech_group); w.ksym("unit_type", c.unit_type);
        w.ksym("primary_culture", c.primary_culture); w.ksym("religion", c.religion); w.ksym("secondary_religion", c.secondary_religion);
        w.ksyms("reforms", c.reforms); w.key("government_rank"); if (c.government_rank) w.num(c.government_rank); else w.raw("null");
        w.key("capital"); if (c.capital) w.num(c.capital); else w.raw("null");
        w.key("history_capital"); if (c.history_capital) w.num(c.history_capital); else w.raw("null");
        w.key("capital_rule"); w.str(c.capital_rule);
        w.ksym("national_focus", c.national_focus); w.ksyms("accepted_cultures", c.accepted_cultures); w.ksyms("flags", c.flags); w.ksyms("historical_friends", c.historical_friends);
        w.ksyms("historical_rivals", c.historical_rivals); w.ksyms("historical_idea_groups", c.historical_idea_groups); w.knum("history_cultures", c.history_cultures);
        w.mods(c.modifiers, false); w.vars(c.vars); w.knum("absolutism", c.absolutism);
        w.key("mercantilism"); if (c.has_mercantilism) w.num(c.mercantilism); else w.raw("null");
        w.kbool("elector", c.elector); w.person("monarch", c.monarch); w.person("heir", c.heir); w.person("queen", c.queen);
        const Scalars& x = c.scalars;
        w.key("scalars"); w.open('{'); w.knum("stability", x.stability); w.knum("treasury", x.treasury); w.knum("legitimacy", x.legitimacy);
        w.knum("republican_tradition", x.republican_tradition); w.knum("devotion", x.devotion); w.knum("horde_unity", x.horde_unity);
        w.knum("corruption", x.corruption); w.knum("war_exhaustion", x.war_exhaustion); w.knum("prestige", x.prestige); w.knum("meritocracy", x.meritocracy);
        w.knum("army_tradition", x.army_tradition); w.knum("navy_tradition", x.navy_tradition); w.knum("piety", x.piety); w.close('}');
        w.knum("adm_tech", c.adm_tech); w.knum("dip_tech", c.dip_tech); w.knum("mil_tech", c.mil_tech); w.effects(c.effects);
        w.kbool("exists", c.exists); w.kbool("at_war", c.at_war); w.kbool("is_nomad", c.is_nomad); w.kbool("is_tribal", c.is_tribal);
        w.knums("owned", c.owned); w.knums("controlled", c.controlled); w.knums("core_of", c.core_of);
        auto tags = [&](const char* k, const std::vector<int>& v) { w.key(k); w.open('['); for (int t : v) w.sym(s.countries.names[(size_t)t]); w.close(']'); };
        tags("subjects", c.subjects); tags("allies", c.allies);
        w.key("overlord"); if (c.overlord >= 0) w.sym(s.countries.names[(size_t)c.overlord]); else w.raw("null");
        w.ksym("subject_type", c.subject_type); w.ksyms("reform_stack", c.reform_stack); w.ksyms("government_attributes", c.government_attributes); w.ksyms("embraced", c.embraced); w.ksyms("lost_reforms", c.lost_reforms);
        w.key("ideas"); w.open('['); for (auto& [g, n] : c.ideas) { w.open('['); w.sym(g); w.num(n); w.close(']'); } w.close(']');
        w.close('}');
    }
    w.close('}');

    w.key("relations"); w.open('{'); w.key("relations"); w.open('[');
    for (auto& r : s.relations) {
        w.open('{'); w.ksym("kind", r.kind); w.ksym("first", r.first); w.ksym("second", r.second); w.ksym("subject_type", r.subject_type);
        w.key("start"); w.date(r.start); w.key("end"); w.date(r.end); w.key("file"); w.raw("\"" + r.file + "\""); w.close('}');
    }
    w.close(']'); w.key("wars"); w.open('[');
    for (auto& r : s.wars) { w.open('{'); w.key("name"); w.str(r.name); w.key("file"); w.raw("\"" + r.file + "\""); w.ksyms("attackers", r.attackers); w.ksyms("defenders", r.defenders); w.kbool("active", r.active); w.close('}'); }
    w.close(']'); w.ksym("emperor", s.emperor); w.ksym("celestial_emperor", s.celestial_emperor); w.close('}');
    w.key("global_event_targets"); w.open('{'); w.key("provinces"); w.open('{'); for (auto& [k, v] : s.province_targets) { w.key(s.str(k)); w.num(v); } w.close('}');
    w.key("countries"); w.open('{'); for (auto& [k, v] : s.country_targets) { w.key(s.str(k)); w.sym(v); } w.close('}'); w.close('}');
    w.counts("unsupported", s.unsupported); w.counts("problems", s.problems); w.counts("unknown_triggers", s.unknown_triggers);
    w.close('}');
    return std::move(w.o);
}

}  // namespace world
