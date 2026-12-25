// The state EU4 has at the start date before any script runs, built from a MEIOU source tree and the vanilla folder.
// Rules and their proof: docs/recon/B-start-state.md. tools/startstate.py is the independent reference implementation.
#pragma once
#include <array>
#include <deque>
#include <map>
#include <memory>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

#include "files.hpp"
#include "inputs.hpp"

namespace world {

using Sym = int32_t;                       // interned name, 0 = none

class Symbols {
public:
    Symbols() { id(""); }
    Symbols(const Symbols&) = delete;
    Symbols& operator=(const Symbols&) = delete;
    Sym id(std::string_view s) {
        auto it = map_.find(s);
        if (it != map_.end()) return it->second;
        text_.emplace_back(s);
        Sym n = (Sym)text_.size() - 1;
        map_.emplace(text_.back(), n);
        return n;
    }
    Sym find(std::string_view s) const { auto it = map_.find(s); return it == map_.end() ? -1 : it->second; }   // -1 = unknown
    const std::string& str(Sym s) const { return text_[(size_t)s]; }
    size_t size() const { return text_.size(); }
private:
    std::deque<std::string> text_;
    std::unordered_map<std::string_view, Sym> map_;
};

// Database in load order. Defining a name again replaces the content but keeps the place, like the reference.
template <class T> struct Table {
    std::vector<Sym> names;
    std::vector<T> data;
    std::unordered_map<Sym, int> index;
    T& put(Sym s) {
        auto [it, fresh] = index.try_emplace(s, (int)names.size());
        if (fresh) { names.push_back(s); data.emplace_back(); }
        return data[(size_t)it->second];
    }
    int find(Sym s) const { auto it = index.find(s); return it == index.end() ? -1 : it->second; }
    const T* get(Sym s) const { int i = find(s); return i < 0 ? nullptr : &data[(size_t)i]; }
    T* get(Sym s) { int i = find(s); return i < 0 ? nullptr : &data[(size_t)i]; }
    size_t size() const { return names.size(); }
};

enum class Kind : uint8_t { land, wasteland, sea, lake, rnw };
const char* kind_name(Kind k);

struct Strait { int a, b; std::string type; int through; };

struct MapProvince {
    std::string name;
    Kind kind = Kind::land;
    int64_t pixels = 0, sum_x = 0, sum_y = 0;           // centre = sum / pixels
    Sym area = 0, region = 0, superregion = 0, continent = 0, terrain = 0;
    bool terrain_from_bitmap = false;
    Sym trade_node = 0, colonial_region = 0, trade_company_region = 0;
    std::vector<Sym> groups, climate;                   // province groups / climate lists holding it, file order
    std::vector<int> neighbors;                         // shared pixel edge, ascending
    std::vector<int> straits;                           // extra ones from adjacencies.csv, ascending (canals not)
    std::vector<int> sea_neighbors;
    bool has_port = false, is_island = false;
    int sea_zone = 0;                                   // of the port, 0 = none
};

struct MapData {
    int max_provinces = 0, width = 0, height = 0;
    std::vector<MapProvince> provinces;                 // by id, [0] unused
    Table<std::vector<int>> areas;
    Table<std::vector<Sym>> regions;                    // areas
    Table<std::vector<Sym>> superregions;               // regions
    Table<std::vector<int>> continents, provincegroups, climate;
    Table<int> terrain_categories;
    std::vector<int> sea_starts, lakes;                 // file order
    std::vector<Strait> straits, canals;
};

struct TradeNode { int location = 0; std::vector<int> members; std::vector<Sym> outgoing; bool inland = false, end = false; };
struct Government { Sym basic_reform = 0; std::vector<Sym> level_names; std::vector<std::vector<Sym>> levels; };
struct IdeaGroup { Sym category = 0; bool free = false; std::vector<Sym> ideas; Block trigger, ai_will_do, body; };

struct SubjectModifier { Sym modifier = 0; Block trigger; };            // a static modifier every subject of the type has while the trigger holds
struct ShipUnit { Sym type = 0; int dip_tech = 0; Block trigger; };    // type = transport, galley, light_ship, heavy_ship

struct Defs {
    std::vector<std::unique_ptr<Doc>> docs;             // keeps every Block below alive
    std::vector<Sym> religions, cultures;
    Table<Sym> religion_group, culture_group, culture_primary;
    Table<Block> religion_body;
    Table<char> trade_goods, buildings, forts;
    Table<Block> advisors;                             // forts: buildings with a fort_level
    Table<std::vector<SubjectModifier>> subject_modifiers;
    Table<Block> lucky;                                 // common/historial_lucky.txt, in the file's order
    Table<char> subject_types;                          // 1 = has_overlords_ruler (personal unions)
    std::vector<Sym> advisor_types;
    Table<Block> factions, institutions, reforms, static_modifiers, event_modifiers, triggered_modifiers, personalities, scripted_triggers, ranks, opinion_modifiers, terrains, great_projects;
    Table<Government> governments;
    Table<int> tech_start_level;                        // technology groups
    std::array<std::vector<int>, 3> tech_years;         // adm, dip, mil
    std::vector<int> trade_range;                       // by diplomatic technology, summed up
    std::array<Block, 3> ahead_of_time;
    std::vector<ShipUnit> ships;                        // those a technology enables
    std::vector<int> idea_slot_techs;
    Table<TradeNode> trade_nodes;
    Table<std::vector<int>> colonial_regions, trade_companies;
    Table<IdeaGroup> idea_groups;
    Table<Block> ideas;                                 // idea -> modifiers; an idea defined twice keeps the first one
};

struct Modifier { Sym name = 0; int duration = -1; bool hidden = false, permanent = false; };
struct KeyValue { Sym key; int32_t value; };            // thousandths
struct RawEffect { Date date; Sym key; std::string value; };   // history entry nothing interprets
struct OwnerChange { Date date; Sym owner; };

struct Province {                                       // state of a province in history/provinces
    bool in_history = false;
    Sym owner = 0, controller = 0, culture = 0, religion = 0, trade_goods = 0;
    std::string capital;
    bool hre = false, is_city = false, occupied_by_rebels = false;
    std::vector<Sym> cores, territorial_cores, claims, permanent_claims, buildings, flags, triggered_modifiers, discovered_by, institutions;
    std::vector<KeyValue> vars;                         // MEIOU keys by name
    std::vector<Modifier> modifiers;
    int32_t base_tax = 0, base_production = 0, base_manpower = 0, unrest = 0;
    int32_t native_size = 0, native_ferocity = 0, native_hostileness = 0, extra_cost = 0, citysize = 0, center_of_trade = 0;
    int32_t nationalism = 0, local_autonomy = 0;
    bool rebels = false;                                // spawn_rebels
    std::vector<OwnerChange> owner_history;
    std::vector<RawEffect> effects;
};

struct Character {
    bool present = false; Date date;
    std::vector<std::pair<std::string, std::string>> fields;   // lower-case names
    std::vector<Sym> personalities;
    std::string_view get(std::string_view k) const { for (auto& f : fields) if (f.first == k) return f.second; return {}; }
};
struct Scalars {
    int32_t stability = 0, treasury = 50000, legitimacy = 100000, republican_tradition = 100000, devotion = 100000, horde_unity = 100000,
            corruption = 0, war_exhaustion = 0, prestige = 5000, meritocracy = 0, mandate = 0, army_tradition = 0, navy_tradition = 0, piety = 0;
};

struct Country {
    Sym tag = 0; int index = 0;
    Sym government = 0, tech_group = 0, unit_type = 0, primary_culture = 0, religion = 0, secondary_religion = 0, religious_school = 0, national_focus = 0;
    std::vector<Sym> reforms;                           // add_government_reform in the history
    int government_rank = 0;                            // 0 = not given (counts as 1)
    int capital = 0, history_capital = 0, fixed_capital = 0;
    const char* capital_rule = "history";               // history, input, GUESS
    std::vector<Sym> accepted_cultures, flags, historical_friends, historical_rivals, historical_idea_groups;
    int history_cultures = 0;
    std::vector<Modifier> modifiers;
    std::vector<KeyValue> vars;
    int32_t absolutism = 0, mercantilism = 0; bool has_mercantilism = false, elector = false;
    Character monarch, heir, queen;
    Scalars scalars;
    std::array<int, 3> techs{};                         // added on top of the group's start level
    int adm_tech = 0, dip_tech = 0, mil_tech = 0;
    std::vector<RawEffect> effects;
    // derived
    bool exists = false, at_war = false, is_nomad = false, is_tribal = false;
    std::vector<int> owned, controlled, core_of;        // owned: order of every_owned_province
    std::vector<int> subjects, allies;                  // country indices
    int overlord = -1; Sym subject_type = 0;
    std::vector<std::array<Sym, 3>> opinions;            // holder, of, modifier: add_opinion and its relatives in the history
    std::vector<std::pair<Sym, int>> hired;              // advisors in office: type and skill
    int start_prestige = 0;                              // of royal marriages and rebels, thousandths
    int league = 0; bool in_league = false;              // members of the trade league it leads, itself included
    std::vector<Sym> reform_stack, government_attributes, embraced, lost_reforms;
    std::vector<std::pair<Sym, int>> ideas;             // group, unlocked ideas; national ideas first
};

struct Relation { Sym kind, first, second, subject_type; Date start, end; std::string file; bool league = false; };     // league: an alliance with trade_league
struct War { std::string name, file; std::vector<Sym> attackers, defenders; bool active = false; };

struct Start {
    Inputs inputs;
    Symbols syms;
    Date date;
    std::unique_ptr<Doc> winds;                         // map/trade_winds.txt: sea province = direction
    int32_t equator_y = 0, min_latitude = -90000, max_latitude = 90000, wind_strength = 0;      // of the map image and TRADE_WIND_STRENGTH, thousandths but for equator_y
    int32_t overseas_distance = 150000;                 // OVERSEAS_DISTANCE, thousandths
    int32_t min_nationalism = -30000, max_nationalism = 30000, years_of_nationalism = 30000, first_tech = 2000, ahead_bonus = 0, fort_per_dev = 50000, overextension = 1000, monarchy_penalty = 0;       // defines
    MapData map;
    Defs defs;
    std::vector<Province> provinces;                    // by id
    Table<Country> countries;                           // country_tags order; [0..3] = --- REB PIR NAT
    std::vector<Relation> relations;
    std::vector<War> wars;
    Sym emperor = 0, celestial_emperor = 0;
    std::vector<std::pair<Sym, int>> province_targets;  // save_global_event_target_as in the history
    std::vector<std::pair<Sym, Sym>> country_targets;
    std::vector<std::pair<Sym, Sym>> decisions;         // `decision = X` in the history of a country
    std::vector<std::pair<std::string, std::string>> keys;   // keys.txt: name, variable
    // everything that was not understood; counted, never dropped silently
    std::map<std::string, int> unsupported, problems, unknown_triggers;

    Sym sym(std::string_view s) { return syms.id(s); }
    const std::string& str(Sym s) const { return syms.str(s); }
    int country(Sym tag) const { return tag ? countries.find(tag) : -1; }
    int country(std::string_view tag) const { Sym s = syms.find(tag); return s > 0 ? countries.find(s) : -1; }
};

// in: observed facts the engine does not let us derive (moved capitals, ...). Loads in well under a second.
std::unique_ptr<Start> load_start(const Files& f, const Inputs& in, Date date = {});     // date 0: NGame.START_DATE

std::string start_json(const Start& s);                 // layout of tools/startstate.py --json, for the comparison

// parts of load_start
void load_map(const Files& f, Start& s);
void load_defs(const Files& f, Start& s);
void load_history(const Files& f, Start& s);
void derive(const Files& f, Start& s, const Inputs& in);

int decide(Start& s, const Block& trigger, const Country& c, bool late = false);      // 1 holds, 0 does not, -1 cannot be told from the start state

}  // namespace world
