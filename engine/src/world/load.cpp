// loadStart: from world::Start (history, map, databases) to the arrays of simlab::World.
#include <algorithm>
#include <cstdlib>
#include <functional>
#include <set>

#include "simlab/world.hpp"
#include "state.hpp"

namespace world {

using simlab::Ent;
using simlab::Id;
using simlab::NONE;

namespace {

// cos of whole degrees, millionths
constexpr int32_t COS[91] = {
    1000000, 999848, 999391, 998630, 997564, 996195, 994522, 992546, 990268, 987688, 984808, 981627, 978148,
    974370, 970296, 965926, 961262, 956305, 951057, 945519, 939693, 933580, 927184, 920505, 913545, 906308,
    898794, 891007, 882948, 874620, 866025, 857167, 848048, 838671, 829038, 819152, 809017, 798636, 788011,
    777146, 766044, 754710, 743145, 731354, 719340, 707107, 694658, 681998, 669131, 656059, 642788, 629320,
    615661, 601815, 587785, 573576, 559193, 544639, 529919, 515038, 500000, 484810, 469472, 453990, 438371,
    422618, 406737, 390731, 374607, 358368, 342020, 325568, 309017, 292372, 275637, 258819, 241922, 224951,
    207912, 190809, 173648, 156434, 139173, 121869, 104528, 87156, 69756, 52336, 34899, 17452, 0,
};
int64_t cosine(int64_t milli) {                                           // of thousandths of a degree
    milli = (milli < 0 ? -milli : milli) % 360000;
    if (milli > 180000) milli = 360000 - milli;
    const bool neg = milli > 90000;
    if (neg) milli = 180000 - milli;
    const int64_t d = milli / 1000, rest = milli % 1000, a = COS[d], b = COS[std::min<int64_t>(d + 1, 90)];
    const int64_t x = a + (b - a) * rest / 1000;
    return neg ? -x : x;
}
int64_t root(int64_t n) {
    int64_t x = 0;
    for (int64_t bit = int64_t{1} << 30; bit; bit >>= 1) if ((x + bit) * (x + bit) <= n) x += bit;
    return x;
}

struct Filler {
    Start& s; const Inputs& in; simlab::World& w; simlab::Symbols& sym; simlab::Diags& diags;

    Id name(simlab::Interner& t, Sym x) { return x ? t.intern(s.str(x)) : NONE; }
    Id known(const simlab::Interner& t, Sym x) const { return x ? t.find(s.str(x)) : NONE; }
    Ent country(Sym tag) const { int i = s.country(tag); return i < 0 ? NONE : w.nProv + i; }

    template <class V> void names(simlab::Interner& t, const V& v) { for (Sym x : v) t.intern(s.str(x)); }

    // Who has discovered any province of a country knows its capital on the first day, and knows_country asks for the capital. Compared with a save for
    // all 517,680 pairs: none too many, 284 missing, all of them KAR, which nearly everybody knows for an unknown reason.
    void discoveries() {
        for (const simlab::Country& c : w.country) if (c.capital != NONE) {
            simlab::Province& cap = w.p(c.capital);
            for (const Ent e : c.owned) if (e != c.capital) {
                for (const Id g : w.p(e).discoveredByGroups) if (std::find(cap.discoveredByGroups.begin(), cap.discoveredByGroups.end(), g) == cap.discoveredByGroups.end()) cap.discoveredByGroups.push_back(g);
                for (const Ent k : w.p(e).discoveredBy) if (std::find(cap.discoveredBy.begin(), cap.discoveredBy.end(), k) == cap.discoveredBy.end()) cap.discoveredBy.push_back(k);
            }
        }
    }

    // The cost of a way at sea, measured in the running game (distances of 13 countries to 123 places, with and without wind). A step between two provinces
    // is 9.1 times the larger of its degrees of longitude (shrunk by the latitude) and of latitude. Each of the two accounts for half of it: land counts
    // nothing, a sea province its half, changed by its wind: 1 - TRADE_WIND_STRENGTH * cos(angle between way and wind). 1 more for a port.
    // 9.1 and 1 are fitted (median error on measurements held back: 2.2 units without wind, 4.1 with it), the rest is in the defines.
    void seaCosts() {
        std::vector<int32_t> wind((size_t)w.nProv, -1);                       // degrees from east, counter-clockwise
        if (s.winds) for (const Node& n : s.winds->root()) { int p = 0, a = 0; if (n.has_key && !n.block && whole(n.key, p) && whole(n.val, a) && p > 0 && p < w.nProv) wind[(size_t)p] = ((a % 360) + 360) % 360; }
        const int64_t width = std::max(1, s.map.width), up = std::max(1, s.map.height - s.equator_y), down = std::max(1, s.equator_y);
        auto latitude = [&](const simlab::Province& p) { return p.y >= s.equator_y ? (int64_t)s.max_latitude * (p.y - s.equator_y) / up : (int64_t)s.min_latitude * (s.equator_y - p.y) / down; };
        auto step = [&](Ent a, Ent b) {
            const simlab::Province &p = w.p(a), &q = w.p(b);
            int64_t dx = q.x - p.x; const int64_t dy = q.y - p.y;
            if (dx > width / 2) dx -= width; else if (dx < -width / 2) dx += width;
            const int64_t la = latitude(p), lb = latitude(q);
            const bool port = p.kind != simlab::Kind::Sea || q.kind != simlab::Kind::Sea;
            const int64_t cost = std::max(std::abs(dx) * 360000 / width * cosine((la + lb) / 2) / 1000000 * (port ? 91 : 90), std::abs(la - lb) * (port ? 91 : 92)) / 10;
            int64_t sum = 0;
            for (const Ent z : {a, b}) if (w.p(z).kind == simlab::Kind::Sea) {
                int64_t f = 1000000;
                if (const int32_t deg = wind[(size_t)z]; deg >= 0) {
                    const int64_t ex = dx * cosine(z == a ? la : lb) / 1000, ey = dy * 1000, d = root(ex * ex + ey * ey);
                    if (d) f -= (ex * cosine(deg * 1000) + ey * cosine((deg - 90) * 1000)) / d * s.wind_strength / 1000;
                }
                sum += cost * f / 2000000;
            }
            return (int32_t)std::max<int64_t>(sum, 0);
        };
        w.seaCost.resize((size_t)w.nProv); w.portOut.assign((size_t)w.nProv, 0); w.portIn.assign((size_t)w.nProv, 0);
        for (Ent e = 1; e < w.nProv; ++e) {
            if (w.p(e).kind == simlab::Kind::Sea) for (const Ent n : w.seaNeighbors[(size_t)e]) w.seaCost[(size_t)e].push_back(step(e, n));
            if (const Ent z = w.p(e).seaZone; w.p(e).hasPort && z != NONE) { w.portOut[(size_t)e] = step(e, z) + 1000; w.portIn[(size_t)e] = step(z, e) + 1000; }
        }
    }

