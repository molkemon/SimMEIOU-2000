// Inputs of a run that EU4 rolls at random or that we only know from observation.
//
// JSON object, every part optional; unknown parts are an error. A file is laid over the shipped defaults (defaults.cpp).
//   "rulers":           {"TAG": {"adm": 3, "dip": 2, "mil": 4, "personalities": ["just_personality"]}}
//                       skills 0..6; a missing skill or list keeps the history's, and without one the neutral value (3, none)
//   "ai":               {"TAG": "ai_militarist"}            AI personality (trigger `personality`)
//   "trade_top":        {"rhein_node": "KOL"}              the country with the most power in the trade node on the first day, for good (trigger is_strongest_trade_power)
//   "rival_pool":       {"games": 3, "MGH": {"CHG": 3, "QIN": 1}}      how often a country had this rival in saves of the first day; rolled when "rivals" is missing
//   "opinion_ai":       {"YUA": {"LNG": [-88, -88, -144, -144]}}      like "opinions" where the holder's AI matters: diplomat, capitalist, militarist, balanced
//   "opinion_table":    {"SID": {"BAE": -160}}              the opinion itself, in place of rule and "opinions" (a save: rivals of the day count)
//   "rivals":           {"MGH": ["CHG", "QIN"]}           one power projection less for each that loses all provinces
//   "threatened":       ["TAG"]                             countries whose AI feels threatened by a neighbour (trigger `ai_attitude`)
//   "power_projection": {"TAG": 1.5}                        from rivals the AI chose and from being a great power (TN_SectorScore)
//   "army_size":        {"TAG": 0}                          regiments, frozen likewise; default 1
//   "top_faction":      {"TAG": "FC_BU"}                    default: computed from ideas and reforms (recon C 3.4)
//   "capitals":         {"TAG": 1234}                       capital the engine moved because the country does not own it
//   "cultures_dropped": {"TAG": 2}                          accepted cultures over the limit
//   "islands":          [648]                               is_island in spite of a land neighbour
//   "terrain":          {"1035": "taiga"}                   provinces without terrain_override where the counting rule fails
//   "opinions":         {"TAG": {"TAG2": 25}}               opinion of TAG of TAG2, default 0
//   "modifiers":        {"TAG": {"build_time": 0.25}}       modifier values of a country whose source is not known
//   "countries":        {"TAG": {"rank": 2, "corruption": 14.7, "stability": 1, "legitimacy": 29.9, "absolutism": 30}}   figures that differ from what the history gives
//   "about":            text or object, ignored (where the values come from)
#pragma once
#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace world {

struct RulerInput {
    int adm = -1, dip = -1, mil = -1;                   // -1 = not given
    bool has_personalities = false;
    std::vector<std::string> personalities;
};

struct Inputs {
    std::map<std::string, RulerInput> rulers;
    std::map<std::string, std::string> ai, top_faction, trade_top;
    std::map<std::string, int32_t> army_size, capitals, cultures_dropped, rank;
    std::map<std::string, int32_t> corruption, stability, legitimacy, absolutism, power_projection;                // thousandths
    std::map<std::string, std::map<std::string, int32_t>> modifiers;    // thousandths
    std::map<std::string, std::vector<std::string>> rivals;
    std::map<std::string, std::map<std::string, int32_t>> rival_pool;
    int32_t rival_games = 1;
    std::map<std::string, std::map<std::string, std::vector<int32_t>>> opinion_ai;
    std::set<int> islands;
    std::set<std::string> threatened;
    std::map<int, std::string> terrain;
    std::map<std::pair<std::string, std::string>, int32_t> opinion_table;
    std::map<std::pair<std::string, std::string>, int32_t> opinions;   // thousandths

    void merge(std::string_view json, const std::string& name);        // later values win; throws Error
};

extern const char* const default_inputs[];              // pieces of one JSON text, ends with nullptr
const Inputs& shipped_inputs();

}  // namespace world
