// Yes/no and name triggers: how their operand is read, and what they ask of World.
#include <algorithm>
#include <array>

#include "vm/compile.hpp"
#include "vm/run.hpp"

namespace simlab {

namespace {
std::string_view bare(std::string_view s) { return s.size() >= 2 && s.front() == '"' && s.back() == '"' ? s.substr(1, s.size() - 2) : s; }

// kinds of operand: b = yes/no, r = a scope (province id, tag, PREV, event_target:x), n = a name, x = special
constexpr std::array TABLE = {
    TrigInfo{"province_id", Trig::ProvinceId, 'r', 0}, TrigInfo{"area", Trig::Area, 'n', 0}, TrigInfo{"region", Trig::Region, 'n', 0},
    TrigInfo{"superregion", Trig::Superregion, 'n', 0}, TrigInfo{"continent", Trig::Continent, 'n', 0}, TrigInfo{"province_group", Trig::ProvinceGroup, 'n', 0},
    TrigInfo{"has_terrain", Trig::HasTerrain, 'n', 0}, TrigInfo{"has_climate", Trig::HasClimate, 'n', 0}, TrigInfo{"has_port", Trig::HasPort, 'b', 0}, TrigInfo{"is_sea", Trig::IsSea, 'b', 0},
    TrigInfo{"is_wasteland", Trig::IsWasteland, 'b', 0}, TrigInfo{"is_island", Trig::IsIsland, 'b', 0}, TrigInfo{"island", Trig::IsIsland, 'b', 0},
    TrigInfo{"same_trade_node_as", Trig::SameTradeNode, 'r', 0},
    TrigInfo{"owned_by", Trig::OwnedBy, 'r', 1}, TrigInfo{"is_city", Trig::IsCity, 'b', 1}, TrigInfo{"is_colony", Trig::IsColony, 'b', 1},
    TrigInfo{"is_capital", Trig::IsCapital, 'b', 1}, TrigInfo{"is_capital_of", Trig::IsCapitalOf, 'r', 1}, TrigInfo{"trade_goods", Trig::TradeGoods, 'n', 1},
    TrigInfo{"culture", Trig::Culture, 'n', 1}, TrigInfo{"culture_group", Trig::CultureGroup, 'x', 1}, TrigInfo{"religion", Trig::Religion, 'x', 1},
    TrigInfo{"religion_group", Trig::ReligionGroup, 'n', 1}, TrigInfo{"is_overseas", Trig::IsOverseas, 'b', 1}, TrigInfo{"controlled_by", Trig::ControlledBy, 'r', 1},
    TrigInfo{"is_core", Trig::IsCore, 'r', 1}, TrigInfo{"is_state_core", Trig::IsStateCore, 'r', 1}, TrigInfo{"is_part_of_hre", Trig::IsPartOfHre, 'b', 1},
    TrigInfo{"is_state", Trig::IsState, 'b', 1}, TrigInfo{"is_empty", Trig::IsEmpty, 'b', 1}, TrigInfo{"is_territory", Trig::IsTerritory, 'b', 1}, TrigInfo{"is_in_capital_area", Trig::IsInCapitalArea, 'b', 1},
    TrigInfo{"has_owner_culture", Trig::HasOwnerCulture, 'b', 1}, TrigInfo{"has_owner_accepted_culture", Trig::HasOwnerAcceptedCulture, 'b', 1},
    TrigInfo{"has_owner_religion", Trig::HasOwnerReligion, 'b', 1}, TrigInfo{"trade_company_region", Trig::TradeCompanyRegion, 'n', 0}, TrigInfo{"colonial_region", Trig::ColonialRegion, 'n', 0},
    TrigInfo{"country_or_vassal_holds", Trig::CountryOrVassalHolds, 'r', 1},
    TrigInfo{"tag", Trig::TagIs, 'r', 1}, TrigInfo{"exists", Trig::Exists, 'x', 1}, TrigInfo{"government", Trig::Government, 'n', 1},
    TrigInfo{"has_reform", Trig::HasReform, 'n', 1}, TrigInfo{"is_nomad", Trig::IsNomad, 'b', 1}, TrigInfo{"is_tribal", Trig::IsTribal, 'b', 1},
    TrigInfo{"is_subject", Trig::IsSubject, 'b', 1}, TrigInfo{"is_subject_of", Trig::IsSubjectOf, 'r', 1}, TrigInfo{"overlord_of", Trig::OverlordOf, 'r', 1}, TrigInfo{"is_subject_of_type", Trig::IsSubjectOfType, 'n', 1},
    TrigInfo{"transfers_trade_power_to", Trig::TransfersTradePowerTo, 'r', 1}, TrigInfo{"trade_embargo_by", Trig::TradeEmbargoBy, 'r', 1},
    TrigInfo{"trade_embargoing", Trig::TradeEmbargoing, 'r', 1}, TrigInfo{"war_with", Trig::WarWith, 'r', 1}, TrigInfo{"alliance_with", Trig::AllianceWith, 'r', 1},
    TrigInfo{"knows_country", Trig::KnowsCountry, 'r', 1}, TrigInfo{"trade_range", Trig::TradeRange, 'r', 1}, TrigInfo{"ai", Trig::Ai, 'b', 0},
    TrigInfo{"has_idea", Trig::HasIdea, 'n', 1}, TrigInfo{"has_idea_group", Trig::HasIdeaGroup, 'n', 1}, TrigInfo{"full_idea_group", Trig::FullIdeaGroup, 'n', 1},
    TrigInfo{"primary_culture", Trig::PrimaryCulture, 'n', 1}, TrigInfo{"secondary_religion", Trig::SecondaryReligion, 'n', 1},
    TrigInfo{"is_religion_enabled", Trig::IsReligionEnabled, 'n', 1}, TrigInfo{"has_faction", Trig::HasFaction, 'n', 1},
    TrigInfo{"has_institution", Trig::HasInstitution, 'n', 1}, TrigInfo{"technology_group", Trig::TechnologyGroup, 'n', 1},
    TrigInfo{"personality", Trig::Personality, 'n', 1}, TrigInfo{"ruler_has_personality", Trig::RulerHasPersonality, 'n', 1}, TrigInfo{"is_at_war", Trig::IsAtWar, 'b', 1},
    TrigInfo{"has_government_attribute", Trig::HasGovernmentAttribute, 'n', 1}, TrigInfo{"has_matching_religion", Trig::HasMatchingReligion, 'n', 1},
    TrigInfo{"dynasty", Trig::Dynasty, 'x', 1}, TrigInfo{"is_emperor", Trig::IsEmperor, 'b', 1}, TrigInfo{"is_emperor_of_china", Trig::IsEmperorOfChina, 'b', 1},
    TrigInfo{"is_papal_controller", Trig::IsPapalController, 'b', 1},
    TrigInfo{"has_opinion", Trig::HasOpinion, 'x', 2}, TrigInfo{"reverse_has_opinion", Trig::ReverseHasOpinion, 'x', 2}, TrigInfo{"has_building", Trig::HasBuilding, 'n', 2},
    TrigInfo{"faction_influence", Trig::FactionInfluence, 'x', 2}, TrigInfo{"employed_advisor", Trig::EmployedAdvisor, 'x', 2}, TrigInfo{"has_cardinal", Trig::HasCardinal, 'b', 2},
    TrigInfo{"ai_attitude", Trig::AiAttitude, 'x', 2}, TrigInfo{"is_strongest_trade_power", Trig::IsStrongestTradePower, 'r', 2},
    TrigInfo{"has_most_province_trade_power", Trig::HasMostProvinceTradePower, 'r', 2}, TrigInfo{"has_local_modifier_value", Trig::HasLocalModifierValue, 'x', 2},
    TrigInfo{"is_year", Trig::IsYear, 'x', 0}, TrigInfo{"has_saved_event_target", Trig::HasSavedTarget, 'x', 2}, TrigInfo{"is_month", Trig::IsMonth, 'x', 0},
    // does not exist on 1356.12.31 and no reached effect makes it
    TrigInfo{"is_owned_by_trade_company", Trig::IsOwnedByTradeCompany, 'b', 1}, TrigInfo{"is_colonial_nation", Trig::Never, 'b', 0}, TrigInfo{"is_former_colonial_nation", Trig::Never, 'b', 0},
    TrigInfo{"is_colonial_nation_of", Trig::Never, 'x', 0}, TrigInfo{"has_state_edict", Trig::Never, 'x', 0},
    TrigInfo{"has_monsoon", Trig::Never, 'x', 0},      // false everywhere, whatever map/climate.txt says: salt supply of 130 provinces in POP_Init of 5d0c65be2
    TrigInfo{"has_missionary", Trig::Never, 'b', 0},
    TrigInfo{"has_construction", Trig::Never, 'x', 0}, TrigInfo{"has_ruler_modifier", Trig::Never, 'x', 0}, TrigInfo{"has_heir", Trig::HasHeir, 'b', 1}, TrigInfo{"has_regency", Trig::HasRegency, 'b', 1},
    TrigInfo{"has_new_dynasty", Trig::Never, 'b', 0}, TrigInfo{"has_consort_regency", Trig::Never, 'b', 0}, TrigInfo{"has_disaster", Trig::Never, 'x', 0}, TrigInfo{"has_ruler", Trig::Never, 'x', 0},
    TrigInfo{"had_country_flag", Trig::Never, 'x', 0}, TrigInfo{"is_rival", Trig::Never, 'x', 0}, TrigInfo{"is_enemy", Trig::Never, 'x', 0},          // rivals are chosen after the first day
    TrigInfo{"has_ruler_flag", Trig::Never, 'x', 0}, TrigInfo{"ruler_culture", Trig::Never, 'y', 0}, TrigInfo{"ruler_religion", Trig::Never, 'y', 0},       // of a ruler the game makes: its country's
    TrigInfo{"historical_rival_with", Trig::Never, 'x', 0},                                  // asked by an event that only changes rivalries
    TrigInfo{"is_excommunicated", Trig::Never, 'b', 0},
};
}  // namespace

const TrigInfo* findTrig(std::string_view name) {
    static const std::unordered_map<std::string_view, const TrigInfo*> map = [] {
        std::unordered_map<std::string_view, const TrigInfo*> m;
        for (const TrigInfo& t : TABLE) m.emplace(t.name, &t);
        return m;
    }();
    const auto it = map.find(name);
    return it == map.end() ? nullptr : it->second;
}

bool Compiler::compileTrig(std::string_view name, std::string_view value, const pdx::Block* block, const Env* env, TrigRec& t, std::string& why) {
    const TrigInfo* info = findTrig(name);
    if (!info) {                                                              // fortification_ideas = 5: at least so many ideas of the group
        Fx n;
        if (block || (t.id = w_.ideaGroups.find(name)) == NONE || !fx::parse(value, n)) return false;
        t.kind = Trig::IdeasOf; t.value = n; t.change = 1;
        return true;
    }
    t.kind = info->kind;
    t.change = info->change;
    auto setRef = [&](std::string_view v) {
        t.who = scopeRef(v);
        if (t.who.kind == Ref::None) { why = "unknown scope " + std::string(v); return false; }
        if (t.who.kind != Ref::Fixed) t.change = 2;                           // PREV, event targets, owner: ask each time
        return true;
    };
    auto setName = [&](const Interner& names) {       // a name the tree does not define never holds (the game logs an error)
        t.id = names.find(value);
        if (t.id == NONE) {
            t.kind = Trig::Never;
            d_.add(Level::Warn, std::string(name) + " = " + std::string(value) + ": no such name, counts as no (in " + (o_ ? o_->where : "") + ")");
        }
        return true;
    };
    if (info->kind == Trig::Never) { t.yes = info->arg == 'y' ? value == "no" : value != "no"; return true; }                    // 'y' = holds
    if (info->kind == Trig::HasHeir && value != "yes" && value != "no") { t.kind = Trig::Never; return true; }       // has_heir = "Name"
    if (info->arg == 'b') {
        if (value != "yes" && value != "no") { why = "yes or no expected"; return false; }
        t.yes = value == "yes";
        return true;
    }
    Stms f;
    if (block) collect(*block, *env, nullptr, f);
    auto field = [&](std::string_view k) { for (const Stm& s : f) if (s.key == k) return bare(s.text); return std::string_view{}; };
    switch (info->kind) {
        case Trig::ProvinceId:
            if (!value.empty() && value[0] >= '0' && value[0] <= '9') {
                Fx v;
                if (!fx::parse(value, v)) { why = "number expected"; return false; }
                t.id = v / 1000;
                return true;
            }
            return setRef(value);
        case Trig::SameTradeNode:
            if (!setRef(value)) return false;
            return true;
        case Trig::OwnedBy: case Trig::IsCapitalOf: case Trig::ControlledBy: case Trig::IsCore: case Trig::IsStateCore: case Trig::CountryOrVassalHolds: case Trig::TagIs:
        case Trig::IsSubjectOf: case Trig::OverlordOf: case Trig::TransfersTradePowerTo: case Trig::TradeEmbargoBy: case Trig::TradeEmbargoing: case Trig::WarWith:
        case Trig::AllianceWith: case Trig::KnowsCountry: case Trig::TradeRange: case Trig::IsStrongestTradePower: case Trig::HasMostProvinceTradePower:
            if (value.size() == 3 && scopeRef(value).kind == Ref::None) { t.kind = Trig::Never; return true; }       // a tag this version does not have
            return setRef(value);
        case Trig::Area: return setName(w_.areas);
        case Trig::Region: return setName(w_.regions);
        case Trig::Superregion: return setName(w_.superregions);
        case Trig::Continent: return setName(w_.continents);
        case Trig::ProvinceGroup:
            if (value == "sea_starts") { t.kind = Trig::IsSea; return true; }
            return setName(w_.groups);
        case Trig::HasTerrain: return setName(w_.terrains);
        case Trig::HasClimate: return setName(w_.climates);
        case Trig::TradeGoods: return setName(w_.tradeGoods);
        case Trig::Culture: case Trig::PrimaryCulture: return setName(w_.cultures);
        case Trig::CultureGroup:
            if (scopeRef(value).kind != Ref::None) return setRef(value);
            return setName(w_.cultureGroups);
        case Trig::Religion:
            if (w_.religions.find(value) == NONE) return setRef(value);
            return setName(w_.religions);
        case Trig::ReligionGroup:
            if (w_.religionGroups.find(value) == NONE && scopeRef(value).kind != Ref::None) return setRef(value);
            return setName(w_.religionGroups);
        case Trig::SecondaryReligion: case Trig::IsReligionEnabled: case Trig::HasMatchingReligion: return setName(w_.religions);
        case Trig::Exists:
            if (value == "yes" || value == "no") { t.yes = value == "yes"; t.who = {Ref::This, 0}; return true; }
            if (value.size() == 3 && scopeRef(value).kind == Ref::None) { t.kind = Trig::Never; return true; }
            return setRef(value);
        case Trig::Government: {                     // the attributes of the reforms decide, see governmentOf()
            constexpr std::array<std::string_view, 6> kinds = {"dictatorship", "republic", "theocracy", "tribal", "monarchy", "native"};
            const auto it = std::find(kinds.begin(), kinds.end(), value);
            if (it == kinds.end()) return setName(w_.governments);
            t.id = static_cast<Id>(it - kinds.begin());
            return true;
        }
        case Trig::HasReform: return setName(w_.reforms);
        case Trig::IsSubjectOfType: return setName(w_.subjectTypes);
        case Trig::HasIdea: return setName(w_.ideas);
        case Trig::HasIdeaGroup: case Trig::FullIdeaGroup: return setName(w_.ideaGroups);
        case Trig::HasFaction: return setName(w_.factions);
        case Trig::HasInstitution: return setName(w_.institutions);
        case Trig::TechnologyGroup: return setName(w_.techGroups);
        case Trig::Personality: return setName(w_.aiPersonalities);
        case Trig::RulerHasPersonality: return setName(w_.personalities);
        case Trig::HasGovernmentAttribute: return setName(w_.reformAttributes);
        case Trig::HasBuilding: return setName(w_.buildings);
        case Trig::Dynasty:
            if (scopeRef(value).kind != Ref::None) return setRef(value);
            return setName(w_.dynasties);
        case Trig::HasOpinion: case Trig::ReverseHasOpinion:
            if (!fx::parse(field("value"), t.value)) { why = "fields"; return false; }
            return setRef(field("who"));
        case Trig::FactionInfluence:
            value = field("faction");
            if (!fx::parse(field("influence"), t.value)) { why = "fields"; return false; }
            return setName(w_.factions);
        case Trig::EmployedAdvisor:
            if (!fx::parse(field("skill"), t.value)) t.value = 1000;
            t.id = field("category") == "ADM" ? 0 : field("category") == "DIP" ? 1 : 2;
            return true;
        case Trig::AiAttitude:
            if (field("attitude") != "attitude_threatened") { why = "attitude"; return false; }
            return setRef(field("who"));
        case Trig::HasLocalModifierValue: {
            Fx v;
            if (!fx::parse(field("value"), v)) { why = "fields"; return false; }
            t.value = v;
            t.id = ops_.bind("modifier:" + std::string(field("which")));
            if (t.id == NONE) { why = "unknown figure"; return false; }
            return true;
        }
        case Trig::HasSavedTarget: t.who = {Ref::Target, sym_.targets.intern(value)}; return true;
        case Trig::TradeCompanyRegion: return setName(w_.tradeCompanyRegions);
        case Trig::ColonialRegion: return setName(w_.colonialRegions);
        case Trig::IsYear: case Trig::IsMonth: {
            Fx v;
            if (!fx::parse(value, v)) { why = "number expected"; return false; }
            t.kind = Trig::Never;
            // months count from 0 (January)
            t.yes = !(info->kind == Trig::IsYear ? w_.startDate / 10000 >= v / 1000 : w_.startDate / 100 % 100 - 1 >= v / 1000);
            return true;
        }
        default: why = "trigger without a reader"; return false;
    }
}

// ---------------------------------------------------------------------------------------------------- evaluation

namespace {
bool holds(const std::vector<Id>& v, Id x) { return std::find(v.begin(), v.end(), x) != v.end(); }

// the country a province or country scope speaks for
Ent countryOf(const World& w, Ent e) { return e == NONE ? NONE : w.isProvince(e) ? w.p(e).owner : e; }

// `government = X`: a tribe whose council reform says republic = yes answers to `republic`, a republic with
// Pol_ExtraPowers2 (dictatorship = yes) to `dictatorship` only (Rights_* of BAL, VER, MAN, MAS, ANC in POP_Init)
int governmentOf(const World& w, const Country& c) {
    static constexpr std::array<std::string_view, 6> names = {"dictatorship", "republic", "religion", "tribal", "monarchy", "native_mechanic"};
    for (size_t i = 0; i < names.size(); ++i) {
        const Id a = w.reformAttributes.find(names[i]);
        if (a != NONE && holds(c.attributes, a)) return static_cast<int>(i);
    }
    return NONE;
}

// reached from its owner's capital over provinces of the same owner; worked out for all at once per epoch
bool connectedByLand(const World& w, Ent prov) {
    if (w.landEpoch != w.epoch) {
        w.landEpoch = w.epoch;
        w.landConnected.assign(static_cast<size_t>(w.nProv), 0);
        std::vector<Ent> todo;
        for (const Country& c : w.country) {
            if (c.capital == NONE || c.owned.empty()) continue;
            const Ent own = w.p(c.capital).owner;
            if (own == NONE || &w.c(own) != &c) continue;
            w.landConnected[static_cast<size_t>(c.capital)] = 1;
            todo.push_back(c.capital);
            while (!todo.empty()) {
                const Ent at = todo.back();
                todo.pop_back();
                for (const Ent n : w.neighbors[static_cast<size_t>(at)]) {
                    uint8_t& seen = w.landConnected[static_cast<size_t>(n)];
                    if (!seen && w.p(n).owner == own) { seen = 1; todo.push_back(n); }
                }
            }
        }
    }
    return w.landConnected[static_cast<size_t>(prov)] != 0;
}

// The capital of the other country lies in a province that the country or its technology group has discovered.
bool knowsCountry(const World& w, Ent c, Ent other) {
    if (c == other) return true;
    const Ent cap = w.c(other).capital;
    if (cap == NONE) return false;
    const Province& p = w.p(cap);
    return holds(p.discoveredByGroups, w.c(c).techGroup) || holds(p.discoveredBy, c);
}

// Distances: one unit = 7/4 pixels between the centres of two provinces. Observed with trade ranges: with 1.55 to 1.84 the prices of 7eebc8bbb
// are as close as with other dice; outside of that whole trade nodes are cut off (Swahili coast) or joined (Colombia and Peru) that are not in
// POP_Init.
int64_t pixels2(const Province& a, const Province& b) {
    const int64_t dx = a.x - b.x, dy = a.y - b.y;
    return dx * dx + dy * dy;
}
bool inside(int64_t pixels2, Fx units) { return pixels2 * 16000000 <= 49 * static_cast<int64_t>(units) * units; }
int64_t round2(const World& w, const Province& a, const Province& b) {
    int64_t dx = a.x > b.x ? a.x - b.x : b.x - a.x;
    if (w.mapWidth > 0) dx = std::min<int64_t>(dx, w.mapWidth - dx);
    return dx * dx + static_cast<int64_t>(a.y - b.y) * (a.y - b.y);
}
bool within(const Province& a, const Province& b, Fx units) { return inside(pixels2(a, b), units); }

constexpr int32_t FAR = 1 << 30;

// Trade range, measured in the running game: the asking province is no further than the country's range (1 pixel per unit)
//  - from the nearest cored province of the country, in a straight line, or
//  - by sea from one of its cored ports: from the port to the sea province it faces, from sea province to sea province, to the port of the asking
//    province (what each step costs: Filler::seaCosts). A province without a port is reached through harbourOf(), and the land behind it costs nothing.
const World::Reach& reach(const World& w, Ent c) {
    if (w.reach.empty()) w.reach.resize(static_cast<size_t>(w.nCountry));
    World::Reach& r = w.reach[static_cast<size_t>(c - w.nProv)];
    if (r.epoch == w.epoch) return r;
    r.epoch = w.epoch;
    r.line.assign(static_cast<size_t>(w.nProv), -1);
    r.sea.assign(static_cast<size_t>(w.nProv), FAR);
    std::vector<std::pair<int32_t, Ent>> heap;
    const auto later = [](const auto& a, const auto& b) { return a > b; };
    const auto reached = [&](Ent z, int32_t x) {
        if (int32_t& v = r.sea[static_cast<size_t>(z)]; x < v) { v = x; heap.emplace_back(x, z); std::push_heap(heap.begin(), heap.end(), later); }
    };
    for (const Ent e : w.c(c).owned) if (const Province& p = w.p(e); p.hasPort && p.seaZone != NONE && holds(p.cores, c)) reached(p.seaZone, w.portOut[static_cast<size_t>(e)]);
    while (!heap.empty()) {
        std::pop_heap(heap.begin(), heap.end(), later);
        const auto [x, z] = heap.back();
        heap.pop_back();
        if (x > r.sea[static_cast<size_t>(z)]) continue;
        const auto& next = w.seaNeighbors[static_cast<size_t>(z)];
        const auto& cost = w.seaCost[static_cast<size_t>(z)];
        for (size_t k = 0; k < cost.size(); ++k) if (const int64_t y = int64_t{x} + cost[k]; y < FAR) reached(next[k], static_cast<int32_t>(y));
    }
    return r;
}
bool provinceInRange(const World& w, WorldOps& ops, Ent prov, Ent c) {
    const World::Reach& r = reach(w, c);
    const Fx range = ops.tradeRange(c);
    const Province& to = w.p(prov);
    int32_t& line = r.line[static_cast<size_t>(prov)];
    if (line < 0) {
        int64_t d = INT64_MAX;
        for (const Ent e : w.c(c).owned) if (const Province& p = w.p(e); holds(p.cores, c)) d = std::min(d, round2(w, p, to));
        line = static_cast<int32_t>(std::min<int64_t>(d, INT32_MAX));
    }
    // whole pixels count: 220.99 is in a range of 220, 221.00 is not (none of 165 pairs near the edge wrong)
    if (const int64_t whole = range / 1000 + 1; line != INT32_MAX && int64_t{line} < whole * whole) return true;
    const auto landing = [&](Ent e) {
        const Province& p = w.p(e);
        const int32_t x = p.hasPort && p.seaZone != NONE ? r.sea[static_cast<size_t>(p.seaZone)] : FAR;
        return x < FAR ? x + w.portIn[static_cast<size_t>(e)] : FAR;
    };
    const Ent port = to.hasPort ? prov : to.owner == NONE ? NONE : harbourOf(w, prov);
    return port != NONE && landing(port) <= range;
}

bool ask(const World& w, WorldOps& ops, const TrigRec& t, Ent e, Ent who) {
    if (e == NONE) return false;
    const bool isP = w.isProvince(e);
    const Province* p = isP ? &w.p(e) : nullptr;
    const Country* c = isP ? nullptr : &w.c(e);
    const Country* o = isP ? (p->owner == NONE ? nullptr : &w.c(p->owner)) : c;                      // owner, or the country itself
    switch (t.kind) {
        case Trig::ProvinceId: return isP && e == (t.id != NONE ? t.id : who);
        case Trig::Area: return isP && p->area == t.id;
        case Trig::Region: return isP && p->region == t.id;
        case Trig::Superregion: return isP && p->superregion == t.id;
        case Trig::Continent: return isP && p->continent == t.id;
        case Trig::ProvinceGroup: return isP && holds(w.groupProvinces[static_cast<size_t>(t.id)], e);
        case Trig::HasTerrain: return isP && p->terrain == t.id;
        case Trig::HasClimate: return isP && holds(w.climateProvinces[static_cast<size_t>(t.id)], e);
        case Trig::HasPort: return isP && p->hasPort;
        case Trig::IsSea: return isP && p->kind == Kind::Sea;
        case Trig::IsWasteland: return isP && p->kind == Kind::Wasteland;
        case Trig::IsIsland: case Trig::SameIsland: return isP && p->isIsland;
        case Trig::SameTradeNode: return isP && who != NONE && w.isProvince(who) && p->tradeNode != NONE && p->tradeNode == w.p(who).tradeNode;

        case Trig::OwnedBy: return isP && who != NONE && p->owner == (w.isProvince(who) ? w.p(who).owner : who);
        case Trig::IsCity: return isP && p->isCity;
        case Trig::IsColony: return isP && p->isColony;
        case Trig::IsCapital: return isP && p->owner != NONE && w.c(p->owner).capital == e;
        case Trig::IsCapitalOf: return isP && who != NONE && !w.isProvince(who) && w.c(who).capital == e;
        case Trig::TradeGoods: return isP && p->tradeGood == t.id;
        case Trig::Culture: return isP && p->culture == t.id;
        case Trig::PrimaryCulture: return c && c->culture == t.id;
        case Trig::CultureGroup: {
            const Id mine = isP ? p->culture : c->culture;
            if (mine == NONE) return false;
            const Id g = w.groupOfCulture[static_cast<size_t>(mine)];
            if (t.id != NONE) return g == t.id;
            if (who == NONE) return false;
            const Id other = w.isProvince(who) ? w.p(who).culture : w.c(who).culture;
            return other != NONE && w.groupOfCulture[static_cast<size_t>(other)] == g;
        }
        case Trig::Religion: {
            const Id mine = isP ? p->religion : c->religion;
            if (t.id != NONE) return mine == t.id;
            return who != NONE && mine != NONE && mine == (w.isProvince(who) ? w.p(who).religion : w.c(who).religion);
        }
        case Trig::ReligionGroup: {
            const Id mine = isP ? p->religion : c->religion;
            if (mine == NONE) return false;
            const Id g = w.groupOfReligion[static_cast<size_t>(mine)];
            if (t.id != NONE) return g == t.id;
            const Id other = who == NONE ? NONE : w.isProvince(who) ? w.p(who).religion : w.c(who).religion;
            return other != NONE && w.groupOfReligion[static_cast<size_t>(other)] == g;
        }
        case Trig::SecondaryReligion: return c && c->secondaryReligion == t.id;
        case Trig::HasMatchingReligion: return c && (c->religion == t.id || c->secondaryReligion == t.id);
        case Trig::IsReligionEnabled: return holds(w.enabledReligions, t.id);
        case Trig::IsOverseas: {                     // another continent than the capital, and no way to it over own land
            if (!isP || p->owner == NONE) return false;
            const Ent cap = w.c(p->owner).capital;
            return cap != NONE && w.p(cap).continent != p->continent && !connectedByLand(w, e) && !within(*p, w.p(cap), w.overseasDistance);
        }
        case Trig::ControlledBy: return isP && who != NONE && p->controller == countryOf(w, who);
        case Trig::IsCore: case Trig::IsStateCore:
            return isP && (t.kind == Trig::IsCore || (p->state && !p->tradeCompany)) && who != NONE && std::find(p->cores.begin(), p->cores.end(), countryOf(w, who)) != p->cores.end();
        case Trig::IsPartOfHre: return isP ? p->hre : c->capital != NONE && w.p(c->capital).hre;
        case Trig::IsOwnedByTradeCompany: return isP && p->tradeCompany;
        case Trig::IsEmpty: return isP && p->kind == Kind::Land && p->owner == NONE;
        case Trig::IsState: return isP && p->owner != NONE && p->state && !p->tradeCompany;
        case Trig::IsTerritory: return isP && p->owner != NONE && !(p->state && !p->tradeCompany);
        case Trig::IsInCapitalArea: return isP && p->owner != NONE && connectedByLand(w, e);                  // not the area of the capital: the name is older than states
        case Trig::HasOwnerCulture: return isP && o && p->culture != NONE && p->culture == o->culture;
        case Trig::HasOwnerAcceptedCulture: return isP && o && p->culture != NONE && w.accepts(*o, p->culture);
        case Trig::HasOwnerReligion: return isP && o && p->religion != NONE && p->religion == o->religion;
        case Trig::TradeCompanyRegion: return isP && p->tradeCompanyRegion == t.id;
        case Trig::ColonialRegion: return isP && p->colonialRegion == t.id;
        case Trig::CountryOrVassalHolds: return isP && who != NONE && p->owner != NONE && (p->owner == who || w.c(p->owner).overlord == who);

        case Trig::TagIs: return c && who == e;
        case Trig::Exists: {
            const Ent x = who == NONE ? e : who;
            return !w.isProvince(x) && !w.c(x).owned.empty();
        }
        case Trig::Government: return c && governmentOf(w, *c) == t.id;
        case Trig::HasReform: return c && holds(c->reforms, t.id);
        case Trig::IsNomad: return c && c->nomad;
        case Trig::IsTribal: return c && c->tribal;
        case Trig::IsSubject: return c && c->overlord != NONE;
        case Trig::IsSubjectOf: return c && who != NONE && c->overlord == who;
        case Trig::OverlordOf: return c && who != NONE && !w.isProvince(who) && w.c(who).overlord == e;
        case Trig::IsSubjectOfType: return c && c->overlord != NONE && c->subjectType == t.id;
        case Trig::TransfersTradePowerTo: return c && who != NONE && c->tradePowerTo == who;
        case Trig::TradeEmbargoBy: return c && who != NONE && !w.isProvince(who) && holds(w.c(who).embargoes, e);
        case Trig::TradeEmbargoing: return c && who != NONE && holds(c->embargoes, who);
        case Trig::WarWith: return c && who != NONE && holds(c->warWith, who);
        case Trig::AllianceWith: return c && who != NONE && holds(c->allies, who);
        case Trig::KnowsCountry: return c && who != NONE && !w.isProvince(who) && knowsCountry(w, e, who);
        case Trig::TradeRange: {                     // is the province in range of the country (or owner of the province) `who`
            const Ent by = who == NONE ? NONE : countryOf(w, who);
            return isP && by != NONE && provinceInRange(w, ops, e, by);
        }
        case Trig::Ai: return c && w.human != e;
        case Trig::HasIdea:
            if (!c) return false;
            for (const Idea& i : c->ideas) {
                const auto& l = w.ideasOfGroup[static_cast<size_t>(i.group)];
                for (int32_t n = 0; n < i.count && n < static_cast<int32_t>(l.size()); ++n) if (l[static_cast<size_t>(n)] == t.id) return true;
            }
            return false;
        case Trig::HasIdeaGroup:
            return c && std::any_of(c->ideas.begin(), c->ideas.end(), [&](const Idea& i) { return i.group == t.id; });
        case Trig::FullIdeaGroup:
            return c && std::any_of(c->ideas.begin(), c->ideas.end(), [&](const Idea& i) { return i.group == t.id && i.count >= static_cast<int32_t>(w.ideasOfGroup[static_cast<size_t>(i.group)].size()); });
        case Trig::IdeasOf:
            return t.value <= 0 || (c && std::any_of(c->ideas.begin(), c->ideas.end(), [&](const Idea& i) { return i.group == t.id && i.count * 1000 >= t.value; }));
        case Trig::HasFaction: return c && !c->factionInfluence.empty() && w.celestialEmperor != e;     // the emperor of China has none (YUA)
        case Trig::HasInstitution:
            if (isP) return static_cast<size_t>(t.id) < p->institutions.size() && p->institutions[static_cast<size_t>(t.id)] >= 100000;
            return static_cast<size_t>(t.id) < c->embraced.size() && c->embraced[static_cast<size_t>(t.id)] != 0;
        case Trig::TechnologyGroup: return c && c->techGroup == t.id;
        case Trig::Personality: return c && c->aiPersonality == t.id;
        case Trig::RulerHasPersonality: return c && holds(c->ruler.personalities, t.id);
        case Trig::HasHeir: return c && c->heir;
        case Trig::HasRegency: return c && c->ruler.regency;
        case Trig::IsAtWar: return o && o->atWar;
        case Trig::HasGovernmentAttribute: return c && holds(c->attributes, t.id);
        case Trig::Dynasty:
            if (!c || c->ruler.dynasty == NONE) return false;
            if (t.id != NONE) return c->ruler.dynasty == t.id;
            return who != NONE && !w.isProvince(who) && w.c(who).ruler.dynasty == c->ruler.dynasty;
        case Trig::IsEmperor: return c && w.emperor == e;
        case Trig::IsEmperorOfChina: return c && w.celestialEmperor == e;
        case Trig::IsPapalController: return c && w.papalController == e;

        case Trig::HasOpinion: case Trig::ReverseHasOpinion: {
            if (!c || who == NONE) return false;
            const Ent other = countryOf(w, who);
            return other != NONE && (t.kind == Trig::HasOpinion ? w.opinion(e, other) : w.opinion(other, e)) >= t.value;
        }
        case Trig::HasBuilding: return isP && static_cast<size_t>(t.id) < p->buildings.size() && p->buildings[static_cast<size_t>(t.id)] != 0;
        case Trig::FactionInfluence:                 // whole numbers (recon C 3.4)
            return c && static_cast<size_t>(t.id) < c->factionInfluence.size() && c->factionInfluence[static_cast<size_t>(t.id)] / 1000 >= t.value / 1000;
        case Trig::EmployedAdvisor: return false;    // no advisors in the neutral start; see DESIGN.md
        case Trig::HasCardinal: return isP && p->cardinal;
        case Trig::HasLocalModifierValue: return isP && ops.value(t.id, e) >= t.value;
        case Trig::AiAttitude: return c && c->threatened;                     // only asked for attitude_threatened
        case Trig::IsStrongestTradePower:
            if (!p || who == NONE || p->tradeNode == NONE || static_cast<size_t>(p->tradeNode) >= w.strongestTrader.size()) return false;
            return w.strongestTrader[static_cast<size_t>(p->tradeNode)] == who;
        case Trig::HasMostProvinceTradePower: return p && who != NONE && p->tradeNode != NONE && ops.mostProvincePower(p->tradeNode) == who;
        case Trig::HasSavedTarget: return who != NONE;
        case Trig::IsYear: case Trig::IsMonth: case Trig::HasDiscovered: case Trig::Never: case Trig::Count: return false;
    }
    return false;
}
}  // namespace

bool evalTrig(const World& w, WorldOps& ops, const TrigRec& t, Ent e, Ent who) {
    if (t.who.kind == Ref::Fixed) who = t.who.arg;
    return ask(w, ops, t, e, who) == t.yes;
}

bool evalSet(const World& w, WorldOps& ops, const SetNode& s, Ent e) {
    switch (s.type) {
        case SetNode::Leaf: return evalTrig(w, ops, s.leaf, e, NONE);
        case SetNode::Not: return !evalSet(w, ops, s.kids[0], e);
        case SetNode::And:
            for (const SetNode& k : s.kids) if (!evalSet(w, ops, k, e)) return false;
            return true;
        case SetNode::Or:
            for (const SetNode& k : s.kids) if (evalSet(w, ops, k, e)) return true;
            return false;
    }
    return false;
}

}  // namespace simlab