    void tables() {
        const Defs& D = s.defs; const MapData& M = s.map;
        names(w.areas, M.areas.names); names(w.regions, M.regions.names); names(w.superregions, M.superregions.names); names(w.continents, M.continents.names);
        names(w.terrains, M.terrain_categories.names); names(w.climates, M.climate.names); names(w.groups, M.provincegroups.names);
        names(w.tradeNodes, D.trade_nodes.names); names(w.colonialRegions, D.colonial_regions.names); names(w.tradeCompanyRegions, D.trade_companies.names);
        names(w.religions, D.religions); names(w.cultures, D.cultures); names(w.tradeGoods, D.trade_goods.names); names(w.buildings, D.buildings.names);
        names(w.institutions, D.institutions.names); names(w.governments, D.governments.names); names(w.reforms, D.reforms.names);
        names(w.techGroups, D.tech_start_level.names); names(w.subjectTypes, D.subject_types.names); names(w.factions, D.factions.names);
        names(w.personalities, D.personalities.names); names(w.ideaGroups, D.idea_groups.names);
        for (auto n : {"ai_militarist", "ai_diplomat", "ai_capitalist", "ai_balanced", "ai_colonialist", "human"}) w.aiPersonalities.intern(n);
        for (auto& a : D.advisor_types) w.advisorTypes.intern(s.str(a));
        w.groupOfReligion.assign((size_t)w.religions.size(), NONE); w.groupOfCulture.assign((size_t)w.cultures.size(), NONE);
        for (size_t i = 0; i < D.religion_group.size(); ++i) w.groupOfReligion[(size_t)w.religions.find(s.str(D.religion_group.names[i]))] = w.religionGroups.intern(s.str(D.religion_group.data[i]));
        for (size_t i = 0; i < D.culture_group.size(); ++i) w.groupOfCulture[(size_t)w.cultures.find(s.str(D.culture_group.names[i]))] = w.cultureGroups.intern(s.str(D.culture_group.data[i]));
        for (auto& g : D.idea_groups.data) { auto& v = w.ideasOfGroup.emplace_back(); for (Sym i : g.ideas) v.push_back(w.ideas.intern(s.str(i))); }
        for (Id i = 0; i < w.religions.size(); ++i) {                                          // a religion with a `date` starts then
            Date d; const Block* b = D.religion_body.get(s.syms.find(w.religions.name(i)));
            if (!b || !parse_date(b->get("date"), d) || d <= s.date) w.enabledReligions.push_back(i);
        }
        // reform attributes any reform has, for trigger names of reforms no country holds yet
        for (auto& b : D.reforms.data) for (const Node& n : b) if (n.has_key && !n.block && (n.val == "yes" || n.val == "no")) w.reformAttributes.intern(n.key);
        for (auto& b : D.reforms.data) if (Block c = b.sub("custom_attributes")) for (const Node& n : c) if (n.has_key && !n.block) w.reformAttributes.intern(n.key);

        w.seaStarts.assign(M.sea_starts.begin(), M.sea_starts.end());
        for (auto& v : M.areas.data) w.areaProvinces.emplace_back(v.begin(), v.end());
        for (auto& v : M.continents.data) w.continentProvinces.emplace_back(v.begin(), v.end());
        for (auto& v : M.provincegroups.data) w.groupProvinces.emplace_back(v.begin(), v.end());
        for (auto& v : M.climate.data) w.climateProvinces.emplace_back(v.begin(), v.end());
        for (auto& t : D.trade_nodes.data) { w.nodeProvinces.emplace_back(t.members.begin(), t.members.end()); w.nodeLocation.push_back(t.location ? t.location : NONE); }
        for (auto& v : M.regions.data) {
            auto& o = w.regionProvinces.emplace_back();
            // an area named twice, or a province in two areas, counts once (Land_Resource of 340, 2861, 2208 in POP_Init), at the place of its last mention
            // (aures_area in central_maghreb_region: the dice of the sectors 340, 339, 2933 and 1523 in the save after two iterations)
            for (Sym a : v) if (int k = M.areas.find(a); k >= 0) for (Ent e : w.areaProvinces[(size_t)k]) { o.erase(std::remove(o.begin(), o.end(), e), o.end()); o.push_back(e); }
        }
        for (auto& v : M.superregions.data) {
            auto& o = w.superregionProvinces.emplace_back();
            for (Sym r : v) if (int k = M.regions.find(r); k >= 0) o.insert(o.end(), w.regionProvinces[(size_t)k].begin(), w.regionProvinces[(size_t)k].end());
        }
    }

