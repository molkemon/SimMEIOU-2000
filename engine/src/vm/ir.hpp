// The compiled program. One instruction = 16 bytes; jumps are relative to the instruction itself (field c).
// `acc` is the one register: a value loaded from another scope or from the world, used by the *A instructions.
#pragma once
#include <cstdint>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

#include "simlab/world.hpp"

namespace simlab {

#define SIMLAB_OPS(X)                                                                                              \
    X(Nop) X(Jmp) X(Call) X(Ret) X(Halt)                                                                           \
    X(SetI) X(SetK) X(SetA) X(AddI) X(AddK) X(AddA) X(SubI) X(SubK) X(SubA)                                        \
    X(MulI) X(MulK) X(MulA) X(DivI) X(DivK) X(DivA) X(Sqrt)                                                        \
    X(LdVar) X(LdVal) X(LdValOf) X(LdOpinion)                                                                      \
    X(JGeI) X(JLtI) X(JEqI) X(JNeI) X(JGeK) X(JLtK) X(JEqK) X(JNeK) X(JGeA) X(JLtA) X(JEqA) X(JNeA)                \
    X(JFlag) X(JNFlag) X(JFlagOf) X(JNFlagOf) X(JGlob) X(JNGlob) X(JMod) X(JNMod) X(JSet) X(JNSet) X(JTrig) X(JNTrig)                     \
    X(JEnt) X(JNEnt) X(JValGe) X(JValLt)                                                                           \
    X(SetFlag) X(ClrFlag) X(SetFlagOf) X(ClrFlagOf) X(SetGlob) X(ClrGlob) X(AddMod) X(RemMod) X(SaveTarget) X(SaveGlobalTarget)              \
    X(Enter) X(Leave) X(Loop) X(Next) X(EndLoop) X(Collect) X(LoopCollected) X(PickCollected)                      \
    X(WhileBegin) X(WhileTest) X(WhileEnd) X(Random) X(RandomList) X(Event) X(Apply) X(Effect) X(Log)              \
    X(Unsupported) X(TraceIn) X(TraceOut)                                                                          \
    X(SetRun) X(SetZeroRun)

enum class Op : uint16_t {
#define X(n) n,
    SIMLAB_OPS(X)
#undef X
    Count
};
const char* opName(Op op);

struct Ins {
    Op op = Op::Nop;
    uint16_t x = 0;
    int32_t a = 0, b = 0, c = 0;
};
static_assert(sizeof(Ins) == 16);

// Where a name like PREV, owner or event_target:x points to
enum class Ref : uint8_t { This, Prev, PrevPrev, Root, From, Owner, Controller, Overlord, Emperor, Capital, SeaZone, Fixed, Target, None };
struct ScopeRef {
    Ref kind = Ref::None;
    int32_t arg = 0;                                 // Fixed: entity, Target: id
};

enum class List : uint8_t {
    Provinces, Countries, Owned, Neighbors, SeaNeighbors, Subjects, Allies, Fixed, Area, Region, NodeProvinces, NodeCountries,
    KnownCountries, NeighborCountries, Set
};

// Yes/no and name triggers that read World. Order = trigTable in triggers.cpp.
enum class Trig : uint16_t {
    // map, never changes
    ProvinceId, Area, Region, Superregion, Continent, ProvinceGroup, HasTerrain, HasClimate, HasPort, IsSea, IsWasteland, IsIsland, SameTradeNode, SameIsland, TradeCompanyRegion, ColonialRegion,
    // political state: changes only through WorldOps (epoch)
    OwnedBy, IsCity, IsColony, IsCapital, IsCapitalOf, TradeGoods, Culture, CultureGroup, Religion, ReligionGroup, IsOverseas, ControlledBy,
    IsCore, IsStateCore, IsEmpty, IsOwnedByTradeCompany, IsPartOfHre, IsState, IsTerritory, IsInCapitalArea, HasOwnerCulture, HasOwnerAcceptedCulture, HasOwnerReligion, CountryOrVassalHolds,
    TagIs, Exists, Government, HasReform, IsNomad, IsTribal, IsSubject, IsSubjectOf, OverlordOf, IsSubjectOfType, TransfersTradePowerTo, TradeEmbargoBy,
    TradeEmbargoing, WarWith, AllianceWith, KnowsCountry, TradeRange, Ai, HasIdea, HasIdeaGroup, FullIdeaGroup, IdeasOf, PrimaryCulture,
    SecondaryReligion, IsReligionEnabled, HasFaction, HasInstitution, TechnologyGroup, Personality, RulerHasPersonality, HasHeir, HasRegency, IsAtWar,
    HasGovernmentAttribute, HasMatchingReligion, Dynasty, IsEmperor, IsEmperorOfChina, IsPapalController,
    // figures and other changing state
    HasOpinion, ReverseHasOpinion, HasBuilding, FactionInfluence, EmployedAdvisor, HasCardinal, AiAttitude, IsStrongestTradePower,
    HasMostProvinceTradePower, HasLocalModifierValue, IsYear, IsMonth, HasSavedTarget, HasDiscovered,
    // things that do not exist at the start date and that no reached effect creates: always `no`
    Never,
    // `if` inside a trigger etc. are compiled away; this one counts how many of its children hold
    Count
};

struct TrigRec {
    Trig kind = Trig::Never;
    bool yes = true;                                 // = yes / = no
    Id id = NONE;                                    // name operand, interned in the table the trigger uses
    ScopeRef who;
    Fx value = 0;
    uint8_t change = 0;                              // 0 = map (never), 1 = epoch, 2 = depends on the scope or on changing figures
};

// A condition whose answer per entity only changes with World's epoch: precomputed as a bit set
struct SetNode {
    enum Type : uint8_t { And, Or, Not, Leaf } type = Leaf;
    std::vector<SetNode> kids;
    TrigRec leaf;
};
struct SetRec {
    SetNode expr;
    bool isStatic = false;                           // map triggers only
    std::vector<uint64_t> bits;
    int64_t epoch = -1;
    int64_t missEpoch = -1;
    int32_t misses = 0;
    // for loops: members of a base list that pass, per base list id
    std::vector<Ent> list;
    std::vector<uint64_t> listBits;                  // the same as bits, when the base list is every_province
    int64_t listEpoch = -1;
    int32_t base = -1;                               // -1 no list, else List kind | arg << 8
};

struct Site { int32_t file = -1, line = 0, in = -1; };                          // file: Program::files, in: Program::places (when profiling)
// A definition whose statements were pasted into another one: chain of these up to the function (up = -1)
struct Place { int32_t def, up; };

struct EffectRec {                                   // engine effects that are not plain figures
    enum Type : uint8_t { CedeProvince, SetCapital, AddReform, AddInstitution, AddFaction, SetBuilding, DefineRuler, AddTradeMod, ChangeGoods, AddCardinal, AddToTradeCompany,
                          ChangeGovernment, CreateSubject, GrantIndependence, RemoveOpinion, Ignore } type = Ignore;
    ScopeRef who;
    Id id = NONE;
    Fx a = 0, b = 0, c = 0;
    bool on = true;
};

struct UnsupportedRec {
    std::string what;                                // the statement
    std::string where;                               // definition
    Site site;
    int64_t compiled = 0;                            // how often it was reached by the compiler
};

struct RandomListRec { std::vector<int32_t> weights; int32_t total = 0; std::vector<int32_t> jumps; };        // jumps relative to the instruction

struct LogRec { std::string name; int32_t var = -1; int32_t series = -1; Ent ent = NONE; };     // `Name: [GV_key]`, `Name: [101.GV_key]`; var -1 = plain text

struct EventRec {
    std::string id;
    const struct Event* ev = nullptr;
    bool province = false;
    int32_t entry = -1;                              // compiled on first use
    std::vector<int32_t> options;                    // entries of `option` (NONE: nothing in it), then of `after`
    int32_t choices = 0;                             // the first so many are options; with more than one the AI picks by `ai_chance`:
    int32_t weigh = -1;                              // code that puts the weight of each option (-1 = its trigger fails) into the variables
    std::vector<int32_t> weights;                    // ... named here
};

struct FuncRec {
    std::string name;                                // definition, or event:<id>
    std::string args;
    int32_t entry = 0, size = 0;
};

struct Program {
    std::vector<Ins> code;
    std::vector<Site> sites;                         // one per instruction
    std::vector<std::string> files;
    std::vector<Place> places;                       // CompileOptions::profile: where the instructions belong
    std::vector<std::string> placeNames;             // Place::def: definition or event:<id>
    std::vector<FuncRec> funcs;                      // in the order of `entry`
    std::vector<TrigRec> trigs;
    std::vector<SetRec> sets;
    std::vector<EntList> lists;
    std::vector<ScopeRef> refs;
    std::vector<EffectRec> effects;
    std::vector<RandomListRec> randoms;
    std::vector<LogRec> logs;
    std::vector<EventRec> events;
    std::vector<UnsupportedRec> unsupported;
    std::vector<std::pair<int32_t, Fx>> runs;        // operands of SetRun
    std::vector<std::string> flagBases;              // `set_province_flag = Name@PREV`: "p:Name", the scope's tag or id is added when it runs
    Interner flags;                                  // "p:name" for provinces, "c:name" for countries
    std::vector<std::string> series;                 // names logged by the census event, in order of first appearance

    const FuncRec* funcAt(int32_t pc) const;
    std::string siteText(int32_t pc) const;
    std::string disassemble(int32_t from, int32_t to, const Symbols& sym) const;
};

}  // namespace simlab
