// The state of the game that is not a script variable: map, countries, provinces, engine figures.
// Filled by the start-state loader, read by the script engine's triggers, changed only through the functions in `WorldOps`.
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

#include "simlab/diag.hpp"
#include "simlab/files.hpp"
#include "simlab/fx.hpp"
#include "simlab/symbols.hpp"

namespace simlab {

// An entity is a province (its id, 0 unused) or a country (nProv + place in common/country_tags; 0 = `---`, 1 REB, 2 PIR, 3 NAT).
// One index space for both, so variables, flags and modifiers need no case distinction.
using Ent = int32_t;

enum class Kind : uint8_t { None, Land, Wasteland, Sea, Lake, Random };       // Random = only_used_for_random

struct EntMod { Id mod; uint8_t hidden, permanent; };                         // one event modifier on an entity, duration -1

struct Relation { Ent first, second; Id type; };                              // see World::subjectTypes

// Lists of a trigger or scope name: provinces in file order
using EntList = std::vector<Ent>;

struct Idea { Id group; int32_t count; };                                     // unlocked ideas of a group, in order

struct Ruler {
    int32_t adm = 0, dip = 0, mil = 0;                                        // 0..6
    std::vector<Id> personalities;                                            // World::personalities
    Id dynasty = NONE;                                                        // World::dynasties
    bool regency = false, rolled = false;                                     // rolled: random in the game, taken from the inputs
};

struct Province {
    // map (never changes)
    Kind kind = Kind::None;
    bool onMap = false;                                                       // has pixels: member of every_province when land
    bool hasPort = false, isIsland = false;
    Id area = NONE, region = NONE, superregion = NONE, continent = NONE, terrain = NONE, tradeNode = NONE;
    Id colonialRegion = NONE, tradeCompanyRegion = NONE;
    std::vector<Id> climates;                                                 // World::climates
    Ent seaZone = NONE;                                                       // scope sea_zone
    // political
    Ent owner = NONE, controller = NONE;                                      // country entities
    Id culture = NONE, religion = NONE, tradeGood = NONE;
    bool hre = false;
    bool isCity = false, isColony = false;
    std::vector<Ent> cores, claims;                                           // in the order they were added
    std::vector<uint8_t> buildings;                                           // by World::buildings id, 0/1
    std::vector<Fx> institutions;                                             // progress 0..100000 by World::institutions id
    std::vector<Ent> discoveredBy;
    std::vector<Id> discoveredByGroups;                                       // technology groups
    int32_t x = 0, y = 0;                                                     // centre in pixels
    // figures, thousandths
    Fx baseTax = 0, baseProduction = 0, baseManpower = 0;
    Fx localAutonomy = 0;                                                     // 0..100000
    Fx devastation = 0;                                                       // 0..100000
    Fx nationalism = 0;                                                       // years of separatism
    Fx unrest = 0, nativeSize = 0;
    int32_t centerOfTrade = 0;
    bool cardinal = false;
    std::vector<Ent> territorialCores;                                        // of these countries, in `cores` too
    bool state = false;                                                       // in a state of its owner (else a territory: autonomy floor)
    bool tradeCompany = false;                                                // owned by a trade company (add_to_trade_company)
};

struct Country {
    std::string tag;
    bool special = false;                                                     // ---, REB, PIR, NAT: never in every_country as owners
    Ent capital = NONE;                                                       // province
    Id government = NONE, techGroup = NONE, unitType = NONE;
    int32_t rank = 1;
    std::vector<Id> reforms;                                                  // World::reforms, basic reform first
    std::vector<Id> attributes;                                               // World::reformAttributes that are `yes` in the stack
    bool nomad = false, tribal = false;
    bool defending = false;                                                   // leads the defence in a war of the start
    Id culture = NONE, religion = NONE, secondaryReligion = NONE, dynasty = NONE;
    std::vector<Id> acceptedCultures;
    std::vector<Idea> ideas;                                                  // national ideas first
    int32_t admTech = 0, dipTech = 0, milTech = 0;
    std::vector<uint8_t> embraced;                                            // by World::institutions id
    Ruler ruler;
    bool heir = false;                                                        // one in the history; heirs the game makes up at the start are not known
    Id topFaction = NONE;                                                     // World::factions; chosen once at the game's start
    std::vector<Fx> factionInfluence;                                         // by World::factions id
    std::vector<Fx> advisors;                                                 // skill by World::advisorTypes id
    Id aiPersonality = NONE;                                                  // World::aiPersonalities (ai_militarist ...)
    bool threatened = false;                                                  // its AI has attitude_threatened towards some neighbour (a roll)
    // provinces
    EntList owned;                                                            // the game's order (first owners by id, gains appended)
    // diplomacy
    Ent overlord = NONE;
    Id subjectType = NONE;                                                    // World::subjectTypes
    std::vector<Ent> subjects, allies, warWith;                               // country entities in the game's order
    std::vector<Ent> embargoes;                                               // countries this one embargoes
    Ent tradePowerTo = NONE;                                                  // transfers_trade_power_to
    bool atWar = false;
    // figures, thousandths
    Fx stability = 0, legitimacy = 0, hordeUnity = 0, republicanTradition = 0, devotion = 0, meritocracy = 0, mandate = 0;
    Fx prestige = 0, corruption = 0, warExhaustion = 0, absolutism = 0, mercantilism = 0, piety = 0, innovativeness = 0;
    Fx armyTradition = 0, navyTradition = 0, powerProjection = 0, treasury = 0, manpower = 0, papalInfluence = 0;
    Fx totalDevelopment = -1;                                                 // as the game last added it up, like averageAutonomy; -1: not yet
    Fx averageAutonomy = 0;                                                   // frozen while paused (recon C 3.3)
    Fx armySize = 0;                                                          // regiments, frozen likewise
    int32_t loans = 0, cardinals = 0, merchants = 0;
    int32_t heavyShips = 0, lightShips = 0, galleys = 0, transports = 0;
};

struct World {
    int32_t nProv = 0;                                                        // max_provinces: ids 0..nProv-1
    int32_t nCountry = 0;
    Fx overseasDistance = 150000;                                             // a province nearer to the capital is never overseas
    int32_t startDate = 13561231;                                             // yyyymmdd
    std::vector<Province> prov;                                               // by id
    std::vector<Country> country;                                             // by place in country_tags