    void mods(Ent e, const std::vector<Modifier>& v, bool prov) {
        for (auto& m : v) {
            if (s.defs.event_modifiers.find(m.name) < 0 && s.defs.static_modifiers.find(m.name) < 0) continue;       // reported by find_problems
            w.initMods.push_back({e, {sym.modifiers.intern(s.str(m.name)), (uint8_t)m.hidden, (uint8_t)(prov && m.permanent)}});
        }
    }
    void vars(Ent e, const std::vector<KeyValue>& v) {
        for (auto& x : v) if (Id k = sym.varOfKey(s.str(x.key)); k != NONE) w.initVars.push_back({e, k, x.value});    // unknown keys: find_problems
    }

    void provinces() {
        const MapData& M = s.map;
        const size_t nInst = s.defs.institutions.size();
        w.prov.resize((size_t)w.nProv); w.neighbors.resize((size_t)w.nProv); w.seaNeighbors.resize((size_t)w.nProv); w.capitalOf.resize((size_t)w.nProv);
        for (int i = 1; i < w.nProv; ++i) {
            const MapProvince& m = M.provinces[(size_t)i]; const Province& p = s.provinces[(size_t)i]; simlab::Province& q = w.prov[(size_t)i];
            static const simlab::Kind kinds[] = {simlab::Kind::Land, simlab::Kind::Wasteland, simlab::Kind::Sea, simlab::Kind::Lake, simlab::Kind::Random};
            q.kind = kinds[(int)m.kind]; q.onMap = m.pixels > 0; q.hasPort = m.has_port; q.isIsland = m.is_island;
            q.area = known(w.areas, m.area); q.region = known(w.regions, m.region); q.superregion = known(w.superregions, m.superregion);
            q.continent = known(w.continents, m.continent); q.terrain = name(w.terrains, m.terrain); q.tradeNode = known(w.tradeNodes, m.trade_node);
            q.colonialRegion = known(w.colonialRegions, m.colonial_region); q.tradeCompanyRegion = known(w.tradeCompanyRegions, m.trade_company_region);
            for (Sym c : m.climate) q.climates.push_back(known(w.climates, c));
            q.seaZone = m.sea_zone ? m.sea_zone : NONE;
            auto& nb = w.neighbors[(size_t)i];
            nb.assign(m.neighbors.begin(), m.neighbors.end()); nb.insert(nb.end(), m.straits.begin(), m.straits.end()); std::sort(nb.begin(), nb.end());
            w.seaNeighbors[(size_t)i].assign(m.sea_neighbors.begin(), m.sea_neighbors.end());
            q.owner = country(p.owner); q.controller = country(p.controller);
            q.culture = known(w.cultures, p.culture); q.religion = known(w.religions, p.religion); q.tradeGood = known(w.tradeGoods, p.trade_goods);
            q.hre = p.hre; q.isCity = p.is_city; q.isColony = false; q.state = p.owner != 0;
            for (Sym c : p.territorial_cores) if (const Ent e = country(c); e != NONE) q.territorialCores.push_back(e);                         // no colony exists at the start
            for (Sym t : p.cores) if (Ent e = country(t); e != NONE) q.cores.push_back(e);
            for (auto* v : {&p.claims, &p.permanent_claims}) for (Sym t : *v) if (Ent e = country(t); e != NONE) q.claims.push_back(e);
            for (Sym t : p.discovered_by) {
                if (Ent e = country(t); e != NONE) q.discoveredBy.push_back(e);
                else if (Id g = w.techGroups.find(s.str(t)); g != NONE) q.discoveredByGroups.push_back(g);
            }
            if (m.pixels) { q.x = (int32_t)(m.sum_x / m.pixels); q.y = (int32_t)(m.sum_y / m.pixels); }
            q.buildings.assign((size_t)w.buildings.size(), 0);
            for (Sym b : p.buildings) if (Id k = known(w.buildings, b); k != NONE) q.buildings[(size_t)k] = 1;
            q.institutions.assign(nInst, 0);
            for (Sym b : p.institutions) if (Id k = known(w.institutions, b); k != NONE) q.institutions[(size_t)k] = 100000;
            q.baseTax = p.base_tax; q.baseProduction = p.base_production; q.baseManpower = p.base_manpower;
            q.localAutonomy = p.local_autonomy; q.nationalism = p.nationalism; q.unrest = p.unrest; q.nativeSize = p.native_size;
            q.centerOfTrade = p.center_of_trade / 1000;
            vars(i, p.vars);
            for (Sym f : p.flags) w.initFlags.push_back({i, sym.provinceFlags.intern(s.str(f))});
            mods(i, p.modifiers, true);
        }
    }

