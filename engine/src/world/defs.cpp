// common/: the databases the start state and the modifier model need
#include "start.hpp"

namespace world {

namespace {
bool is_yes(std::string_view s) { return s == "yes"; }
}

void load_defs(const Files& f, Start& s) {
    Defs& D = s.defs;
    static const char* folders[] = {
        "common/religions", "common/cultures", "common/tradegoods", "common/buildings", "common/institutions", "common/government_reforms",
        "common/subject_types", "common/factions", "common/governments", "common/technologies", "common/tradenodes", "common/colonial_regions",
        "common/trade_companies", "common/ideas", "common/static_modifiers", "common/event_modifiers", "common/ruler_personalities",
        "common/scripted_triggers", "common/government_ranks", "common/opinion_modifiers", "common/advisortypes", "common/great_projects",
        "common/triggered_modifiers"};
    enum { RELIGIONS, CULTURES, GOODS, BUILDINGS, INSTITUTIONS, REFORMS, SUBJECTS, FACTIONS, GOVERNMENTS, TECHS, NODES, COLONIAL, COMPANIES, IDEAS,
           STATICS, EVENTMODS, PERSONALITIES, TRIGGERS, RANKS, OPINIONS, ADVISORS, PROJECTS, TRIGGERED, COUNT };
    std::vector<std::vector<const Doc*>> files(COUNT);
    {
        std::vector<Files::Entry> all; std::vector<int> which;
        for (int k = 0; k < COUNT; ++k) for (auto& e : f.folder(folders[k])) { all.push_back(e); which.push_back(k); }
        auto d = f.docs(all);
        for (size_t i = 0; i < d.size(); ++i) { files[(size_t)which[i]].push_back(d[i].get()); D.docs.push_back(std::move(d[i])); }
    }
    // f(name, block) for every named block of a folder
    auto each = [&](int k, auto&& fn) {
        for (const Doc* d : files[(size_t)k]) { Block r = d->root(); for (const Node& n : r) if (n.block && n.has_key && !n.key.empty()) fn(s.sym(n.key), r.of(n)); }
    };

    each(RELIGIONS, [&](Sym g, Block b) {
        for (const Node& n : b) if (n.block && n.has_key && !n.key.empty() && b.of(n).find("color")) {
            Sym r = s.sym(n.key);
            D.religions.push_back(r); D.religion_group.put(r) = g; D.religion_body.put(r) = b.of(n);
        }
    });
    each(CULTURES, [&](Sym g, Block b) {
        static const std::set<std::string_view> skip = {"male_names", "female_names", "dynasty_names", "country", "province", "graphical_culture", "second_graphical_culture"};
        for (const Node& n : b) if (n.block && n.has_key && !n.key.empty() && !skip.count(n.key)) {
            Sym c = s.sym(n.key);
            if (D.culture_group.find(c) >= 0) continue;
            D.cultures.push_back(c); D.culture_group.put(c) = g;
            auto p = b.of(n).get("primary");
            if (!p.empty()) D.culture_primary.put(c) = s.sym(p);
        }
    });
    each(GOODS, [&](Sym k, Block) { D.trade_goods.put(k); });
    each(BUILDINGS, [&](Sym k, Block b) { D.buildings.put(k); if (const Block m = b.sub("modifier"); m && !m.get("fort_level").empty()) D.forts.put(k); });
    Table<Block> subjects;                                                 // a later entry replaces an earlier one, `copy_from` takes the finished other type
    each(SUBJECTS, [&](Sym k, Block b) { D.subject_types.put(k) = b.get("has_overlords_ruler") == "yes"; subjects.put(k) = b; });
    std::function<std::vector<SubjectModifier>(Sym, int)> collect = [&](Sym k, int depth) {
        std::vector<SubjectModifier> v;
        const Block* b = subjects.get(k);
        if (!b || depth > 10) return v;
        if (auto from = b->get("copy_from"); !from.empty()) v = collect(s.sym(from), depth + 1);
        for (const Node& n : *b) if (n.key == "modifier_subject") {
            if (n.block) v.push_back({s.sym(b->of(n).get("modifier")), b->of(n).sub("trigger")}); else v.clear();
        }
        return v;
    };
    for (Sym k : subjects.names) D.subject_modifiers.put(k) = collect(k, 0);
    D.docs.push_back(f.maybe("common/historial_lucky.txt", s.problems));
    { Block r = D.docs.back()->root(); for (const Node& n : r) if (n.block && n.has_key) D.lucky.put(s.sym(n.key)) = r.of(n); }
    each(INSTITUTIONS, [&](Sym k, Block b) { D.institutions.put(k) = b; });
    each(REFORMS, [&](Sym k, Block b) { D.reforms.put(k) = b; });
    each(FACTIONS, [&](Sym k, Block b) { D.factions.put(k) = b; });
    each(STATICS, [&](Sym k, Block b) { D.static_modifiers.put(k) = b; });
    each(EVENTMODS, [&](Sym k, Block b) { D.event_modifiers.put(k) = b; });
    each(TRIGGERED, [&](Sym k, Block b) { D.triggered_modifiers.put(k) = b; });
    each(PERSONALITIES, [&](Sym k, Block b) { D.personalities.put(k) = b; });
    each(TRIGGERS, [&](Sym k, Block b) { D.scripted_triggers.put(k) = b; });
    each(RANKS, [&](Sym k, Block b) { D.ranks.put(k) = b; });
    each(OPINIONS, [&](Sym k, Block b) { D.opinion_modifiers.put(k) = b; });
    each(PROJECTS, [&](Sym k, Block b) { D.great_projects.put(k) = b; });
    each(ADVISORS, [&](Sym k, Block b) { D.advisor_types.push_back(k); D.advisors.put(k) = b; });
    each(GOVERNMENTS, [&](Sym k, Block b) {
        if (s.str(k) == "pre_dharma_mapping") return;
        Government g; g.basic_reform = s.sym(b.get("basic_reform"));
        Block lv = b.sub("reform_levels");
        if (lv) for (const Node& n : lv) if (n.block) {
            g.level_names.push_back(s.sym(n.key)); g.levels.emplace_back();
            for (auto r : lv.of(n).sub("reforms").items()) g.levels.back().push_back(s.sym(r));
        }
        D.governments.put(k) = std::move(g);
    });
    {
        D.docs.push_back(f.maybe("common/technology.txt", s.problems));
        Block g = D.docs.back()->root().sub("groups");
        if (g) for (const Node& n : g) if (n.block) { int v = 0; whole(g.of(n).get("start_level"), v); D.tech_start_level.put(s.sym(n.key)) = v; }
    }
    D.docs.push_back(f.maybe("map/terrain.txt", s.problems));
    if (f.has("map/trade_winds.txt")) s.winds = f.maybe("map/trade_winds.txt", s.problems);
    if (Block c = D.docs.back()->root().sub("categories")) for (const Node& n : c) if (n.block) D.terrains.put(s.sym(n.key)) = c.of(n);
    std::unordered_map<std::string, int> enabled;                          // unit -> diplomatic technology
    for (const Doc* d : files[TECHS]) if (Block r = d->root(); r.get("monarch_power") == "DIP") {
        int level = 0;
        for (const Node& n : r) if (n.block && n.key == "technology") {
            for (const Node& e : r.of(n)) if (e.key == "enable" && !e.block) enabled.emplace(std::string(e.val), level);
            ++level;
        }
    }
    if (!enabled.empty()) {
        std::vector<Files::Entry> list; std::vector<int> level;
        for (auto& e : f.folder("common/units")) if (auto it = enabled.find(e.name.substr(0, e.name.size() - 4)); it != enabled.end()) { list.push_back(e); level.push_back(it->second); }
        auto units = f.docs(list);
        for (size_t i = 0; i < units.size(); ++i) {
            Block r = units[i]->root(); auto type = r.get("type");
            if (type == "transport" || type == "galley" || type == "light_ship" || type == "heavy_ship") D.ships.push_back({s.sym(type), level[i], r.sub("trigger")});
            D.docs.push_back(std::move(units[i]));
        }
    }
    for (const Doc* d : files[TECHS]) {
        Block r = d->root(); auto p = r.get("monarch_power");
        int k = p == "ADM" ? 0 : p == "DIP" ? 1 : p == "MIL" ? 2 : -1;
        if (k < 0) { s.problems["common/technologies: file without monarch_power"]++; continue; }
        std::vector<int> years;
        if (k == 0) D.idea_slot_techs.clear();
        for (const Node& n : r) if (n.block && n.key == "technology") {
            int y = 0; whole(r.of(n).get("year"), y);
            if (k == 0) { auto a = r.of(n).get("allowed_idea_groups"); if (!a.empty()) D.idea_slot_techs.push_back((int)years.size()); }
            years.push_back(y);
            if (k == 1) {                                          // the only figure of a technology that anything reads here
                int more = 0; whole(r.of(n).get("trade_range"), more);
                D.trade_range.push_back((D.trade_range.empty() ? 0 : D.trade_range.back()) + more);
            }
        }
        D.tech_years[(size_t)k] = std::move(years);
        D.ahead_of_time[(size_t)k] = r.sub("ahead_of_time");
    }
    each(NODES, [&](Sym k, Block b) {
        TradeNode& t = D.trade_nodes.put(k); int v;
        if (whole(b.get("location"), v)) t.location = v;
        for (int i : b.sub("members").ints()) t.members.push_back(i);
        for (const Node& n : b) if (n.block && n.key == "outgoing") t.outgoing.push_back(s.sym(b.of(n).get("name")));
        t.inland = is_yes(b.get("inland")); t.end = is_yes(b.get("end"));
    });
    each(COLONIAL, [&](Sym k, Block b) { D.colonial_regions.put(k) = b.sub("provinces").ints(); });
    each(COMPANIES, [&](Sym k, Block b) { D.trade_companies.put(k) = b.sub("provinces").ints(); });
    each(IDEAS, [&](Sym k, Block b) {
        IdeaGroup g;
        g.category = s.sym(b.get("category")); g.free = is_yes(b.get("free"));
        g.trigger = b.sub("trigger"); g.ai_will_do = b.sub("ai_will_do"); g.body = b;
        for (const Node& n : b) if (n.block && n.has_key && n.key != "start" && n.key != "bonus" && n.key != "trigger" && n.key != "ai_will_do" && n.key != "potential") {
            Sym i = s.sym(n.key);
            g.ideas.push_back(i);
            if (D.ideas.find(i) < 0) D.ideas.put(i) = b.of(n);
        }
        D.idea_groups.put(k) = std::move(g);
    });

    std::string keys = f.text("keys.txt");
    for (size_t p = 0; p < keys.size();) {
        size_t e = keys.find('\n', p); if (e == std::string::npos) e = keys.size();
        std::string_view l = std::string_view(keys).substr(p, e - p); p = e + 1;
        size_t c = l.find(':'); if (c == std::string_view::npos) continue;
        auto trim = [](std::string_view x) {
            while (!x.empty() && (unsigned char)x.back() <= 32) x.remove_suffix(1);
            while (!x.empty() && (unsigned char)x.front() <= 32) x.remove_prefix(1);
            return x;
        };
        s.keys.emplace_back(trim(l.substr(0, c)), trim(l.substr(c + 1)));
    }
}

}  // namespace world