    int32_t entities() const { return nProv + nCountry; }
    bool isProvince(Ent e) const { return e >= 0 && e < nProv; }
    Country& c(Ent e) { return country[static_cast<size_t>(e - nProv)]; }
    const Country& c(Ent e) const { return country[static_cast<size_t>(e - nProv)]; }
    Province& p(Ent e) { return prov[static_cast<size_t>(e)]; }
    const Province& p(Ent e) const { return prov[static_cast<size_t>(e)]; }

    std::unordered_map<std::string, Ent> tags;                                // "FRA" -> entity
    Ent tag(const std::string& t) const { auto it = tags.find(t); return it == tags.end() ? NONE : it->second; }

    // names -> ids, in file order (load order) of the database
    Interner areas, regions, superregions, continents, terrains, climates, tradeNodes, groups;      // map; groups = provincegroup.txt
    Interner colonialRegions, tradeCompanyRegions;
    Interner cultures, cultureGroups, religions, religionGroups, tradeGoods, buildings, institutions;
    Interner governments, reforms, reformAttributes, techGroups, subjectTypes, factions, advisorTypes;
    Interner ideaGroups, ideas, personalities, aiPersonalities, dynasties;
    std::vector<Id> groupOfCulture, groupOfReligion;                          // by culture / religion id
    std::vector<std::vector<Id>> ideasOfGroup;                                // by idea group, in order

    // members, in file order, by id of the table above. Every id of the file is kept (sea, wasteland, ids without pixels).
    std::vector<EntList> areaProvinces, regionProvinces, superregionProvinces, continentProvinces, groupProvinces, nodeProvinces;
    std::vector<EntList> climateProvinces;
    std::vector<Ent> nodeLocation;                                            // by trade node: its central province
    EntList seaStarts;                                                        // default.map sea_starts, in file order
    std::vector<EntList> neighbors;                                           // by province: sharing a border or an adjacency row, id order
    std::vector<EntList> seaNeighbors;                                        // the sea provinces among them
    // what ways at sea cost of a trade range, thousandths: from a sea province to each of its seaNeighbors, from a port out to sea and back in
    std::vector<std::vector<int32_t>> seaCost;
    std::vector<int32_t> portOut, portIn;
    std::vector<std::vector<Ent>> capitalOf;                                  // by province: countries whose capital it is

    // cache of the trigger is_overseas: reachable from the owner's capital over own land; valid for landEpoch
    mutable std::vector<uint8_t> landConnected;
    mutable int64_t landEpoch = -1;