    simlab::Ruler ruler(const Country& c) {
        simlab::Ruler r;
        auto it = in.rulers.find(s.str(c.tag));
        const RulerInput* q = it == in.rulers.end() ? nullptr : &it->second;
        r.rolled = !c.monarch.present;
        auto skill = [&](const char* k, int given) {
            int v = 3;                                                                       // neutral
            if (auto t = c.monarch.get(k); !t.empty()) whole(t, v);
            return given >= 0 ? given : std::clamp(v, 0, 6);
        };
        r.adm = skill("adm", q ? q->adm : -1); r.dip = skill("dip", q ? q->dip : -1); r.mil = skill("mil", q ? q->mil : -1);
        r.regency = c.monarch.get("regent") == "yes";
        if (auto d = c.monarch.get("dynasty"); !d.empty()) r.dynasty = w.dynasties.intern(d);
        auto add = [&](std::string_view p) {
            Id k = w.personalities.find(p);
            if (k == NONE) diags.add(simlab::Level::Warn, "ruler of " + s.str(c.tag) + ": unknown personality " + std::string(p));
            else if (std::find(r.personalities.begin(), r.personalities.end(), k) == r.personalities.end()) r.personalities.push_back(k);
        };
        if (q && q->has_personalities) for (auto& p : q->personalities) add(p);
        else for (Sym p : c.monarch.personalities) add(s.str(p));
        return r;
    }

    void countries() {
        w.country.resize(s.countries.size());
        for (size_t i = 0; i < s.countries.size(); ++i) {
            const Country& c = s.countries.data[i]; simlab::Country& q = w.country[i]; const Ent e = w.nProv + (Ent)i; const std::string& tag = s.str(c.tag);
            q.tag = tag; w.tags.emplace(tag, e); q.special = i < 4;
            q.capital = c.capital > 0 && c.capital < w.nProv ? c.capital : NONE;
            if (q.capital != NONE) w.capitalOf[(size_t)q.capital].push_back(e);
            q.government = known(w.governments, c.government); q.techGroup = known(w.techGroups, c.tech_group);
            q.culture = known(w.cultures, c.primary_culture); q.religion = known(w.religions, c.religion); q.secondaryReligion = known(w.religions, c.secondary_religion);
            for (Sym x : c.accepted_cultures) if (Id k = known(w.cultures, x); k != NONE) q.acceptedCultures.push_back(k);
            for (auto& [g, n] : c.ideas) if (Id k = known(w.ideaGroups, g); k != NONE) q.ideas.push_back({k, n});
            q.admTech = c.adm_tech; q.dipTech = c.dip_tech; q.milTech = c.mil_tech;
            q.embraced.assign((size_t)w.institutions.size(), 0);
            for (Sym x : c.embraced) q.embraced[(size_t)w.institutions.find(s.str(x))] = 1;
            q.ruler = ruler(c); q.dynasty = q.ruler.dynasty; q.heir = c.heir.present;
            q.factionInfluence.assign((size_t)w.factions.size(), 0);
            q.advisors.assign((size_t)w.advisorTypes.size(), 0);
            auto ai = in.ai.find(tag);
            q.aiPersonality = w.aiPersonalities.intern(ai == in.ai.end() ? "ai_balanced" : ai->second);
            q.threatened = in.threatened.count(tag) > 0;
            q.owned.assign(c.owned.begin(), c.owned.end());
            q.overlord = c.overlord < 0 ? NONE : w.nProv + c.overlord; q.subjectType = known(w.subjectTypes, c.subject_type);
            for (int x : c.subjects) q.subjects.push_back(w.nProv + x);
            for (int x : c.allies) q.allies.push_back(w.nProv + x);
            q.atWar = c.at_war;
            const Scalars& v = c.scalars;
            auto num = [&](const std::map<std::string, int32_t>& m, int32_t def) { auto it = m.find(tag); return it == m.end() ? def : it->second; };
            q.stability = num(in.stability, v.stability); q.legitimacy = v.legitimacy; q.hordeUnity = v.horde_unity; q.republicanTradition = v.republican_tradition; q.devotion = v.devotion;
            q.meritocracy = v.meritocracy; q.mandate = v.mandate; q.prestige = v.prestige; q.corruption = num(in.corruption, v.corruption); q.warExhaustion = v.war_exhaustion; q.absolutism = c.absolutism;
            q.mercantilism = c.has_mercantilism ? c.mercantilism : 10000; q.piety = v.piety; q.armyTradition = v.army_tradition; q.navyTradition = v.navy_tradition; q.treasury = v.treasury;
            q.powerProjection = c.exists ? num(in.power_projection, 0) : 0;
            q.armySize = c.exists ? num(in.army_size, 1) * 1000 : 0;
            vars(e, c.vars);
            for (Sym f : c.flags) w.initFlags.push_back({e, sym.countryFlags.intern(s.str(f))});
            mods(e, c.modifiers, false);
        }
        // The junior of a personal union has the ruler of its lord (skills of 18 countries in POP_Init). Without one in its history the game makes
        // one first when the junior comes before its lord in country_tags (GLH had a new monarch, TLE had none).
        for (size_t i = 0; i < s.countries.size(); ++i) {
            size_t lord = i;
            for (int n = 0; n < 8 && s.countries.data[lord].overlord >= 0 && s.defs.subject_types.get(s.countries.data[lord].subject_type) && *s.defs.subject_types.get(s.countries.data[lord].subject_type); ++n)
                lord = (size_t)s.countries.data[lord].overlord;
            if (lord == i) continue;
            const bool rolled = w.country[i].ruler.rolled && (int)i < s.countries.data[i].overlord;
            w.country[i].ruler = w.country[lord].ruler;
            w.country[i].ruler.rolled = rolled;
        }
        for (auto& war : s.wars) if (war.active && !war.defenders.empty())
            if (Ent e = country(war.defenders[0]); e != NONE) w.c(e).defending = true;
        for (auto& war : s.wars) if (war.active && !war.attackers.empty())                              // not while it leads an attack elsewhere (TSL)
            if (Ent e = country(war.attackers[0]); e != NONE) w.c(e).defending = false;
        for (auto& war : s.wars) if (war.active) for (auto [a, b] : {std::pair{&war.attackers, &war.defenders}, std::pair{&war.defenders, &war.attackers}})
            for (Sym x : *a) for (Sym y : *b) {
                auto& v = w.c(country(x)).warWith; Ent o = country(y);
                if (std::find(v.begin(), v.end(), o) == v.end()) v.push_back(o);
            }
        // an occupation without a war does not last (CHU held by WHI: AI_Tax and the tax sums of five provinces in two versions of POP_Init);
        // rebels keep what they hold
        for (simlab::Province& q : w.prov)
            if (q.owner != NONE && q.controller != q.owner && q.controller != NONE && !w.c(q.controller).special)
                if (const auto& v = w.c(q.owner).warWith; std::find(v.begin(), v.end(), q.controller) == v.end()) q.controller = q.owner;
        const Sym papal = s.syms.find("set_papal_controller");
        for (auto& c : s.countries.data) for (auto& x : c.effects) if (papal > 0 && x.key == papal) w.papalController = country(c.tag);
        w.human = w.tag("MAP");                                                              // the country the devs play a sim with (recon B 6)
        for (size_t i = 0; i < s.countries.size(); ++i) if (const auto& c = s.countries.data[i]; c.in_league && !c.league)       // to the leader (HAM, OLD, FRB, FRK to FRL)
            for (auto& r : s.relations) if (r.league && r.second == c.tag) w.country[i].tradePowerTo = country(r.first);
        w.strongestTrader.assign((size_t)w.tradeNodes.size(), NONE);
        w.mapWidth = s.map.width;
        for (auto& [node, tag] : in.trade_top) if (const Id n = w.tradeNodes.find(node); n != NONE) {
            // seen in saves of one version: in another one the country may be gone from the node, then nobody is known to be the strongest
            const Ent c = w.tag(tag);
            const auto& all = w.nodeProvinces[(size_t)n];
            if (c != NONE && std::any_of(all.begin(), all.end(), [&](Ent p) { return w.p(p).owner == c; })) w.strongestTrader[(size_t)n] = c;
        }
        w.emperor = country(s.emperor); w.celestialEmperor = country(s.celestial_emperor);
        // both begin at 100 for the emperor of China, and the history takes from that (YUA 40 and 10); nobody else has any
        for (auto& c : w.country) {
            const bool rules = w.celestialEmperor != NONE && &c == &w.c(w.celestialEmperor);
            c.meritocracy = rules ? 100000 + c.meritocracy : 0; c.mandate = rules ? 100000 + c.mandate : 0;
        }
        for (size_t i = 0; i < s.provinces.size(); ++i) {
            const auto& h = s.provinces[i].owner_history;
            Sym cur = 0; Ent before = NONE;
            for (auto& x : h) if (x.owner) { if (cur && x.owner != cur && !(x.date == Date{})) before = country(cur); cur = x.owner; }
            if (before != NONE && w.p((Ent)i).owner != NONE) w.conquered.emplace_back((Ent)i, before);
        }
        for (auto& [t, p] : s.province_targets) w.globalTargets.push_back({sym.targets.intern(s.str(t)), p});
        for (auto& [d, c] : s.decisions) if (Ent e = country(c); e != NONE) w.initDecisions.emplace_back(e, s.str(d));
        for (auto& [t, c] : s.country_targets) if (Ent e = country(c); e != NONE) w.globalTargets.push_back({sym.targets.intern(s.str(t)), e});
    }

