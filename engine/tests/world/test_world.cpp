// The rules of the start state and the modifier model, each on a made-up mod of 9 provinces.
#include <algorithm>
#include <functional>
#include <random>

#include "../../src/world/inputs.hpp"
#include "../../src/world/start.hpp"
#include "../support.hpp"

using namespace simlab;

namespace {

//   y=3   1 1 2 2 9 9 8 8        1-5 land, 6 wasteland, 7 lake, 8 and 9 sea. x wraps around: 1 touches 8.
//   y=2   1 1 2 2 9 9 8 8        5 is an island in sea 9
//   y=1   3 3 4 4 9 5 9 8        3-6 across the lake 7 only
//   y=0   3 7 6 6 9 9 9 8
const char* MAP[4] = {"11229988", "11229988", "33449598", "37669998"};

std::string bmp(int bits, const std::function<void(std::string&, int, int)>& pixel) {
    const int w = 8, h = 4, row = (w * bits / 8 + 3) & ~3;
    std::string s(54, '\0');
    auto le = [&](size_t at, uint32_t v, int n) { for (int i = 0; i < n; ++i) s[at + static_cast<size_t>(i)] = static_cast<char>(v >> (8 * i)); };
    s[0] = 'B'; s[1] = 'M';
    le(10, 54, 4); le(14, 40, 4); le(18, w, 4); le(22, h, 4); le(26, 1, 2); le(28, static_cast<uint32_t>(bits), 2);
    for (int y = 0; y < h; ++y) {
        std::string r;
        for (int x = 0; x < w; ++x) pixel(r, x, y);
        r.resize(static_cast<size_t>(row));
        s += r;
    }
    return s;
}

struct Mod {
    std::filesystem::path dir;
    std::map<std::string, std::string> f;
    Mod() {
        static int n = 0;
        dir = std::filesystem::temp_directory_path() / ("simlab-world-" + std::to_string(reinterpret_cast<uintptr_t>(this)) + "-" + std::to_string(++n));
        f["mod/descriptor.mod"] = "name=\"x\"\nreplace_path=\"common/ideas\"\n";
        f["mod/keys.txt"] = "Some_Key : aaa\nOther_Key : aab\n";
        f["mod/common/defines.lua"] = "NDefines = { NGame = {\n\tSTART_DATE = \"1400.1.1\",\n} }";
        f["mod/common/defines/a.lua"] = "NDefines.NGame.START_DATE = \"1356.12.31\"\n--NDefines.NGame.START_DATE = \"1.1.1\"\nNDefines.NCountry.YEARS_OF_NATIONALISM = 75,\nNDefines.NCountry.MAX_NATIONALISM = 10\n";
        std::string def = "province;red;green;blue;x;x\n";
        for (int i = 1; i <= 9; ++i) def += std::to_string(i) + ";" + std::to_string(i * 20) + ";1;2;P" + std::to_string(i) + ";x\n";
        f["mod/map/definition.csv"] = def;
        f["mod/map/default.map"] = "max_provinces = 11\nsea_starts = { 9 8 }\nlakes = { 7 }\nonly_used_for_random = { 10 }\n";
        f["mod/map/provinces.bmp"] = bmp(24, [](std::string& r, int x, int y) { r += '\2'; r += '\1'; r += static_cast<char>((MAP[3 - y][x] - '0') * 20); });
        // palette 0 grass, 1 hill; province 2: 2 against 2 (the lower index wins), 4: hills
        f["mod/map/terrain.bmp"] = bmp(8, [](std::string& r, int x, int y) { r += static_cast<char>(MAP[3 - y][x] == '4' || (MAP[3 - y][x] == '2' && x == 2) ? 1 : 0); });
        f["mod/map/terrain.txt"] = "categories = { grass = { terrain_override = { 1 } } hills = { local_years_of_nationalism = 5 terrain_override = { 3 1 } } }\n"
                                   "terrain = { a = { type = grass color = { 0 } } b = { type = hills color = { 1 } } }\n";
        f["mod/map/adjacencies.csv"] = "From;To;Type;Through;x;x;x;x;Comment\n1;5;sea;9;-1;-1;-1;-1;x\n2;5;canal;9;-1;-1;-1;-1;c\n-1;-1;;-1;-1;-1;-1;-1;-1\n";
        f["mod/map/area.txt"] = "a_area = { 2 1 }\nb_area = { color = { 1 2 3 } 4 3 5 6 }\n";
        f["mod/map/region.txt"] = "r_region = { areas = { b_area a_area } monsoon = { 1 2 } }\n";
        f["mod/map/superregion.txt"] = "s_superregion = { restrict_charter r_region }\n";
        f["mod/map/continent.txt"] = "old = { 1 2 3 4 5 6 }\nnew = { 4 }\nisland_check_provinces = { 1 }\n";
        f["mod/map/provincegroup.txt"] = "g = { 5 1 }\n";
        f["mod/map/climate.txt"] = "arid = { 2 }\nimpassable = { 6 }\n";
        // port position = fourth pair; 2: on sea 9; 1: on land, then to the right ... first sea found
        f["mod/map/positions.txt"] = "2 = { position = { 0 0 0 0 0 0 4.9 2.2 0 0 } }\n4 = { position = { 0 0 0 0 0 0 3.0 1.0 0 0 } }\n";
        f["mod/common/country_tags/0.txt"] = "FRA = \"countries/f.txt\"\nENG = \"countries/e.txt\"\nBOH = \"countries/e.txt\"\n";
        f["mod/common/countries/f.txt"] = "historical_idea_groups = { off_ideas trade_ideas war_ideas sea_ideas }\n";
        f["mod/common/countries/e.txt"] = "color = { 1 2 3 }\n";
        f["mod/common/religions/0.txt"] = "christian = { catholic = { color = { 1 1 1 } country = { global_autonomy = 0.1 } } orthodox = { color = { 1 1 1 } misguided_heretic = yes } }\n"
                                          "pagan = { spirits = { color = { 1 1 1 } } late = { color = { 1 1 1 } date = 1500.1.1 } }\n";
        f["mod/common/cultures/0.txt"] = "west = { male_names = { a } french = { primary = FRA } breton = { } }\nother = { english = { } }\n";
        f["mod/common/tradegoods/0.txt"] = "grain = { }\n";
        f["mod/common/buildings/0.txt"] = "fort = { }\n";
        f["mod/common/subject_types/0.txt"] = "vassal = { }\n";
        f["mod/common/factions/0.txt"] = "FC_CL = { modifier = { global_autonomy = 0.05 } }\nFC_BU = { modifier = { build_cost = -0.1 } }\n";
        f["mod/common/institutions/0.txt"] = "Law = { bonus = { all_power_cost = -0.2 max_absolutism = 20 } history = { is_year = 1000 OR = { province_id = 1 province_id = 4 } NOT = { check_key = { lhs = Some_Key value = 1 } } } }\n";
        f["mod/common/governments/0.txt"] = "pre_dharma_mapping = { }\nmonarchy = { basic_reform = basic reform_levels = { one = { reforms = { a1 a2 } } two = { reforms = { b1 } } } }\n";
        f["mod/common/government_reforms/0.txt"] = "basic = { monarchy = yes modifiers = { build_cost = 0.01 } }\na1 = { modifiers = { build_cost = 0.02 } }\na2 = { modifiers = { build_cost = 0.04 } }\n"
                                                   "b1 = { custom_attributes = { special = yes } }\nfree = { free_city = yes modifiers = { build_cost = 0.08 } }\nPol_Provincial3 = { modifiers = { trade_range = 0.5 } }\nelected_horde = { nomad = yes republic = yes }\n";
        f["mod/common/government_ranks/0.txt"] = "1 = { reinforce_cost_modifier = -0.2 }\n2 = { reinforce_cost_modifier = -0.1 }\n";
        f["mod/common/technology.txt"] = "groups = { western = { start_level = 5 } }\n";
        f["mod/common/technologies/adm.txt"] = "monarch_power = ADM\nahead_of_time = { all_power_cost = 0.5 }\n";
        for (int i = 0; i < 9; ++i) f["mod/common/technologies/adm.txt"] += "technology = { year = " + std::to_string(1290 + 10 * i) + (i == 4 || i == 6 ? " allowed_idea_groups = 1" : "") + " }\n";
        f["mod/common/tradenodes/0.txt"] = "n = { location = 2 members = { 4 1 2 } }\nm = { location = 3 outgoing = { name = n } members = { 3 5 } }\n";
        f["mod/common/ideas/0.txt"] = "fr_ideas = { free = yes trigger = { tag = FRA } start = { build_cost = 0.001 } fr_1 = { build_cost = 0.002 } bonus = { build_cost = 0.004 } }\n"
                                      "off_ideas = { category = ADM trigger = { tag = ENG } off_1 = { } }\n"
                                      "trade_ideas = { category = ADM fr_1 = { build_cost = 9 } }\nwar_ideas = { category = ADM w_1 = { } }\nsea_ideas = { category = DIP s_1 = { } }\n"
                                      "default_ideas = { free = yes }\n";
        f["eu4/common/ideas/9.txt"] = "vanilla_ideas = { free = yes trigger = { always = yes } }\n";            // replaced folder: must not be seen
        f["eu4/common/tradegoods/1.txt"] = "wine = { }\n";                                                      // merged folder
        f["mod/common/static_modifiers/0.txt"] =
            "base_values = { build_cost = 0.1 army_tradition_decay = 0.05 max_absolutism = 20 }\nstability = { all_power_cost = -0.01 }\nnegative_stability = { production_efficiency = 0.005 }\ncorruption = { all_power_cost = 0.5 }\n"
            "legitimacy = { global_autonomy = -0.5 }\ncity = { local_autonomy = 1.8 }\nlocal_autonomy = { local_autonomy = -1.5 }\nnationalism = { local_autonomy = 0.002 }\n"
            "occupied = { local_autonomy = 0.2 }\nnon_core = { local_autonomy = 0.6 min_local_autonomy = 75 }\nsame_culture_group = { local_autonomy = 0.05 }\nnon_accepted_culture = { local_autonomy = 0.1 }\n"
            "national_defense = { local_build_time = 0.07 }\nrepublican_tradition = { trade_efficiency = 0.5 }\nhorde_unity = { trade_steering = 0.5 }\n"
            "arid = { local_build_cost = 0.15 }\nstates_in_hre = { reinforce_cost_modifier = -0.001 }\n";
        f["mod/common/event_modifiers/0.txt"] = "men = { local_manpower = 2.5 }\nfew = { local_manpower = 0.0129 }\nauto = { local_autonomy = -0.4 build_cost = 0.3 }\n";
        f["mod/common/ruler_personalities/0.txt"] = "builder_personality = { build_cost = -0.1 }\n";
        f["mod/common/opinion_modifiers/0.txt"] = "same_religion = { opinion = 25 }\nmisguided_heretic = { opinion = -25 }\nmisguided_heretic_border = { opinion = -35 }\ndifferent_religions_group = { opinion = -50 }\n";
        auto prov = [&](int i, const std::string& t) { f["mod/history/provinces/" + std::to_string(i) + " - x.txt"] = t; };
        const std::string city = "culture = french\nreligion = catholic\ntrade_goods = grain\nbase_tax = 2\nbase_production = 1\nbase_manpower = 1\n";
        prov(1, city + "owner = FRA\nadd_core = FRA\nset_key = { lhs = Some_Key value = 12.3456 }\nset_province_flag = f1\n1300.1.1 = { set_province_flag = f2 clr_province_flag = f1 }\n1357.1.1 = { owner = ENG }\n");
        prov(2, city + "owner = ENG\nadd_core = FRA\nculture = breton\n1350.1.1 = { owner = FRA controller = ENG }\n");
        prov(3, city + "owner = ENG\nculture = english\nadd_permanent_province_modifier = { name = men duration = -1 }\nadd_province_modifier = { name = men duration = -1 }\nhre = yes\n");
        prov(4, city + "owner = FRA\nadd_core = FRA\nculture = english\nfort = yes\nunknown_thing = 3\n");
        prov(5, "add_nationalism = 30\nnative_size = 3\nculture = french\nreligion = spirits\n");
        f["mod/history/countries/FRA - France.txt"] =
            "government = monarchy\nadd_government_reform = a1\nadd_government_reform = free\nadd_government_reform = a2\ngovernment_rank = 1\ntechnology_group = western\nreligion = catholic\nprimary_culture = french\n"
            "capital = 1\nadd_absolutism = 30\nset_key = { lhs = Other_Key value = -0.5 }\n1300.1.1 = { add_adm_tech = 3 Stab_Add2 = yes }\n1340.1.1 = { monarch = { name = \"A\" ADM = 4 DIP = 5 MIL = 6 dynasty = \"D\" } add_ruler_personality = builder_personality }\n";
        f["mod/history/countries/ENG - England.txt"] = "government = monarchy\ntechnology_group = western\nreligion = orthodox\nprimary_culture = english\ncapital = 3\n";
        f["mod/history/countries/BOH - Bohemia.txt"] = "government = monarchy\nreligion = catholic\nprimary_culture = french\ncapital = 3\n";
        f["mod/history/diplomacy/0.txt"] = "1300.1.1 = { emperor = BOH }\n1355.1.1 = { emperor = ENG }\n1400.1.1 = { emperor = FRA }\n"
                                           "alliance = { first = FRA second = ENG start_date = 1356.12.31 end_date = 1400.1.1 }\nalliance = { first = FRA second = BOH start_date = 1300.1.1 end_date = 1400.1.1 }\n"
                                           "royal_marriage = { first = FRA second = ENG start_date = 1300.1.1 end_date = 1356.12.31 }\n";
        f["mod/history/wars/0.txt"] = "name = \"W\"\n1340.1.1 = { add_attacker = ENG add_defender = FRA add_defender = BOH }\n1360.1.1 = { rem_attacker = ENG }\n";
    }
    ~Mod() { std::error_code e; std::filesystem::remove_all(dir, e); }
    void write() {
        for (auto& [rel, text] : f) {
            std::filesystem::create_directories((dir / rel).parent_path());
            std::ofstream(dir / rel, std::ios::binary) << text;
        }
    }
    std::string src() const { return (dir / "mod").string(); }
    std::string eu4() const { return (dir / "eu4").string(); }
};

struct Loaded {
    World w; Symbols sym; Diags d; std::unique_ptr<Files> files; std::unique_ptr<WorldOps> ops;
    explicit Loaded(Mod& m, const std::string& rolls = "", uint32_t seed = 0) {
        LoadOptions o;
        o.rollSeed = seed;
        if (!rolls.empty()) { m.f["rolls.json"] = rolls; o.rollsFile = (m.dir / "rolls.json").string(); }
        m.write();
        files = std::make_unique<Files>(m.src(), m.eu4());
        loadStart(w, sym, *files, o, d);
        ops = makeWorldOps(w, sym, *files, d);
        for (auto& x : w.initMods) ops->modifierAdded(x.ent, x.mod.mod);
    }
    Fx get(const char* figure, Ent e) { const int h = ops->bind(figure); return h == NONE ? -999999 : ops->value(h, e); }
    void add(const char* effect, Ent e, Fx x) { ops->apply(ops->bindEffect(effect), e, x); }
    bool said(const std::string& part) const { for (auto& x : d.list) if (x.msg.find(part) != std::string::npos) return true; return false; }
};
template <class F> bool throws(F f) { try { f(); } catch (const std::exception&) { return true; } return false; }

using V = std::vector<Ent>;

void reader() {
    world::Doc d("a = 1 # c = 2\nb={x y \"p q\" z=\"\"} c { 1 } }\nd >= 3 \"open");
    EQUAL(d.root().get("a"), "1"); EQUAL(d.root().get("c"), "");
    EQUAL(d.root().sub("b").items().size(), 3u); EQUAL(d.root().sub("b").items()[2], "p q");
    EQUAL(d.root().get("d"), "3");                                     // a surplus brace does not end the file
    bool ok;
    EQUAL(world::fixed("-12.3459", &ok), -12345); CHECK(ok);
    EQUAL(world::fixed(".5"), 500); EQUAL(world::fixed("10feudal", &ok), 10000); CHECK(!ok);
    EQUAL(world::fixed("99999999999"), INT32_MAX);
    world::Date t; CHECK(world::parse_date("1356.12.31", t)); CHECK(!world::parse_date("1356.12", t)); CHECK(world::parse_date("450.1.l", t)); EQUAL(t.y, 450); CHECK(!world::parse_date("a.1.1", t));
}

void map() {
    Mod m; Loaded l(m); World& w = l.w;
    EQUAL(w.startDate, 13561231);                                      // the last file wins, a comment does not
    CHECK(w.neighbors[1] == (V{2, 3, 5, 8}));                          // 8 around the edge of the map, 5 by the strait
    CHECK(w.neighbors[2] == (V{1, 4, 9}));                             // no diagonal, no canal
    CHECK(w.p(6).kind == Kind::Wasteland); CHECK(w.p(7).kind == Kind::Lake); CHECK(w.p(8).kind == Kind::Sea); CHECK(w.p(10).kind == Kind::Random);
    CHECK(!w.p(10).onMap);
    CHECK(w.p(1).hasPort); CHECK(w.p(2).hasPort); CHECK(!w.p(5).seaZone == false);
    EQUAL(w.p(3).hasPort, true);                                       // sea 8 around the edge; the lake would not count
    EQUAL(w.p(2).seaZone, 9);                                          // under the port
    EQUAL(w.p(4).seaZone, 9);                                          // right of the port
    CHECK(w.p(5).isIsland); CHECK(!w.p(4).isIsland);
    EQUAL(w.terrains.name(w.p(1).terrain), "grass");                   // the first list names it
    EQUAL(w.terrains.name(w.p(3).terrain), "hills"); EQUAL(w.terrains.name(w.p(2).terrain), "grass"); EQUAL(w.terrains.name(w.p(4).terrain), "hills");
    CHECK(w.areaProvinces[0] == (V{2, 1})); CHECK(w.regionProvinces[0] == (V{4, 3, 5, 6, 2, 1})); CHECK(w.groupProvinces[0] == (V{5, 1}));
    CHECK(w.nodeProvinces[0] == (V{4, 1, 2})); CHECK(w.seaStarts == (V{9, 8}));
    EQUAL(w.continents.name(w.p(4).continent), "old");
    EQUAL(w.p(5).tradeNode, w.tradeNodes.find("m"));
}

void history() {
    Mod m; Loaded l(m); World& w = l.w;
    const Ent F = w.tag("FRA"), E = w.tag("ENG"), B = w.tag("BOH");
    EQUAL(F, w.nProv + 4);
    CHECK(w.c(F).owned == (V{1, 4, 2}));                               // a province gained later goes to the end; 1357 is not reached
    CHECK(w.c(E).owned == (V{3}));
    EQUAL(w.p(2).controller, E); EQUAL(w.p(5).owner, NONE); CHECK(!w.p(5).isCity);
    EQUAL(w.initVars.size(), 2u); EQUAL(w.initVars[0].value, 12345); EQUAL(w.initVars[1].value, -500);
    EQUAL(w.initMods.size(), 1u); EQUAL(w.initMods[0].mod.permanent, 1);                              // the second one of a name is not added
    EQUAL(w.initFlags.size(), 1u); EQUAL(l.sym.provinceFlags.name(w.initFlags[0].flag), "f2");
    CHECK(w.tradeGoods.find("wine") != NONE); CHECK(w.ideaGroups.find("vanilla_ideas") == NONE);
    EQUAL(w.emperor, E);
    CHECK(w.c(F).allies == (V{E})); CHECK(w.c(B).allies.empty());                                     // starts today counts; BOH does not exist
    CHECK(w.c(F).atWar); CHECK(w.c(F).warWith == (V{E})); CHECK(!w.c(B).atWar);
    CHECK(l.said("unknown_thing"));
    CHECK(w.p(4).buildings[static_cast<size_t>(w.buildings.find("fort"))] == 1);
    EQUAL(w.enabledReligions.size(), 3u);
    EQUAL(w.p(5).nationalism, 10000);                                  // the maximum of the defines
}

void countries() {
    Mod m; Loaded l(m); World& w = l.w;
    const Ent F = w.tag("FRA"), E = w.tag("ENG");
    Country& f = w.c(F);
    EQUAL(f.stability, 2000); EQUAL(w.c(E).stability, 0);
    EQUAL(f.admTech, 8);
    EQUAL(f.rank, 1); EQUAL(w.c(E).rank, 6);                           // the emperor
    EQUAL(w.c(w.tag("BOH")).rank, 2);                                  // none given
    EQUAL(f.reforms.size(), 3u);                                       // basic, the last one of level one, the free one
    EQUAL(w.reforms.name(f.reforms[1]), "a2");
    EQUAL(f.ruler.adm, 4); EQUAL(f.ruler.mil, 6); CHECK(!f.ruler.rolled); EQUAL(f.ruler.personalities.size(), 1u);
    EQUAL(w.c(E).ruler.adm, 3); CHECK(w.c(E).ruler.rolled);
    // off_ideas is not allowed, war_ideas has the category of trade_ideas: trade and sea fill the two slots
    EQUAL(f.ideas.size(), 3u); EQUAL(w.ideaGroups.name(f.ideas[1].group), "trade_ideas"); EQUAL(w.ideaGroups.name(f.ideas[2].group), "sea_ideas");
    EQUAL(f.ideas[1].count, 7); EQUAL(f.ideas[2].count, 4);
    // present in 1 and 4 (Some_Key of the history does not count yet): 8 of 12 development
    EQUAL(w.p(1).institutions[0], 100000); EQUAL(w.p(2).institutions[0], 0); EQUAL(f.embraced[0], 1); EQUAL(w.c(E).embraced[0], 0);
    // two monthly steps: 5 + 2 * 6 = 17, and 11 without a ruler, minus a twelfth of 5 % twice; both are at war: a quarter more
    EQUAL(f.armyTradition, 21074); EQUAL(w.c(E).armyTradition, 13636);
    EQUAL(f.absolutism, 20000);                                        // cut to the maximum without the institution's 20
    const auto rule = [&](const char* a, const char* b) {              // without what the shipped inputs add for these real tags
        const auto& more = world::shipped_inputs().opinions; const auto it = more.find({a, b});
        return w.opinion(w.tag(a), w.tag(b)) - (it == more.end() ? 0 : it->second);
    };
    EQUAL(rule("FRA", "ENG"), -35000); EQUAL(rule("ENG", "FRA"), -35000); EQUAL(rule("FRA", "BOH"), 25000);
}

void modifiers() {
    Mod m; Loaded l(m); World& w = l.w;
    const Ent F = w.tag("FRA"), E = w.tag("ENG");
    // base .1, basic .01, a2 .04, free .08, fr_ideas .001 + .002 + .004, trade_ideas .002 (first definition of fr_1), personality -.1, faction BU -.1
    EQUAL(l.get("modifier:build_cost", F), 100 + 10 + 40 + 80 + 7 + 2 - 100 - 100);
    // corruption 12.349 -> 0.123 * 0.5 = 0.061; stability 2 * -0.01; institution -0.2; tech 8 is of 1370
    l.add("add_corruption", F, 12349);
    EQUAL(l.get("modifier:all_power_cost", F), 61 - 20 - 200 + 500);
    EQUAL(l.get("modifier:production_efficiency", F), 0);
    l.add("add_stability", F, -5000);
    EQUAL(w.c(F).stability, -3000); EQUAL(l.get("modifier:production_efficiency", F), -15);
    EQUAL(l.get("modifier:global_autonomy", F), 100 - 250);            // religion, legitimacy 100
    EQUAL(l.get("modifier:reinforce_cost_modifier", E), -1);           // rank 6 has no entry here; one member state
    // provinces
    // autonomy of a new game: another culture 10, no core of the owner 30; the country's average counts at least the minimum of a province (75)
    EQUAL(l.get("local_autonomy", 1), 0); EQUAL(l.get("local_autonomy", 2), 10000); EQUAL(l.get("local_autonomy", 3), 75000); EQUAL(l.get("local_autonomy", 4), 10000);
    l.ops->gameStarted(); EQUAL(l.get("average_autonomy", F), 6666); EQUAL(l.get("average_autonomy", E), 75000);
    EQUAL(l.get("modifier:local_autonomy", 1), 1800);
    EQUAL(l.get("modifier:local_autonomy", 2), 1800 + 200 + 100 - 150);      // occupied; Breton is foreign to the occupier ENG
    EQUAL(l.get("modifier:local_autonomy", 3), 1800 + 600 - 1125);            // no core
    const Id breton = w.p(2).culture;                                  // of the group of FRA, which rank 6 accepts as a whole
    CHECK(!w.accepts(w.c(F), breton)); w.c(F).rank = 6; CHECK(w.accepts(w.c(F), breton)); w.c(F).rank = 1;
    EQUAL(l.get("modifier:local_autonomy", 4), 1800 + 100 - 150);
    EQUAL(l.get("modifier:local_build_cost", 2), 150); EQUAL(l.get("modifier:local_autonomy", 5), 0);
    const Id any = l.sym.modifiers.intern("no_such_modifier");
    auto follow = [&] { l.ops->modifierAdded(1, any); l.ops->modifierRemoved(1, any); };       // the static modifier follows with the next modifier
    l.add("add_local_autonomy", 1, 33390); EQUAL(l.get("modifier:local_autonomy", 1), 1800); follow();
    EQUAL(l.get("modifier:local_autonomy", 1), 1800 - 499);            // -1.5 * 0.333, cut
    l.add("add_local_autonomy", 1, 99999); EQUAL(l.get("local_autonomy", 1), 100000);
    l.add("add_local_autonomy", 1, -100000); follow(); EQUAL(l.get("modifier:local_autonomy", 1), 1800);
    // an increase starts at the minimum of a province without a core, a decrease goes below it; the script is told the minimum at least
    l.add("add_local_autonomy", 3, 1000); EQUAL(l.get("local_autonomy", 3), 76000); EQUAL(w.p(3).localAutonomy, 76000);
    l.add("add_local_autonomy", 3, -40000); EQUAL(l.get("local_autonomy", 3), 75000); EQUAL(w.p(3).localAutonomy, 36000); EQUAL(l.get("modifier:local_autonomy", 3), 1800 + 600 - 1125);
    l.add("add_local_autonomy", 3, 1000); EQUAL(w.p(3).localAutonomy, 76000);
    // event modifiers
    const Id men = l.sym.modifiers.intern("men"), few = l.sym.modifiers.intern("few"), aut = l.sym.modifiers.intern("auto");
    CHECK(l.ops->modifierExists(men)); CHECK(!l.ops->modifierExists(l.sym.modifiers.intern("nothing")));
    EQUAL(l.get("max_manpower", E), 2500); EQUAL(l.get("max_manpower", F), 1000);                     // at least 1
    l.ops->modifierAdded(1, men); l.ops->modifierAdded(4, few); l.ops->modifierAdded(2, men);
    EQUAL(l.get("max_manpower", F), 2512);                             // 2 is held by the enemy
    l.ops->modifierRemoved(1, men); l.ops->modifierRemoved(1, men);    // the second one is not there
    EQUAL(l.get("max_manpower", F), 1000);
    l.add("add_manpower", E, -100000); EQUAL(l.get("manpower", E), 0); l.add("add_manpower", E, 100000); EQUAL(l.get("manpower", E), 2500);
    l.ops->modifierAdded(4, aut); EQUAL(l.get("modifier:local_autonomy", 4), 1900 - 400 - 150);
    // a province changes hands
    const int64_t epoch = w.epoch;
    l.ops->cedeProvince(3, F);
    CHECK(w.epoch > epoch); CHECK(w.c(F).owned == (V{1, 4, 2, 3})); CHECK(w.c(E).owned.empty());
    EQUAL(l.get("max_manpower", F), 2512); EQUAL(l.get("max_manpower", E), 1000); EQUAL(l.get("nationalism", 3), 80000); EQUAL(l.get("modifier:local_autonomy", 3), 1800 + 600 + 100 + 160 - 1140);   // autonomy 76
    CHECK(w.p(3).state);                                               // F has a state in that area (province 4)
    { Mod m2; Loaded k(m2); CHECK(k.w.p(1).state); k.ops->cedeProvince(1, k.w.tag("ENG")); CHECK(!k.w.p(1).state); }      // ENG has nothing there: a territory
    l.ops->setCapital(F, 4); EQUAL(w.c(F).capital, 4); CHECK(w.capitalOf[4] == (V{F})); CHECK(w.capitalOf[1].empty());
    // reforms: one per level
    l.ops->addReform(F, w.reforms.find("a1")); EQUAL(w.c(F).reforms.size(), 3u);
    l.ops->addReform(F, w.reforms.find("b1")); EQUAL(w.c(F).reforms.size(), 4u);
    CHECK(std::find(w.c(F).attributes.begin(), w.c(F).attributes.end(), w.reformAttributes.find("special")) != w.c(F).attributes.end());
    EQUAL(l.get("modifier:build_cost", F), 100 + 10 + 20 + 80 + 7 + 2 - 100 - 100);
    l.ops->defineRuler(F, 1, 2, 3); EQUAL(l.get("ADM", F), 1000); EQUAL(l.get("legitimacy", F), 50000); EQUAL(l.get("modifier:build_cost", F), 100 + 10 + 20 + 80 + 7 + 2 - 100);
    // figures
    EQUAL(l.get("religion", 5), 3000); EQUAL(l.get("religion", 7), -1000); EQUAL(l.get("trigger_value:num_of_cities", F), 4000);
    EQUAL(l.get("trigger_value:absolutism", F), 20000); EQUAL(l.get("no_such_thing", F), -999999); EQUAL(l.get("Law", 4), 100000);
    l.add("add_base_tax", 1, 1900); EQUAL(l.get("base_tax", 1), 3000); l.add("add_base_tax", 1, -64000); EQUAL(l.get("base_tax", 1), 0);
    EQUAL(l.get("development", 1), 2000);
}

// what the autonomy of all provinces in POP_Init showed (docs/VALIDATION.md)
void autonomyRules() {
    Mod m; Loaded l(m, "{\"countries\": {\"ENG\": {\"legitimacy\": 29.9, \"absolutism\": 30}}}"); World& w = l.w;
    const Ent F = w.tag("FRA"), E = w.tag("ENG"), B = w.tag("BOH");
    CHECK(w.c(F).defending); CHECK(!w.c(B).defending); CHECK(!w.c(E).defending);                       // the leader of the defence only
    EQUAL(l.get("modifier:local_build_time", 1), 70);
    EQUAL(l.get("modifier:local_build_time", 2), 0);                   // held by the enemy
    EQUAL(l.get("modifier:local_build_time", 4), 0);                   // another culture group
    EQUAL(l.get("legitimacy", E), 29900); EQUAL(l.get("absolutism", E), 30000);                         // over any cap
    l.ops->addReform(F, w.reforms.find("Pol_Provincial3")); EQUAL(l.get("modifier:trade_range", F), 0);
    l.ops->addReform(F, w.reforms.find("elected_horde"));
    w.c(F).republicanTradition = 100000; w.c(F).hordeUnity = 100000; l.ops->recompute();
    CHECK(w.c(F).nomad); EQUAL(l.get("modifier:trade_efficiency", F), 500); EQUAL(l.get("modifier:trade_steering", F), 250);      // both
    // the first tradition comes from the history's ruler, but from the rolled one after a regency
    const char* six = "{\"rulers\": {\"ENG\": {\"mil\": 6}}}";
    const auto tradition = [&](const char* regent) {
        Mod n; n.f["mod/history/countries/ENG - England.txt"] += std::string("1340.1.1 = { monarch = { name = \"R\" ADM = 3 DIP = 3 MIL = 3 ") + regent + " } }\n";
        Loaded k(n, six); return k.get("army_tradition", k.w.tag("ENG"));
    };
    CHECK(tradition("regent = yes") > tradition("") + 5000);
}

// modifiers bound to a place, to luck and to a kind of subject (saves of the first day)
void placed() {
    Mod m;
    m.f["mod/history/provinces/1 - x.txt"] += "1356.1.1 = { spawn_rebels = { type = x size = 4 } }\n";
    m.f["mod/common/static_modifiers/1.txt"] = "under_siege = { build_time = 0.25 local_build_time = 0.5 }\nluck = { merchants = 1 }\nbonus = { sailors = 2 }\nnever = { sailors = 9 }\n";
    m.f["mod/common/historial_lucky.txt"] = "XXX = { }\nBOH = { }\nENG = { NOT = { is_year = 1400 } }\nFRA = { is_year = 1400 }\n";
    m.f["mod/common/great_projects/0.txt"] = "arsenal = { start = 1 date = 1104.1.1 starting_tier = 1 tier_1 = { province_modifiers = { local_ship_cost = -0.1 } area_modifier = { local_defensiveness = 0.2 } country_modifiers = { navy_tradition = 0.5 } } }\n"
                                             "canal = { start = 1 date = 1869.1.1 starting_tier = 3 tier_3 = { province_modifiers = { local_ship_cost = 9 } } }\n";
    m.f["mod/common/subject_types/0.txt"] = "base = { modifier_subject = { modifier = never } }\nvassal = { copy_from = base has_overlords_ruler = yes modifier_subject = clear\n"
                                            "modifier_subject = { modifier = bonus trigger = { NOT = { total_development = 100 } } } modifier_subject = { modifier = never trigger = { total_development = 100 } } }\n";
    m.f["mod/history/diplomacy/0.txt"] = "1300.1.1 = { emperor = BOH }\ndependency = { first = FRA second = ENG subject_type = vassal start_date = 1300.1.1 end_date = 1400.1.1 }\n";
    Loaded l(m); World& w = l.w; const Ent F = w.tag("FRA"), E = w.tag("ENG");
    EQUAL(l.get("modifier:local_build_time", 1), 500 + 70); EQUAL(l.get("modifier:build_time", F), 250); EQUAL(l.get("modifier:build_time", E), 0);      // counts for the owner
    EQUAL(l.get("modifier:local_ship_cost", 1), -100); EQUAL(l.get("modifier:local_defensiveness", 2), 200); EQUAL(l.get("modifier:local_defensiveness", 4), 0);
    EQUAL(l.get("modifier:navy_tradition", F), 500); EQUAL(l.get("modifier:sailors", E), 2000); EQUAL(l.get("modifier:sailors", F), 0);
    EQUAL(l.get("modifier:merchants", E), 1000); EQUAL(l.get("modifier:merchants", F), 0);              // BOH has no province, FRA has to wait
    // a junior rules with the right of its lord
    const Fx before = l.get("modifier:global_autonomy", E); l.add("add_legitimacy", F, -10000);
    EQUAL(l.get("modifier:global_autonomy", E), before + 50);
    {   // a trade league: its leader gains by the number of members; BOH has no province, a subject would not count
        Mod n;
        n.f["mod/common/static_modifiers/2.txt"] = "scaled_trade_league_leader = { global_trade_power = 0.03 }\nin_trade_league = { diplomatic_upkeep = -1 }\n";
        n.f["mod/history/diplomacy/1.txt"] = "alliance = { first = FRA second = ENG trade_league = 1 start_date = 1356.1.1 end_date = 1400.1.1 }\nalliance = { first = FRA second = BOH trade_league = 1 start_date = 1356.1.1 end_date = 1400.1.1 }\n";
        Loaded k(n);
        EQUAL(k.get("modifier:global_trade_power", F), 60); EQUAL(k.get("modifier:global_trade_power", E), 0); EQUAL(k.get("modifier:diplomatic_upkeep", E), -1000);
    }
    l.add("add_devastation", 1, 10500); EQUAL(l.get("devastation", 1), 10000);                            // whole points
}

// rivals: -75 for one's own; -25 for the one that has chosen the country, only if it comes earlier in the list; rolled from the pool by seed
void rivals() {
    Mod m;
    m.f["mod/common/opinion_modifiers/9.txt"] = "rival = { opinion = -75 }\nenemy = { opinion = -25 }\n";
    auto pair = [&](const std::string& rolls, uint32_t seed = 0) { Loaded l(m, rolls, seed); return std::pair{l.w.opinion(l.w.tag("FRA"), l.w.tag("ENG")), l.w.opinion(l.w.tag("ENG"), l.w.tag("FRA"))}; };
    const auto none = pair("{\"rival_pool\": {}}");
    const auto zero = pair("{\"rival_pool\": {}, \"opinions\": {\"FRA\": {\"ENG\": 0}}}");
    auto low = [](Fx x) { return std::max(x, -200000); };                    // the lowest opinion there is
    Loaded l(m); const bool franceFirst = l.w.tag("FRA") < l.w.tag("ENG");
    const auto fr = pair("{\"rivals\": {\"FRA\": [\"ENG\"]}}"), en = pair("{\"rivals\": {\"ENG\": [\"FRA\"]}}");
    EQUAL(fr.first, low(none.first - 75000)); EQUAL(fr.second, low(none.second - (franceFirst ? 25000 : 0)));
    EQUAL(en.second, low(none.second - 75000)); EQUAL(en.first, low(none.first - (franceFirst ? 0 : 25000)));
    // seen in every game of the pool: always drawn; in half of them: some seeds; the opinion table of a save already contains its rivals
    const std::string always = "{\"rival_pool\": {\"games\": 2, \"FRA\": {\"ENG\": 2}}}", some = "{\"rival_pool\": {\"games\": 2, \"FRA\": {\"ENG\": 1, \"XXX\": 1}}}";
    for (uint32_t seed = 0; seed < 5; ++seed) EQUAL(pair(always, seed).first, low(none.first - 75000));
    EQUAL(pair(some, 3).first, pair(some, 3).first);
    EQUAL(pair("{\"rivals\": {\"FRA\": [\"ENG\"]}, \"opinion_table\": {\"FRA\": {\"ENG\": -7}}}").first, -7000);
    // modifiers of the history, both directions of the mutual one
    Mod h; h.f["mod/common/opinion_modifiers/9.txt"] = "grudge = { opinion = -100 }\n";
    h.f["mod/history/countries/ENG - England.txt"] += "1340.1.1 = { add_mutual_opinion_modifier_effect = { scope_country = FRA opinion_modifier = grudge } add_opinion = { who = BOH modifier = grudge } }\n";
    Loaded g(h); EQUAL(g.w.opinionMods.size(), size_t{3});
    const Fx before = g.w.opinion(g.w.tag("FRA"), g.w.tag("ENG"));
    g.w.removeOpinion(g.w.tag("FRA"), g.w.tag("ENG"), g.sym.modifiers.intern("grudge"));
    EQUAL(g.w.opinion(g.w.tag("FRA"), g.w.tag("ENG")), before + 100000); EQUAL(g.w.opinionMods.size(), size_t{2});
    // by the personality of the holder's AI
    for (auto& [ai, d] : std::vector<std::pair<std::string, Fx>>{{"ai_diplomat", 40000}, {"ai_capitalist", 30000}, {"ai_militarist", 10000}, {"ai_balanced", 20000}})
        EQUAL(pair("{\"rival_pool\": {}, \"opinions\": {\"FRA\": {\"ENG\": 0}}, \"ai\": {\"FRA\": \"" + ai + "\"}, \"opinion_ai\": {\"FRA\": {\"ENG\": [40, 30, 10, 20]}}}").first, zero.first + d);
    Loaded x(m, always, 7), y(m, "{\"rival_pool\": {}}", 7);                    // the rulers do not move
    EQUAL(x.w.c(x.w.tag("ENG")).ruler.adm, y.w.c(y.w.tag("ENG")).ruler.adm); EQUAL(x.w.c(x.w.tag("ENG")).ruler.mil, y.w.c(y.w.tag("ENG")).ruler.mil);
}

// The static modifier of the autonomy keeps the old one until a modifier of the province changes; a minimum that moves later does not change what counts
void autonomyLags() {
    Mod m;
    m.f["mod/common/static_modifiers/9.txt"] = "local_autonomy = { local_manpower_modifier = -0.01 }\n";
    m.f["mod/common/event_modifiers/9.txt"] = "floor = { min_local_autonomy = 40 }\nplain = { local_tax_modifier = 1 }\n";
    Loaded l(m); const int aut = l.ops->bind("local_autonomy"), mp = l.ops->bind("modifier:local_manpower_modifier");
    const Id floor = l.sym.modifiers.intern("floor"), plain = l.sym.modifiers.intern("plain");
    l.add("set_local_autonomy", 1, 20000); l.ops->modifierAdded(1, plain); l.ops->modifierRemoved(1, plain);
    const Fx at20 = l.ops->value(mp, 1);
    l.add("add_local_autonomy", 1, 30000);
    EQUAL(l.ops->value(aut, 1), 50000); EQUAL(l.ops->value(mp, 1), at20);
    l.ops->modifierAdded(1, plain);
    CHECK(l.ops->value(mp, 1) < at20);
    l.add("set_local_autonomy", 1, 10000);
    l.ops->modifierAdded(1, floor); EQUAL(l.ops->value(aut, 1), 10000);
    l.add("add_local_autonomy", 1, 0); EQUAL(l.ops->value(aut, 1), 40000);
    l.ops->modifierRemoved(1, floor); EQUAL(l.ops->value(aut, 1), 40000);
}

// The cost of ways at sea: 9.1 a degree, half for each sea province, 1 for the port; the wind makes one direction cheaper and the other dearer
void seaCosts() {
    auto load = [](const std::string& wind) {
        Mod m; m.f["mod/common/defines/z.lua"] = "NDefines.NGraphics.EQUATOR_COORDINATE_Y = 0\nNDefines.NGraphics.MIN_LATITUDE_FOR_MAP = 0\nNDefines.NGraphics.MAX_LATITUDE_FOR_MAP = 40\nNDefines.NCountry.TRADE_WIND_STRENGTH = 0.5\n";
        if (!wind.empty()) m.f["mod/map/trade_winds.txt"] = wind;
        Loaded l(m); World& w = l.w;
        std::vector<std::array<int64_t, 3>> r;                             // from, to, cost
        for (Ent e = 1; e < w.nProv; ++e) {
            EQUAL(w.seaCost[(size_t)e].size(), w.p(e).kind == simlab::Kind::Sea ? w.seaNeighbors[(size_t)e].size() : size_t{0});
            if (w.p(e).hasPort && w.p(e).seaZone != NONE) r.push_back({e, w.p(e).seaZone, w.portOut[(size_t)e]}), r.push_back({w.p(e).seaZone, e, w.portIn[(size_t)e]});
        }
        return r;
    };
    const auto calm = load("");
    CHECK(!calm.empty());
    std::string winds; for (int e : {8, 9}) winds += std::to_string(e) + " = 90\n";
    const auto north = load(winds);
    for (size_t k = 0; k + 1 < calm.size(); k += 2) {
        EQUAL(calm[k][2], calm[k + 1][2]); CHECK(calm[k][2] >= 1000);      // without wind there and back cost the same
        // what one way wins the other one loses
        const int64_t gain = calm[k][2] - north[k][2], loss = north[k + 1][2] - calm[k + 1][2];
        CHECK(std::abs(gain - loss) <= 1); CHECK(std::abs(gain) <= (calm[k][2] - 1000) / 2 + 1);
    }
    CHECK(calm != north);
}

// Whoever has discovered any province of a country in the history knows its capital
void discoveries() {
    Mod m; Loaded base(m); const Ent F = base.w.tag("FRA"), cap = base.w.c(F).capital; Ent other = NONE;
    for (Ent e : base.w.c(F).owned) if (e != cap) other = e;
    CHECK(other != NONE); if (other == NONE) return;
    for (auto& [rel, text] : m.f) if (rel.rfind("mod/history/provinces/" + std::to_string(other), 0) == 0) text = "discovered_by = BOH\ndiscovered_by = lonely_tech\n" + text;
    m.f["mod/common/technology.txt"] = "groups = { western = { start_level = 5 } lonely_tech = { start_level = 1 } }\n";
    Loaded l(m); const auto& p = l.w.p(cap); const Id g = l.w.techGroups.find("lonely_tech");
    CHECK(g != NONE); CHECK(std::count(p.discoveredByGroups.begin(), p.discoveredByGroups.end(), g) == 1);
    CHECK(std::count(p.discoveredBy.begin(), p.discoveredBy.end(), l.w.tag("BOH")) == 1); CHECK(std::count(p.discoveredBy.begin(), p.discoveredBy.end(), l.w.tag("ENG")) == 0);
}

// A change to a monarchy costs a share of the legitimacy, whatever the government was; no core: another static modifier in a territory than in a state
void startRules() {
    Mod m; m.f["mod/common/defines/p.lua"] = "NDefines.NCountry.MONARCH_GOV_CHANGE_LEGITIMACY_PENALTY = 0.25\n";
    m.f["mod/common/static_modifiers/9.txt"] = "non_core = { local_manpower_modifier = 0.7 }\nterritory_non_core = { local_manpower_modifier = 0.1 }\n";
    Loaded l(m); const Ent F = l.w.tag("FRA"); const int mp = l.ops->bind("modifier:local_manpower_modifier");
    l.w.c(F).legitimacy = 80000; l.ops->changeGovernment(F, l.w.governments.find("monarchy")); EQUAL(l.w.c(F).legitimacy, 60000);
    const Ent p = l.w.c(F).owned[0]; l.w.p(p).cores.clear();
    l.w.p(p).state = true; l.ops->recompute(); const Fx state = l.ops->value(mp, p);
    l.w.p(p).state = false; l.ops->recompute(); EQUAL(state - l.ops->value(mp, p), 600);
}

// An area that map/region.txt names twice stands where it is named last
void areaTwice() {
    Mod m; const std::string r = m.f["mod/map/region.txt"], a = m.f["mod/map/area.txt"];
    m.f["mod/map/area.txt"] = a + "\nfirst_twice_area = { 1 }\nmiddle_area = { 3 }\n"; m.f["mod/map/region.txt"] = r + "\ntwice_region = { areas = { first_twice_area middle_area first_twice_area } }\n";
    Loaded l(m); const Id k = l.w.regions.find("twice_region"); CHECK(k != NONE);
    if (k != NONE) CHECK(l.w.regionProvinces[(size_t)k] == (EntList{3, 1}));
}

// The development of a country is added up when the game starts and with every new ship, not when a province changes
void developmentLags() {
    Mod m; Loaded l(m); const Ent F = l.w.tag("FRA"); const int dev = l.ops->bind("total_development");
    const Fx before = l.ops->value(dev, F);
    l.add("add_base_tax", l.w.c(F).owned[0], 1000); EQUAL(l.ops->value(dev, F), before + 1000);      // not added up yet
    l.ops->gameStarted(); l.add("add_base_tax", l.w.c(F).owned[0], 2000);
    EQUAL(l.ops->value(dev, F), before + 1000);
    l.ops->gameStarted(); EQUAL(l.ops->value(dev, F), before + 3000);
}

// daimyo_nation: only for daimyo vassals whose lord has the reform "shogunate"
void daimyos() {
    auto range = [](const std::string& type, const std::string& reform) {
        Mod m; m.f["mod/common/subject_types/0.txt"] = "vassal = { }\ndaimyo_vassal = { }\n";
        m.f["mod/common/static_modifiers/9.txt"] = "daimyo_nation = { trade_range_modifier = -0.5 }\n";
        m.f["mod/common/government_reforms/9.txt"] = "shogunate = { }\nother = { }\n";
        m.f["mod/history/diplomacy/0.txt"] = "dependency = { first = FRA second = ENG subject_type = " + type + " start_date = 1300.1.1 end_date = 1400.1.1 }\n";
        m.f["mod/history/countries/FRA - France.txt"] += "\nadd_government_reform = " + reform + "\n";
        m.f["mod/common/technologies/dip.txt"] = "monarch_power = DIP\n";
        for (int i = 0; i < 9; ++i) m.f["mod/common/technologies/dip.txt"] += "technology = { year = " + std::to_string(1290 + 10 * i) + " trade_range = 100 }\n";
        Loaded l(m); return l.ops->tradeRange(l.w.tag("ENG"));
    };
    const Fx plain = range("vassal", "shogunate");
    EQUAL(range("daimyo_vassal", "other"), plain);
    CHECK(plain > 0); EQUAL(range("daimyo_vassal", "shogunate"), plain / 2);
}

// after any sequence of changes the running sums equal a computation from scratch
void incremental() {
    Mod m; Loaded l(m); World& w = l.w;
    std::vector<int> h;
    for (auto n : {"modifier:build_cost", "modifier:local_autonomy", "modifier:global_autonomy", "modifier:all_power_cost", "modifier:reinforce_cost_modifier", "modifier:local_manpower", "max_manpower"}) h.push_back(l.ops->bind(n));
    const std::vector<Id> ids = {l.sym.modifiers.intern("men"), l.sym.modifiers.intern("few"), l.sym.modifiers.intern("auto")};
    std::mt19937 r(1);
    int bad = 0;
    for (int i = 0; i < 3000; ++i) {
        const Ent p = 1 + static_cast<Ent>(r() % 5), c = w.nProv + 4 + static_cast<Ent>(r() % 3);
        const Fx x = static_cast<Fx>(r() % 60000) - 30000;
        switch (r() % 9) {
            case 0: l.ops->modifierAdded(p, ids[r() % 3]); break;
            case 1: l.ops->modifierRemoved(p, ids[r() % 3]); break;
            case 2: l.add("add_local_autonomy", p, x); break;
            case 3: l.add("add_corruption", c, x); break;
            case 4: l.add("add_stability", c, x / 1000 * 1000); break;
            case 5: l.add("add_legitimacy", c, x); break;
            case 6: if (r() % 10 == 0) l.ops->cedeProvince(p, c); break;
            case 7: l.ops->addReform(c, static_cast<Id>(r() % static_cast<uint32_t>(w.reforms.size()))); break;
            default: l.ops->modifierAdded(c, ids[2]); break;
        }
        if (i % 100) continue;
        // the autonomy that counts is taken when it is set, and its modifier follows with the next modifier of the province
        for (Ent q = 1; q < 6; ++q) { l.add("add_local_autonomy", q, 0); l.ops->modifierAdded(q, ids[0]); l.ops->modifierRemoved(q, ids[0]); }
        std::vector<Fx> v;
        for (int k : h) for (Ent e = 1; e < w.entities(); ++e) v.push_back(l.ops->value(k, e));
        l.ops->recompute();
        size_t n = 0;
        for (int k : h) for (Ent e = 1; e < w.entities(); ++e) bad += v[n++] != l.ops->value(k, e);
    }
    EQUAL(bad, 0);
}

void inputs() {
    Mod m;
    Loaded l(m, "{\"about\": {\"x\": [1, {\"y\": null}]}, \"rulers\": {\"ENG\": {\"adm\": 0, \"personalities\": [\"builder_personality\"]}, \"FRA\": {\"personalities\": []}},\n"
                "\"threatened\": [\"ENG\"], \"ai\": {\"FRA\": \"ai_militarist\"}, \"average_autonomy\": {\"FRA\": 26.5}, \"army_size\": {\"FRA\": 0}, \"top_faction\": {\"FRA\": \"FC_CL\"},\n"
                "\"capitals\": {\"FRA\": 4}, \"opinions\": {\"FRA\": {\"ENG\": 5}}, \"countries\": {\"FRA\": {\"rank\": 2, \"stability\": 1, \"corruption\": 3.5}}}");
    World& w = l.w; const Ent F = w.tag("FRA"), E = w.tag("ENG");
    CHECK(w.c(E).threatened); CHECK(!w.c(F).threatened);
    EQUAL(w.c(E).ruler.adm, 0); EQUAL(w.c(E).ruler.dip, 3); EQUAL(w.c(E).ruler.personalities.size(), 1u); EQUAL(w.c(F).ruler.adm, 4); CHECK(w.c(F).ruler.personalities.empty());
    EQUAL(w.aiPersonalities.name(w.c(F).aiPersonality), "ai_militarist"); EQUAL(l.get("average_autonomy", F), 0);      // an old file: the value is computed now
    EQUAL(l.get("army_size", F), 0); EQUAL(l.get("army_size", E), 1000); EQUAL(w.factions.name(w.c(F).topFaction), "FC_CL"); EQUAL(w.factions.name(w.c(E).topFaction), "FC_BU");
    EQUAL(w.c(F).capital, 4); EQUAL(w.opinion(F, E), -30000); EQUAL(w.c(F).rank, 2); EQUAL(w.c(F).stability, 1000); EQUAL(w.c(F).corruption, 3500);
    world::Inputs i;
    CHECK(throws([&] { i.merge("{\"rulres\": {}}", "x"); })); CHECK(throws([&] { i.merge("{\"rulers\": {\"A\": {\"adm\": 7}}}", "x"); }));
    CHECK(throws([&] { i.merge("{\"ai\": {\"A\": \"b\"}", "x"); })); CHECK(throws([&] { i.merge(std::string(100000, '['), "x"); })); CHECK(throws([&] { i.merge("{\"about\": " + std::string(100000, '[') + "}", "x"); }));
    CHECK(throws([&] { i.merge("{} {}", "x"); })); CHECK(throws([&] { i.merge("", "x"); }));
    CHECK(world::shipped_inputs().capitals.size() > 10); CHECK(world::shipped_inputs().opinions.size() > 1000);
}

void rolls() {
    int sum = 0, differ = 0;
    for (uint32_t seed = 1; seed <= 200; ++seed) {
        Mod m; Loaded l(m, "", seed); Mod m2; Loaded l2(m2, "", seed);
        const Ent F = l.w.tag("FRA"), E = l.w.tag("ENG");
        EQUAL(l.w.c(E).ruler.adm, l2.w.c(E).ruler.adm); EQUAL(l.w.c(F).ruler.adm, 4);                  // the history's ruler stays
        CHECK(l.w.c(E).ruler.adm >= 0 && l.w.c(E).ruler.adm <= 6);
        EQUAL(l.w.c(F).ruler.personalities.size(), 1u);                                               // given by the history
        sum += l.w.c(E).ruler.adm + l.w.c(E).ruler.dip + l.w.c(E).ruler.mil; differ += l.w.c(E).ruler.adm != l.w.c(E).ruler.dip;
    }
    CHECK(sum > 200 * 9 - 200 && sum < 200 * 9 + 200); CHECK(differ > 100);
    Mod m; Loaded l(m, "{\"rulers\": {\"ENG\": {\"adm\": 6}}, \"modifiers\": {\"ENG\": {\"build_cost\": 0.5}}}", 5);
    EQUAL(l.w.c(l.w.tag("ENG")).ruler.adm, 6);                         // the file wins
    Mod n; Loaded k(n, "{\"rulers\": {\"ENG\": {\"adm\": 6}}}", 5);
    EQUAL(l.get("modifier:build_cost", l.w.tag("ENG")), k.get("modifier:build_cost", k.w.tag("ENG")) + 500);
}

// a moved capital without an input is a guess and says so; broken files end in a message
void damaged() {
    // a reform's effect in the history: only below a level that is filled already; ruler modifiers, removed modifiers
    {
        Mod m;
        const std::string& g = m.f["mod/common/government_reforms/0.txt"];
        m.f["mod/common/government_reforms/0.txt"] = g + "\na1 = { effect = { hidden_effect = { set_key = { lhs = Some_Key value = 7 } } } }\nb1 = { effect = { set_key = { lhs = Some_Key value = 9 } } }\n";
        for (const auto& [order, want] : std::map<std::string, Fx>{{"a1 b1", 0}, {"b1 a1", 7000}, {"a2 a1", 7000}, {"a1 a1", 0}}) {
            m.f["mod/history/countries/BOH - Bohemia.txt"] = "government = monarchy\nadd_government_reform = " + order.substr(0, 2) + "\nadd_government_reform = " + order.substr(3) + "\n";
            Loaded l(m);
            Fx got = 0;
            for (const auto& v : l.w.initVars) if (v.ent == l.w.tag("BOH") && v.var == l.sym.varOfKey("Some_Key")) got = v.value;
            EQUAL(got, want);
        }
    }
    { Mod m; m.f["mod/history/countries/FRA - France.txt"] += "capital = 3\n"; Loaded l(m); CHECK(l.said("capital of FRA guessed")); EQUAL(l.w.c(l.w.tag("FRA")).capital, 1); }
    { Mod m; m.f["mod/map/provinces.bmp"].resize(60); CHECK(throws([&] { Loaded l(m); })); }
    { Mod m; m.f["mod/map/provinces.bmp"] = ""; CHECK(throws([&] { Loaded l(m); })); }
    { Mod m; m.f["mod/map/default.map"] = "max_provinces = 99999999\n"; CHECK(throws([&] { Loaded l(m); })); }
    { Mod m; m.f["mod/map/default.map"] = "max_provinces = 3\n"; Loaded l(m); CHECK(l.said("outside max_provinces")); }
    { Mod m; m.f.erase("mod/common/technology.txt"); m.f.erase("mod/descriptor.mod"); Loaded l(m); CHECK(l.said("missing file common/technology.txt")); CHECK(l.w.ideaGroups.find("vanilla_ideas") != NONE); }
    { Mod m; m.f["mod/history/provinces/77 - x.txt"] = "owner = FRA\n"; m.f["mod/history/provinces/1 - x.txt"] += "culture = klingon\nset_key = { lhs = No_Key value = 1 }\nadd_province_modifier = { name = nope }\n";
      Loaded l(m); CHECK(l.said("without a valid id")); CHECK(l.said("undefined culture klingon")); CHECK(l.said("undefined key No_Key")); CHECK(l.said("undefined modifier nope")); }
}

// whatever stands in the files: a state or a message, never a crash
void mutations(int rounds, unsigned seed) {
    std::mt19937 r(seed);
    for (int i = 0; i < rounds; ++i) {
        Mod m;
        std::vector<std::string> names;
        for (auto& [k, v] : m.f) names.push_back(k);
        for (int k = 0; k < 4; ++k) {
            std::string& t = m.f[names[r() % names.size()]];
            if (t.empty()) continue;
            const size_t at = r() % t.size(), n = 1 + r() % 12;
            static const char* bits[] = {"{", "}", "=", "\"", " -1 ", " 99999999999 ", " 0 ", " yes ", "#", "\0x", " = { ", " 1356.1.1 = { "};
            switch (r() % 4) {
                case 0: t.erase(at, n); break;
                case 1: t.insert(at, bits[r() % 12]); break;
                case 2: t[at] = static_cast<char>(r()); break;
                default: t.insert(at, t.substr(r() % t.size(), n * 4)); break;
            }
        }
        try {
            Loaded l(m); l.ops->recompute();
            for (Ent e = 1; e < l.w.entities(); ++e) l.get("modifier:build_cost", e);
            const Ent c = l.w.tag("FRA");
            if (c != NONE) for (Ent e = 1; e < l.w.nProv; ++e) if (l.w.p(e).kind == Kind::Land) l.ops->cedeProvince(e, c);
        } catch (const std::exception&) {}
    }
}

}  // namespace

int main(int argc, char** argv) {
    if (argc > 2) { mutations(std::atoi(argv[1]), static_cast<unsigned>(std::atoi(argv[2]))); return 0; }
    reader(); map(); history(); countries(); modifiers(); incremental(); inputs(); autonomyRules(); placed(); rivals(); daimyos(); autonomyLags(); developmentLags(); areaTwice(); seaCosts(); discoveries(); startRules(); rolls(); damaged(); mutations(60, 7);
    return test::report("test_world");
}