    // cache of the trigger trade_range: squared distance (pixels) of a node's centre to the nearest cored province, [country * nodes + node]

    bool sameCultureGroup(const Country& k, Id culture) const {
        return culture != NONE && k.culture != NONE && groupOfCulture[static_cast<size_t>(culture)] == groupOfCulture[static_cast<size_t>(k.culture)];
    }
    // its own culture, an accepted one, or for rank 6 any of its culture group (the emperor BOH has no penalty in Slavic provinces)
    bool accepts(const Country& k, Id culture) const {
        return culture == k.culture || (k.rank >= 6 && sameCultureGroup(k, culture))
               || std::find(k.acceptedCultures.begin(), k.acceptedCultures.end(), culture) != k.acceptedCultures.end();
    }

    // opinions, [holder * nCountry + of], both counted from 0; nearly every pair has one
    std::vector<Fx> opinionTable;
    Fx opinion(Ent holder, Ent of) const {
        const auto a = static_cast<size_t>(holder - nProv), b = static_cast<size_t>(of - nProv), n = static_cast<size_t>(nCountry);
        return a < n && b < n && a * n + b < opinionTable.size() ? opinionTable[a * n + b] : 0;
    }

    // The part of a pair that comes from a modifier of the history; the table contains it. remove_opinion takes it out again.
    struct OpinionMod { Ent holder, of; Id mod; Fx value; };
    std::vector<OpinionMod> opinionMods;
    void removeOpinion(Ent holder, Ent of, Id mod) {
        const auto a = static_cast<size_t>(holder - nProv), b = static_cast<size_t>(of - nProv), n = static_cast<size_t>(nCountry);
        for (size_t i = 0; i < opinionMods.size();) {
            const OpinionMod& m = opinionMods[i];
            if (m.holder != holder || m.of != of || m.mod != mod) { ++i; continue; }
            if (a * n + b < opinionTable.size()) { Fx& v = opinionTable[a * n + b]; v = v - m.value < -200000 ? -200000 : v - m.value > 200000 ? 200000 : v - m.value; }
            opinionMods.erase(opinionMods.begin() + static_cast<std::ptrdiff_t>(i));
        }
    }

    struct Reach { int64_t epoch = -1; std::vector<int32_t> sea; mutable std::vector<int32_t> line; };             // distances of one country for trade_range
    mutable std::vector<Reach> reach;                                         // filled when asked, thrown away with `epoch`
    mutable std::vector<Ent> harbour;                                         // harbourOf(), by province
    mutable std::vector<uint64_t> harbourMark;                                // by country: its provinces and who controls them when harbour was worked out
    mutable int64_t harbourEpoch = -1;
    int32_t mapWidth = 0;                                                     // the map is round: distances of trade take the shorter way
    std::vector<Ent> strongestTrader;                                         // by tradeNodes: of the first day, never updated while paused
    Ent emperor = NONE, celestialEmperor = NONE, papalController = NONE;      // country entities
    Ent human = NONE;                                                         // the player's country (MAP for a simulation); all others are AI
    int64_t epoch = 0;                                                        // WorldOps raises it with every change of the political state
                                                                              // (owner, capital, culture, religion, reforms, institutions, ruler, goods)
    std::vector<std::pair<Id, Ent>> globalTargets;                            // Symbols::targets -> entity (history files)
    std::vector<Id> enabledReligions;

    // What the history files set before any script runs. Applied by the engine in this order.
    struct InitVar { Ent ent; Id var; Fx value; };
    struct InitFlag { Ent ent; Id flag; };                                    // Symbols::provinceFlags / countryFlags
    struct InitMod { Ent ent; EntMod mod; };
    std::vector<InitVar> initVars;
    std::vector<InitFlag> initFlags;
    std::vector<InitMod> initMods;
    std::vector<std::pair<Ent, std::string>> initDecisions;                   // `decision = X` in a country's history: its effect runs
    // provinces whose history has a dated change of owner (previous owner known): the game treats them as conquered at the start
    std::vector<std::pair<Ent, Ent>> conquered;                               // province, previous owner