    // A rule on the reforms: rank not given in the history = 2; `fixed_rank` of a reform wins; the emperor of the HRE has rank 6.
    // (Modi_MilRecruit of the seven countries without a rank; Ideal_NobleSize of BOH's capital, which adds 6.4 for rank 6.)
    void ranks() {
        for (size_t i = 0; i < w.country.size(); ++i) {
            const Country& c = s.countries.data[i]; int r = c.government_rank ? c.government_rank : 2;
            for (Sym x : c.reform_stack) if (const Block* b = x ? s.defs.reforms.get(x) : nullptr) { int v; if (whole(b->get("fixed_rank"), v) && v > 0) r = v; }
            if (w.emperor == w.nProv + (Ent)i) r = 6;
            if (auto it = in.rank.find(s.str(c.tag)); it != in.rank.end()) r = it->second;
            w.country[i].rank = r;
        }
    }

    // `AddCardinal = yes` in a province history (a scripted effect of MEIOU): add_cardinal + 5 papal influence + MN_Curia_Cur of AAA,
    // when the province shares the Catholic (or Avignonese) faith of its owner
    void cardinals() {
        const Sym call = s.syms.find("AddCardinal"); const Id cath = w.religions.find("catholic"), avig = w.religions.find("avignonist");
        int n = 0;
        for (int i = 1; i < w.nProv; ++i) for (auto& x : s.provinces[(size_t)i].effects) if (call > 0 && x.key == call) {
            simlab::Province& p = w.prov[(size_t)i];
            if (p.owner == NONE || p.religion == NONE || (p.religion != cath && p.religion != avig) || w.c(p.owner).religion != p.religion || p.cardinal || n >= 49) continue;
            p.cardinal = true; ++w.c(p.owner).cardinals; w.c(p.owner).papalInfluence = std::min(200000, w.c(p.owner).papalInfluence + 5000); ++n;
        }
        if (Id k = sym.varOfKey("MN_Curia_Cur"); n && k != NONE) if (Ent a = w.tag("AAA"); a != NONE) w.initVars.push_back({a, k, n * 1000});
    }