    std::shared_ptr<void> loader;                                             // parsed databases, private to src/world
};

// Inputs that are random in the game: rulers, personalities, AI personalities. See DESIGN.md "Rolls".
struct LoadOptions {
    std::string rollsFile;                                                    // "" = the neutral default set
    uint32_t rollSeed = 0;                                                    // job field `rulers`: 0 = the fixed set, else roll rulers with this seed
    int32_t startDate = 0;                                                    // 0 = NGame.START_DATE
};

// ---- implemented in src/world ----------------------------------------------------------------------------------------

// Builds the state at the start date, before any script. Problems go to `diags`; throws Fatal when nothing sensible is left.
void loadStart(World& w, Symbols& sym, const Files& files, const LoadOptions& opt, Diags& diags);

// What changes the derived figures. The engine calls these; every one updates World and the modifier sums.
// All amounts are thousandths as written in the script (`add_local_autonomy = 5` -> 5000).
class WorldOps {
public:
    virtual ~WorldOps() = default;

    // ---- figures: everything `export_to_variable`, numeric triggers (`treasury = 7500`) and `modifier:x` can name.
    // Names as in the script: "modifier:local_autonomy", "trigger_value:num_of_merchants", "max_manpower", "base_tax",
    // "local_autonomy", "adm_tech", "ADM", "adm", "Banking" (institution progress), "treasurer_BG" (advisor skill) ...
    // Same handle for the same name; NONE = unknown name. A figure the game keeps frozen is served frozen.
    virtual int bind(std::string_view name) = 0;
    virtual Fx value(int handle, Ent e) = 0;
    virtual bool constant(int handle) const = 0;                              // never changes while the simulation runs

    // ---- event modifiers. The engine keeps the lists (membership, order); this only follows the sums.
    virtual void modifierAdded(Ent e, Id mod) = 0;
    virtual void modifierRemoved(Ent e, Id mod) = 0;
    virtual bool modifierExists(Id mod) const = 0;                            // defined in common/event_modifiers (or alike)

    // the scripts of the start have run, the game shows its first window: it computes the averages it caches from the state as it is now
    virtual void gameStarted() {}

    // ---- effects on engine state
    virtual void ceded(Ent) {}                                               // after cedeProvince, when the modifiers that end with it are gone
    virtual void cedeProvince(Ent prov, Ent newOwner) = 0;                    // owner, controller, both owned lists, capitals, existence
    virtual void setCapital(Ent country, Ent prov) = 0;
    // "local_autonomy", "devastation", "base_tax", "base_production", "base_manpower", "stability", "legitimacy", "horde_unity",
    // "prestige", "corruption", "war_exhaustion", "meritocracy", "treasury", "years_of_income", "manpower", "papal_influence" ...
    // set = true: `set_local_autonomy`. bindEffect returns NONE for a name it does not model.
    virtual int bindEffect(std::string_view name) = 0;
    virtual void apply(int effect, Ent e, Fx amount) = 0;
    // owner of the most trade power of provinces in a node, NONE where no province has any
    virtual Ent mostProvincePower(Id node) { (void)node; return NONE; }
    virtual Fx tradeRange(Ent country) { (void)country; return 0; }           // technology and modifiers
    virtual void addReform(Ent country, Id reform) = 0;
    virtual void setReforms(Ent country, const std::vector<Id>& reforms) { for (Id r : reforms) addReform(country, r); }        // all of them, the old ones go
    virtual void changeGovernment(Ent country, Id government) { (void)country; (void)government; }
    virtual void setOverlord(Ent subject, Ent lord, Id type) { (void)subject; (void)lord; (void)type; }     // lord NONE = independent
    virtual void addInstitution(Ent prov, Id institution, Fx amount) = 0;
    virtual void addFactionInfluence(Ent country, Id faction, Fx amount) = 0;
    virtual void setBuilding(Ent prov, Id building, bool has) = 0;
    virtual void defineRuler(Ent country, int adm, int dip, int mil) = 0;
    virtual void addTradeModifier(Ent prov, Ent who, Fx power, Id key) = 0;   // key: Symbols::modifiers

    // recompute every sum from scratch; for tests (must change nothing) and after bulk changes
    virtual void recompute() = 0;
};

// The port through which a province without one is reached by sea (trade_range), NONE for an enclave: the most developed port of the land it is connected
// with, over provinces of the same owner under the same control. A country's ports are chosen again only when it wins or loses a province or the control of
// one, not when development changes, so the first call belongs before the first script.
Ent harbourOf(const World& w, Ent prov);
std::unique_ptr<WorldOps> makeWorldOps(World& w, Symbols& sym, const Files& files, Diags& diags);

}  // namespace simlab