    // Great projects that stand at the start: `on_upgraded` of their starting tier has run. Its permanent modifiers (hagia_sophia_2,
    // holy_city_jerusalem_1 and kaaba_1 in POP_Init) become part of the start state; its other effects are only loyalty changes.
    void projects() {
        const auto& G = s.defs.great_projects;
        for (const Block& b : G.data) {
            int at = 0, tier = 0; Date d;
            if (!whole(b.get("start"), at) || at <= 0 || at >= w.nProv || !whole(b.get("starting_tier"), tier) || tier <= 0) continue;
            if (!parse_date(b.get("date"), d) || !(d <= s.date)) continue;
            Block run = b.sub("tier_" + std::to_string(tier)).sub("on_upgraded");
            std::function<void(const Block&, int)> walk = [&](const Block& x, int depth) {
                if (!x || depth > 8) return;
                for (const Node& n : x) if (n.block) {
                    if (n.key == "add_permanent_province_modifier") {
                        Sym m = s.sym(x.of(n).get("name"));
                        if (s.defs.event_modifiers.find(m) >= 0) w.initMods.push_back({at, {sym.modifiers.intern(s.str(m)), 0, 1}});
                    } else walk(x.of(n), depth + 1);
                }
            };
            walk(run, 0);
        }
    }

    // Opinions at the start follow a rule for 98.6 % of all pairs (observed in a day-0 save): religion, the holder's kind of government
    // and a common border. The rest (history events, rivalries, wars) comes from the inputs.
    void opinions() {
        const Defs& D = s.defs;
        auto val = [&](const char* n) { const Block* b = D.opinion_modifiers.get(s.syms.find(n)); return b ? fixed(b->get("opinion")) : 0; };
        const char* base[2][5] = {{"same_religion", "misguided_heretic", "different_religion_same_group", "different_religions_group", nullptr},
                                  {"republic_same_religion", "republic_misguided_heretic", "republic_different_religion_same_group", "republic_different_religions_group", nullptr}};
        int32_t v[2][4][2];
        for (int r = 0; r < 2; ++r) for (int k = 0; k < 4; ++k) {
            v[r][k][0] = val(base[r][k]);
            std::string b = std::string(base[r][k]) + "_border";
            v[r][k][1] = k ? val(b.c_str()) : v[r][k][0];
        }
        std::vector<char> misguided((size_t)w.religions.size());
        for (Id r = 0; r < w.religions.size(); ++r) if (auto* b = D.religion_body.get(s.syms.find(w.religions.name(r)))) misguided[(size_t)r] = b->get("misguided_heretic") == "yes";
        const size_t n = w.country.size();
        std::vector<char> border(n * n);
        for (int i = 1; i < w.nProv; ++i) if (Ent a = w.p(i).owner; a != NONE) for (Ent j : w.neighbors[(size_t)i]) if (Ent b = w.p(j).owner; b != NONE && b != a) border[(size_t)(a - w.nProv) * n + (size_t)(b - w.nProv)] = 1;
        const Id rep = w.reformAttributes.find("republic"), dict = w.reformAttributes.find("dictatorship");
        w.opinionTable.assign(n * n, 0);
        for (auto& c : s.countries.data) for (auto& [holder, of, mod] : c.opinions) {
            const int x = s.country(s.str(holder)), y = s.country(s.str(of));
            const Block* b = D.opinion_modifiers.get(mod);
            if (x >= 0 && y >= 0 && b) w.opinionMods.push_back({w.nProv + (Ent)x, w.nProv + (Ent)y, sym.modifiers.intern(s.str(mod)), fixed(b->get("opinion"))});
        }
        for (size_t a = 4; a < n; ++a) {
            const simlab::Country& A = w.country[a];
            if (A.religion == NONE) continue;
            bool r = std::any_of(A.attributes.begin(), A.attributes.end(), [&](Id x) { return x == rep || x == dict; });
            for (size_t b = 4; b < n; ++b) {
                const simlab::Country& B = w.country[b];
                if (a == b || B.religion == NONE) continue;
                int k = A.religion == B.religion ? 0 : w.groupOfReligion[(size_t)A.religion] != w.groupOfReligion[(size_t)B.religion] ? 3
                      : misguided[(size_t)A.religion] || misguided[(size_t)B.religion] ? 1 : 2;
                w.opinionTable[a * n + b] = v[r][k][(int)border[a * n + b]];
            }
        }
        for (auto& [p, x] : in.opinion_table) { int a = s.country(p.first), b = s.country(p.second); if (a >= 0 && b >= 0) w.opinionTable[(size_t)a * n + (size_t)b] = x; }
        if (!in.opinion_table.empty()) return;
        for (auto& [p, x] : in.opinions) { int a = s.country(p.first), b = s.country(p.second); if (a >= 0 && b >= 0) w.opinionTable[(size_t)a * n + (size_t)b] += x; }
        // The holder's AI personality lowers what it thinks of some countries, mostly neighbours: militarists most, then balanced ones (13 saves of the first day:
        // one value per personality in 2,080 of the 2,857 pairs that differ between games).
        for (auto& [tag, others] : in.opinion_ai) {
            const auto it = in.ai.find(tag);
            const size_t k = it == in.ai.end() ? 3 : it->second == "ai_diplomat" ? 0 : it->second == "ai_capitalist" ? 1 : it->second == "ai_militarist" ? 2 : 3;
            for (auto& [other, x] : others) { int a = s.country(tag), b = s.country(other); if (a >= 0 && b >= 0 && k < x.size()) w.opinionTable[(size_t)a * n + (size_t)b] += x[k]; }
        }
        // Rivals are chosen anew in every game. -75 for one's rival, -25 for a country that has chosen one, but this only if it comes earlier in the
        // list of countries (99.7 % of 2,151 pairs that differ between three saves of the first day).
        const int32_t rival = val("rival"), enemy = val("enemy");
        for (auto& [tag, list] : in.rivals) for (const std::string& other : list) {
            const int a = s.country(tag), b = s.country(other);
            if (a < 0 || b < 0 || !s.countries.data[(size_t)a].exists || !s.countries.data[(size_t)b].exists) continue;
            w.opinionTable[(size_t)a * n + (size_t)b] += rival;
            if (a < b) w.opinionTable[(size_t)b * n + (size_t)a] += enemy;
        }
        for (simlab::Fx& x : w.opinionTable) x = std::clamp(x, -200000, 200000);     // -200 is the lowest in every save
    }
};

}  // namespace

void fill_world(Start& s, const Inputs& in, simlab::World& w, simlab::Symbols& sym, simlab::Diags& diags) {
    Filler f{s, in, w, sym, diags};
    w.nProv = s.map.max_provinces; w.nCountry = (int)s.countries.size();
    w.overseasDistance = s.overseas_distance;
    w.startDate = s.date.y * 10000 + s.date.m * 100 + s.date.d;
    if (sym.keyToVar.empty()) for (auto& [k, v] : s.keys) { sym.keyToVar.emplace(k, v); sym.varToKey.emplace(v, k); }
    f.tables(); f.provinces(); f.seaCosts(); f.countries(); f.discoveries(); f.ranks(); f.cardinals(); f.projects();
    for (size_t i = 0; i < w.country.size(); ++i) { set_reforms(s, w, w.nProv + (Ent)i, s.countries.data[i].reform_stack); }
    f.opinions();
}

// What the game rolls on a new game, with the distributions of 44 committed simulations and a day-0 save. Every country has its own
// generator, so a ruler does not depend on which other countries a version has. Integers only; the script's dice are not touched.
void roll(const Start& s, uint32_t seed, Inputs& in) {
    std::vector<int32_t> rivals;                                          // power projection without the great powers' share
    for (auto& [t, v] : in.power_projection) if (v < 10000) rivals.push_back(v);
    while (rivals.size() < 720) rivals.push_back(0);                      // the save lists only those above 0
    in.threatened.clear();
    for (auto& c : s.countries.data) {
        if (!c.exists || !c.government) continue;
        const std::string& tag = s.str(c.tag);
        uint64_t x = 0xcbf29ce484222325ull ^ ((uint64_t)seed * 0x9E3779B97F4A7C15ull);
        for (char ch : tag) x = (x ^ (unsigned char)ch) * 0x100000001b3ull;
        auto next = [&](uint32_t n) {                                     // 0 .. n-1
            x += 0x9E3779B97F4A7C15ull;
            uint64_t z = x;
            z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull; z = (z ^ (z >> 27)) * 0x94D049BB133111EBull; z ^= z >> 31;
            return (int)((z >> 32) * n >> 32);
        };
        RulerInput r;
        // no ruler in the history, or a regency: both get a new ruler. Each skill is the sum of two rolls of 0 to 3
        const bool fresh = !c.monarch.present || c.monarch.get("regent") == "yes";
        const int a = next(4) + next(4), d = next(4) + next(4), m = next(4) + next(4);
        if (fresh) { r.adm = a; r.dip = d; r.mil = m; }
        const int p = next(720), many = p < 35 ? 0 : p < 471 ? 1 : p < 652 ? 2 : 3;      // 35, 436, 181 and 68 of 720 rulers
        std::vector<Sym> pick;
        for (int k = 0; k < many; ++k) {
            Sym n = s.defs.personalities.size() ? s.defs.personalities.names[(size_t)next((uint32_t)s.defs.personalities.size())] : 0;
            if (n && std::find(pick.begin(), pick.end(), n) == pick.end()) pick.push_back(n);
        }
        if (c.monarch.personalities.empty()) { r.has_personalities = true; for (Sym n : pick) r.personalities.push_back(s.str(n)); }
        in.rulers[tag] = r;
        const int q = next(720);
        in.ai[tag] = q < 214 ? "ai_diplomat" : q < 404 ? "ai_capitalist" : q < 570 ? "ai_militarist" : "ai_balanced";
        if (next(1000) < 38) in.threatened.insert(tag);                   // 26 of 697
        const int32_t v = rivals[(size_t)next((uint32_t)rivals.size())];
        auto it = in.power_projection.find(tag);
        if (it == in.power_projection.end() || it->second < 10000) in.power_projection[tag] = v;
    }
}

// Rivals: as many as the country had in the saves of the pool, drawn by how often it had them. One that has chosen the country already counts eight times,
// which gives about as many mutual pairs as the saves have. A generator of its own per seed and country: the rulers stay as they were, and a country's
// draw does not depend on which others a version has, except through those that chose it.
void roll_rivals(const Start& s, uint32_t seed, Inputs& in) {
    if (!in.rivals.empty() || !in.opinion_table.empty()) return;
    auto mix = [](uint64_t z) { z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull; z = (z ^ (z >> 27)) * 0x94D049BB133111EBull; return z ^ (z >> 31); };
    std::vector<std::pair<uint64_t, std::string>> order;
    for (auto& c : s.countries.data) if (c.exists) if (const std::string& tag = s.str(c.tag); in.rival_pool.count(tag)) {
        uint64_t x = 0x84222325cbf29ce4ull ^ (((uint64_t)seed + 1) * 0x9E3779B97F4A7C15ull);
        for (char ch : tag) x = (x ^ (unsigned char)ch) * 0x100000001b3ull;
        order.emplace_back(mix(x), tag);
    }
    std::sort(order.begin(), order.end());
    std::map<std::string, std::set<std::string>> have;
    for (auto& [x, tag] : order) {
        int64_t all = 0;
        for (auto& [other, times] : in.rival_pool[tag]) all += times;
        const size_t many = (size_t)((all * 2 + in.rival_games) / (2 * in.rival_games));
        std::vector<std::pair<std::string, int64_t>> can;
        for (auto& [other, times] : in.rival_pool[tag]) if (const int k = s.country(other); k >= 0 && s.countries.data[(size_t)k].exists)
            can.emplace_back(other, (int64_t)times * (have.count(other) && have[other].count(tag) ? 8 : 1));
        while (have[tag].size() < many && !can.empty()) {
            int64_t sum = 0;
            for (auto& c : can) sum += c.second;
            x += 0x9E3779B97F4A7C15ull;
            int64_t at = (int64_t)((mix(x) >> 32) * (uint64_t)sum >> 32);
            size_t i = 0;
            while (at >= can[i].second) at -= can[i++].second;
            have[tag].insert(can[i].first);
            can.erase(can.begin() + (std::ptrdiff_t)i);
        }
    }
    for (auto& [tag, set] : have) if (!set.empty()) in.rivals[tag].assign(set.begin(), set.end());
}

// Country::reforms and what follows from them
void set_reforms(Start& s, simlab::World& w, Ent e, const std::vector<Sym>& stack) {
    simlab::Country& c = w.c(e);
    c.reforms.clear(); c.attributes.clear();
    std::unordered_map<Id, bool> on;
    auto set = [&](std::string_view k, bool v) { on[w.reformAttributes.intern(k)] = v; };
    for (Sym r : stack) if (const Block* b = r ? s.defs.reforms.get(r) : nullptr) {
        c.reforms.push_back(w.reforms.intern(s.str(r)));
        for (const Node& n : *b) if (n.has_key && !n.block && (n.val == "yes" || n.val == "no")) { if (n.val == "yes") set(n.key, true); }
        for (Block x = b->sub("custom_attributes"); x;) { for (const Node& n : x) if (n.has_key && !n.block) set(n.key, n.val == "yes"); break; }
    }
    for (auto& [k, v] : on) if (v) c.attributes.push_back(k);
    std::sort(c.attributes.begin(), c.attributes.end());
    const Id nomad = w.reformAttributes.find("nomad");
    c.nomad = nomad != NONE && std::binary_search(c.attributes.begin(), c.attributes.end(), nomad);
    c.tribal = c.government != NONE && w.governments.name(c.government) == "tribal";
}

}  // namespace world

namespace simlab {

void loadStart(World& w, Symbols& sym, const Files& files, const LoadOptions& opt, Diags& diags) {
    try {
        world::Inputs in = world::shipped_inputs();
        if (!opt.rollsFile.empty()) in.merge(world::read_file(opt.rollsFile), opt.rollsFile);
        world::Files f(files.src(), files.eu4(), [&](const std::string& rel) { return files.read(rel); });
        world::Date d{opt.startDate / 10000, opt.startDate / 100 % 100, opt.startDate % 100};
        auto s = std::shared_ptr<world::Start>(world::load_start(f, in, d));
        if (opt.rollSeed) {                                               // shipped values < rolled ones < the file
            in = world::shipped_inputs();
            world::roll(*s, opt.rollSeed, in);
            if (!opt.rollsFile.empty()) in.merge(world::read_file(opt.rollsFile), opt.rollsFile);
            s->inputs = in;
        }
        world::roll_rivals(*s, opt.rollSeed, in);                          // seed 0 has its fixed set too
        s->inputs.rivals = in.rivals;
        world::fill_world(*s, in, w, sym, diags);
        for (auto& [k, n] : s->problems) diags.add(Level::Warn, k + (n > 1 ? " (" + std::to_string(n) + "x)" : ""));
        for (auto& [k, n] : s->unsupported) diags.add(Level::Info, "history entry not applied: " + k + (n > 1 ? " (" + std::to_string(n) + "x)" : ""));
        for (auto& [k, n] : s->unknown_triggers) diags.add(Level::Info, "trigger taken as false in the start state: " + k + (n > 1 ? " (" + std::to_string(n) + "x)" : ""));
        w.loader = std::move(s);
    } catch (const world::Error& e) { throw Fatal(e.what()); }
}

}  // namespace simlab
