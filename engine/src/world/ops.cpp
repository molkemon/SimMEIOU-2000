// The modifier model and the derived figures (recon C). Every figure has a source class:
//   exact     follows the state after every change
//   constant  frozen while the game is paused, or untouched by any reached script
//   modelled  plausible, not proven to the last digit; the comment says what is known
//
// modifier:x of a country or province = sum over its sources of trunc3(value * trunc3(scale)), in thousandths. Base sources (static
// modifiers, reforms, ideas, religion ...) are summed per entity and key; event modifiers add and subtract their values, so a read is
// one array access.
#include <algorithm>
#include <array>
#include <cassert>
#include <iterator>
#include <tuple>

#include "simlab/world.hpp"
#include "state.hpp"

namespace world {

using simlab::Ent;
using simlab::Fx;
using simlab::Id;
using simlab::NONE;

namespace {

constexpr int64_t trunc3(Fx value, Fx scale) { return (int64_t)value * scale / 1000; }

enum class Fig : uint8_t {
    Modifier,                                                            // a slot
    BaseTax, BaseProduction, BaseManpower, Development, LocalAutonomy, Devastation, Nationalism, Unrest, ProvinceTradePower, InstitutionProgress, NativeSize, CenterOfTrade,
    Adm, Dip, Mil, AdmTech, DipTech, MilTech, Rank, Stability, Legitimacy, HordeUnity, RepublicanTradition, Devotion, Meritocracy, Prestige, Corruption,
    WarExhaustion, Absolutism, Mercantilism, Piety, ArmyTradition, NavyTradition, PowerProjection, Innovativeness, Treasury, PapalInfluence,
    MaxManpower, Manpower, AverageAutonomy, ArmySize, NumCities, TotalDevelopment, NumMerchants, NumCardinals, NumLoans, NumSubjects, NumAllies,
    LandForcelimit, NavalForcelimit, HeavyShips, LightShips, Galleys, Transports, NavySize, FactionInfluence, Advisor, Religion, Const, HomeAutonomy
};

struct FigName { std::string_view name; Fig fig; Fx arg; bool constant; };
// Constants 0: there are no loans, mercenaries, colonies or trade companies while the sim runs (recon C 3.3).
constexpr FigName FIGS[] = {
    {"base_tax", Fig::BaseTax, 0, false}, {"base_production", Fig::BaseProduction, 0, false}, {"base_manpower", Fig::BaseManpower, 0, false},
    {"development", Fig::Development, 0, false}, {"local_autonomy", Fig::LocalAutonomy, 0, false}, {"devastation", Fig::Devastation, 0, false},
    {"nationalism", Fig::Nationalism, 0, true}, {"unrest", Fig::Unrest, 0, false}, {"province_trade_power", Fig::ProvinceTradePower, 0, false},
    {"native_size", Fig::NativeSize, 0, true}, {"center_of_trade", Fig::CenterOfTrade, 0, true},
    {"ADM", Fig::Adm, 0, false}, {"DIP", Fig::Dip, 0, false}, {"MIL", Fig::Mil, 0, false}, {"adm", Fig::Adm, 0, false}, {"dip", Fig::Dip, 0, false}, {"mil", Fig::Mil, 0, false},
    {"adm_tech", Fig::AdmTech, 0, true}, {"dip_tech", Fig::DipTech, 0, true}, {"mil_tech", Fig::MilTech, 0, true}, {"government_rank", Fig::Rank, 0, false},
    {"stability", Fig::Stability, 0, false}, {"legitimacy", Fig::Legitimacy, 0, false}, {"horde_unity", Fig::HordeUnity, 0, false},
    {"republican_tradition", Fig::RepublicanTradition, 0, false}, {"devotion", Fig::Devotion, 0, false}, {"meritocracy", Fig::Meritocracy, 0, false},
    {"prestige", Fig::Prestige, 0, false}, {"corruption", Fig::Corruption, 0, false}, {"war_exhaustion", Fig::WarExhaustion, 0, false},
    {"absolutism", Fig::Absolutism, 0, false}, {"mercantilism", Fig::Mercantilism, 0, false}, {"piety", Fig::Piety, 0, false},
    {"army_tradition", Fig::ArmyTradition, 0, false}, {"navy_tradition", Fig::NavyTradition, 0, false}, {"current_power_projection", Fig::PowerProjection, 0, false},
    {"innovativeness", Fig::Innovativeness, 0, false}, {"treasury", Fig::Treasury, 0, false}, {"papal_influence", Fig::PapalInfluence, 0, false},
    {"max_manpower", Fig::MaxManpower, 0, false}, {"manpower", Fig::Manpower, 0, false}, {"average_autonomy", Fig::AverageAutonomy, 0, false},
    {"average_home_autonomy", Fig::HomeAutonomy, 0, false}, {"army_size", Fig::ArmySize, 0, true}, {"num_of_cities", Fig::NumCities, 0, false},
    {"num_of_owned_provinces", Fig::NumCities, 0, false}, {"total_development", Fig::TotalDevelopment, 0, false}, {"num_of_merchants", Fig::NumMerchants, 0, false},
    {"num_of_cardinals", Fig::NumCardinals, 0, false}, {"num_of_loans", Fig::NumLoans, 0, true}, {"num_of_subjects", Fig::NumSubjects, 0, false},
    {"num_of_allies", Fig::NumAllies, 0, true}, {"land_forcelimit", Fig::LandForcelimit, 0, false}, {"naval_forcelimit", Fig::NavalForcelimit, 0, false},
    {"religion", Fig::Religion, 0, false},
    {"land_maintenance", Fig::Const, 1000, true}, {"naval_maintenance", Fig::Const, 1000, true}, {"navy_size", Fig::NavySize, 0, false},
    {"num_of_heavy_ship", Fig::HeavyShips, 0, false}, {"num_of_light_ship", Fig::LightShips, 0, false}, {"num_of_galley", Fig::Galleys, 0, false}, {"num_of_transport", Fig::Transports, 0, false},
    {"num_of_mercenaries", Fig::Const, 0, true}, {"artillery_fraction", Fig::Const, 0, true}, {"revanchism", Fig::Const, 0, true}, {"num_of_trade_companies", Fig::Const, 0, true},
    // paused, the income stays as the game estimated it on the first day: 0.5 for the empty AAA, the only country that asks (Diplo_Econ_Strength 0.575)
    {"colony", Fig::Const, 0, true}, {"inflation", Fig::Const, 0, true}, {"average_unrest", Fig::Const, 0, true}, {"monthly_income", Fig::Const, 500, true},
};

enum class Eff : uint8_t { Mandate, LocalAutonomy, SetLocalAutonomy, Devastation, BaseTax, BaseProduction, BaseManpower, Nationalism, Stability, Legitimacy, HordeUnity,
    RepublicanTradition, Devotion, Prestige, Corruption, WarExhaustion, Absolutism, Mercantilism, Meritocracy, ArmyTradition, NavyTradition, Piety, Treasury, YearsOfIncome,
    Manpower, PapalInfluence, Cardinal, AdmTech, DipTech, MilTech, Rank, HeavyShip, LightShip, Galley, Transport, Ignore };
struct EffName { std::string_view name; Eff eff; };
constexpr EffName EFFS[] = {
    {"local_autonomy", Eff::LocalAutonomy}, {"set_local_autonomy", Eff::SetLocalAutonomy}, {"devastation", Eff::Devastation}, {"base_tax", Eff::BaseTax},
    {"base_production", Eff::BaseProduction}, {"base_manpower", Eff::BaseManpower}, {"nationalism", Eff::Nationalism}, {"stability", Eff::Stability},
    {"legitimacy", Eff::Legitimacy}, {"horde_unity", Eff::HordeUnity}, {"republican_tradition", Eff::RepublicanTradition}, {"devotion", Eff::Devotion},
    {"prestige", Eff::Prestige}, {"corruption", Eff::Corruption}, {"war_exhaustion", Eff::WarExhaustion}, {"absolutism", Eff::Absolutism},
    {"mercantilism", Eff::Mercantilism}, {"meritocracy", Eff::Meritocracy}, {"army_tradition", Eff::ArmyTradition}, {"navy_tradition", Eff::NavyTradition},
    {"piety", Eff::Piety}, {"treasury", Eff::Treasury}, {"years_of_income", Eff::YearsOfIncome}, {"manpower", Eff::Manpower},
    {"papal_influence", Eff::PapalInfluence}, {"cardinal", Eff::Cardinal}, {"adm_tech", Eff::AdmTech}, {"dip_tech", Eff::DipTech}, {"mil_tech", Eff::MilTech},
    {"heavy_ship", Eff::HeavyShip}, {"light_ship", Eff::LightShip}, {"galley", Eff::Galley}, {"transport", Eff::Transport},
    {"set_government_rank", Eff::Rank}, {"yearly_manpower", Eff::Ignore}, {"mandate", Eff::Mandate}, {"yearly_sailors", Eff::Ignore}, {"sailors", Eff::Ignore},
};

class Ops final : public simlab::WorldOps {
public:
    Ops(simlab::World& world, simlab::Symbols& symbols, std::shared_ptr<Start> start, simlab::Diags& diags)
        : w_(world), sym_(symbols), s_(std::move(start)), n_((size_t)world.entities()), mods_(n_), slots_(n_), manpowerOf_((size_t)world.nProv), sumManpower_((size_t)world.nCountry) {
        (void)diags;
        stacks();
        lm_ = slot("local_manpower"); lmm_ = slot("local_manpower_modifier"); gm_ = slot("global_manpower"); gmm_ = slot("global_manpower_modifier");
        tp_ = slot("province_trade_power_value"); tpm_ = slot("province_trade_power_modifier"); gtpm_ = slot("global_prov_trade_power_modifier");
        me_ = slot("merchants"); lf_ = slot("land_forcelimit"); lfm_ = slot("land_forcelimit_modifier"); nf_ = slot("naval_forcelimit"); nfm_ = slot("naval_forcelimit_modifier");
        shogunate_ = s_->syms.find("shogunate"); daimyo_ = w_.subjectTypes.find("daimyo_vassal");
        noEffect_ = s_->syms.find("Pol_Provincial3");                    // its -0.15 global_autonomy is missing in all four countries that show it (JAP KOR TMN YUA); why is unknown
        autonomyBlock_ = s_->defs.static_modifiers.get(s_->syms.find("local_autonomy"));
        oe_ = slot("overextension_impact_modifier");
        min_ = slot("min_local_autonomy"); yl_ = slot("local_years_of_nationalism"); yc_ = slot("years_of_nationalism");
        tr_ = slot("trade_range"); trm_ = slot("trade_range_modifier");
        // triggered modifiers hold from the start (trade between Africa and India in POP_Init needs their trade range)
        triggered_.resize((size_t)world.nCountry); over_.assign((size_t)world.nCountry, 0); projection_.assign((size_t)world.nCountry, 0);
        for (Ent e = w_.nProv; e < w_.entities(); ++e) if (const Country* c = s_->countries.get(s_->syms.find(w_.c(e).tag)); c && !w_.c(e).special)
            for (const Block& b : s_->defs.triggered_modifiers.data)
                if (decide(*s_, b.sub("potential"), *c) == 1 && decide(*s_, b.sub("trigger"), *c) == 1) triggered_[(size_t)(e - w_.nProv)].push_back(&b);
        for (Sym f : s_->defs.forts.names) if (const Id b = w_.buildings.find(s_->str(f)); b != NONE) forts_.push_back(b);
        const Sym siege = s_->syms.find("under_siege");
        for (Ent p = 1; p < w_.nProv; ++p) if (const Province& h = s_->provinces[(size_t)p]; h.rebels && h.owner && h.controller == h.owner) site(p, s_->defs.static_modifiers.get(siege), true, true);
        for (const Block& b : s_->defs.great_projects.data) {                 // those built by the start date, at their first tier
            int at = 0, tier = 0; Date d;
            if (!whole(b.get("start"), at) || at <= 0 || at >= w_.nProv || !whole(b.get("starting_tier"), tier) || tier <= 0 || !parse_date(b.get("date"), d) || !(d <= s_->date)) continue;
            const Block t = b.sub("tier_" + std::to_string(tier));
            keep_.push_back(std::make_unique<std::array<Block, 3>>(std::array{t.sub("province_modifiers"), t.sub("area_modifier"), t.sub("country_modifiers")}));
            const auto& [own, area, country] = *keep_.back();
            site(at, &own, true, false); site(at, &country, false, true);
            if (w_.p(at).area != NONE) for (Ent q : w_.areaProvinces[(size_t)w_.p(at).area]) site(q, &area, true, false);
        }
        chooseFactions();
        chooseLucky();
        startTicks();
        lateReforms();
        recompute();
        for (Ent e = w_.nProv; e < w_.entities(); ++e) w_.c(e).manpower = maxManpower(e);
    }

    // ------------------------------------------------------------------------------------------------ figures
    int bind(std::string_view name) override {
        if (auto it = bound_.find(std::string(name)); it != bound_.end()) return it->second;
        Handle h{};
        std::string_view n = name;
        if (n.substr(0, 14) == "trigger_value:") n.remove_prefix(14);
        if (n.substr(0, 9) == "modifier:") {
            h = {Fig::Modifier, slot(n.substr(9)), false};
        } else {
            const FigName* f = std::find_if(std::begin(FIGS), std::end(FIGS), [&](const FigName& x) { return x.name == n; });
            if (f != std::end(FIGS)) h = {f->fig, f->arg, f->constant};
            else if (Id i = w_.institutions.find(n); i != NONE) h = {Fig::InstitutionProgress, i, false};
            else if (Id f2 = w_.factions.find(n); f2 != NONE) h = {Fig::FactionInfluence, f2, false};
            else if (Id a = w_.advisorTypes.find(n); a != NONE) h = {Fig::Advisor, a, true};
            else return bound_[std::string(name)] = NONE;
        }
        handles_.push_back(h);
        return bound_[std::string(name)] = (int)handles_.size() - 1;
    }
    bool constant(int handle) const override { return handles_[(size_t)handle].constant; }

    Fx value(int handle, Ent e) override {
        if (stale_) rebuild();
        const Handle h = handles_[(size_t)handle];
        if (h.fig == Fig::Modifier) return sums_[(size_t)h.arg][(size_t)e];
        if (h.fig == Fig::Const) return h.arg;
        if (w_.isProvince(e)) {
            const simlab::Province& p = w_.p(e);
            switch (h.fig) {
                case Fig::BaseTax: return p.baseTax;
                case Fig::BaseProduction: return p.baseProduction;
                case Fig::BaseManpower: return p.baseManpower;
                case Fig::Development: return p.baseTax + p.baseProduction + p.baseManpower;
                case Fig::LocalAutonomy: return counted(e);
                case Fig::Devastation: return p.devastation;
                case Fig::Nationalism: return p.nationalism;
                case Fig::Unrest: return p.unrest;                       // modelled: the history's value; read at setup only
                case Fig::NativeSize: return p.nativeSize;
                case Fig::CenterOfTrade: return p.centerOfTrade * 1000;
                // modelled: value * (1 + modifiers), no autonomy (with it 138 instead of 8 of 554 sector centres differ from POP_Init).
                // The scale is unknown and has no reader: the sim only looks for the largest one of a country in a node.
                case Fig::ProvinceTradePower: {
                    int64_t m = 1000 + sum(tpm_, e) + (p.owner == NONE ? 0 : sum(gtpm_, p.owner));
                    return m <= 0 ? 0 : (Fx)(sum(tp_, e) * m / 1000);
                }
                case Fig::InstitutionProgress: return p.institutions[(size_t)h.arg];
                case Fig::Religion: return (p.religion + 1) * 1000 - (p.religion == NONE ? 1000 : 0);      // no religion: -1
                default: return 0;
            }
        }
        const simlab::Country& c = w_.c(e);
        switch (h.fig) {
            case Fig::Adm: return c.ruler.adm * 1000;
            case Fig::Dip: return c.ruler.dip * 1000;
            case Fig::Mil: return c.ruler.mil * 1000;
            case Fig::AdmTech: return c.admTech * 1000;
            case Fig::DipTech: return c.dipTech * 1000;
            case Fig::MilTech: return c.milTech * 1000;
            case Fig::Rank: return c.rank * 1000;
            case Fig::Stability: return c.stability;
            case Fig::Legitimacy: return c.legitimacy;
            case Fig::HordeUnity: return c.hordeUnity;
            case Fig::RepublicanTradition: return c.republicanTradition;
            case Fig::Devotion: return c.devotion;
            case Fig::Meritocracy: return c.meritocracy;
            case Fig::Prestige: return c.prestige;
            case Fig::Corruption: return c.corruption;
            case Fig::WarExhaustion: return c.warExhaustion;
            case Fig::Absolutism: return c.absolutism / 1000 * 1000;     // whole number
            case Fig::Mercantilism: return c.mercantilism;
            case Fig::Piety: return c.piety;
            case Fig::ArmyTradition: return c.armyTradition;
            case Fig::NavyTradition: return c.navyTradition;
            case Fig::PowerProjection: return c.powerProjection;
            case Fig::Innovativeness: return c.innovativeness;
            case Fig::Treasury: return c.treasury;                       // modelled: only the script's own payments; the one reader asks for 7500
            case Fig::PapalInfluence: return c.papalInfluence;
            case Fig::MaxManpower: return maxManpower(e);
            case Fig::Manpower: return c.manpower;
            case Fig::AverageAutonomy: return c.averageAutonomy;         // cached: refresh()
            case Fig::ArmySize: return c.armySize;                       // constant, observed: 1 for nearly all
            case Fig::NumCities: return (Fx)c.owned.size() * 1000;
            case Fig::Development: case Fig::TotalDevelopment: return c.totalDevelopment < 0 ? development(c) : c.totalDevelopment;      // cached: refresh()
            case Fig::NumMerchants: return std::max<Fx>(0, (Fx)sum(me_, e));
            case Fig::NumCardinals: return c.cardinals * 1000;
            case Fig::NumLoans: return c.loans * 1000;
            case Fig::NumSubjects: return (Fx)c.subjects.size() * 1000;
            case Fig::NumAllies: return (Fx)c.allies.size() * 1000;
            case Fig::LandForcelimit: return forcelimit(e, lf_, lfm_);   // modelled: regiments have no reader, only the treasury >= 7500 test
            // 3 for everybody, the percentages on all of it (OMA, ORM, GUY), whole ships only (SP_Transport of all 699 countries in POP_Init, written at iteration 5)
            case Fig::NavalForcelimit: return (Fx)(std::max<int64_t>(0, 3000 + sum(nf_, e)) * std::max<int64_t>(0, 1000 + sum(nfm_, e)) / 1000000 * 1000);
            case Fig::HeavyShips: return c.heavyShips * 1000;
            case Fig::LightShips: return c.lightShips * 1000;
            case Fig::Galleys: return c.galleys * 1000;
            case Fig::Transports: return c.transports * 1000;
            case Fig::NavySize: return (c.heavyShips + c.lightShips + c.galleys + c.transports) * 1000;
            case Fig::FactionInfluence: return c.factionInfluence[(size_t)h.arg];
            case Fig::Advisor: return c.advisors[(size_t)h.arg];
            case Fig::Religion: return (c.religion + 1) * 1000 - (c.religion == NONE ? 1000 : 0);
            case Fig::HomeAutonomy: {                                    // display only
                int64_t t = 0; for (Ent p : c.owned) t += w_.p(p).localAutonomy;
                return c.owned.empty() ? 0 : (Fx)(t / (int64_t)c.owned.size());
            }
            default: return 0;
        }
    }

    // ------------------------------------------------------------------------------------------------ event modifiers
    void modifierAdded(Ent e, Id mod) override { if (stale_) rebuild(); mods_[(size_t)e].push_back(mod); event(e, mod, 1); syncAutonomy(e); }
    void modifierRemoved(Ent e, Id mod) override {
        if (stale_) rebuild();
        auto& v = mods_[(size_t)e];
        for (size_t i = v.size(); i--;) if (v[i] == mod) { v[i] = v.back(); v.pop_back(); event(e, mod, -1); syncAutonomy(e); return; }
    }
    bool modifierExists(Id mod) const override { return const_cast<Ops*>(this)->body(mod) != nullptr; }

    // ------------------------------------------------------------------------------------------------ effects
    void gameStarted() override {
        if (stale_) rebuild();
        settleAll();
        if (provincePower_.empty()) firstTrade();
        for (Ent e = w_.nProv; e < w_.entities(); ++e) refresh(w_.c(e));
    }
    void cedeProvince(Ent prov, Ent to) override {
        if (stale_) rebuild();
        simlab::Province& p = w_.p(prov);
        const Ent from = p.owner;
        if (from == to) return;
        const bool state = p.state;                                       // of the old owner
        // a state if the new owner has one in that area already, else a territory
        p.state = false;
        if (to != NONE && p.area != NONE) for (Ent q : w_.areaProvinces[(size_t)p.area]) if (q != prov && w_.p(q).owner == to && w_.p(q).state) { p.state = true; break; }
        if (from != NONE) {
            auto& o = w_.c(from).owned;
            o.erase(std::remove(o.begin(), o.end(), prov), o.end());
            sumManpower_[(size_t)(from - w_.nProv)] -= manpowerOf_[(size_t)prov];
        }
        p.owner = p.controller = to; p.isCity = to != NONE;
        if (to != NONE) { w_.c(to).owned.push_back(prov); sumManpower_[(size_t)(to - w_.nProv)] += manpowerOf_[(size_t)prov]; }
        // Separatism of a province whose new owner has no core: 75 + 15 for the terrain of 2731, the only one of the cession (Modi_Manpower 0.1)
        p.nationalism = 0;
        if (to != NONE && std::find(p.cores.begin(), p.cores.end(), to) == p.cores.end()) {
            const Block* land = p.terrain == NONE ? nullptr : s_->defs.terrains.get(s_->syms.find(w_.terrains.name(p.terrain)));
            const int64_t v = s_->years_of_nationalism + (land ? fixed(land->get("local_years_of_nationalism", "0")) : 0) + sum(yl_, prov) + sum(yc_, to);
            p.nationalism = (Fx)std::clamp<int64_t>(v, 0, 1000000);
        }
        ++w_.epoch;
        base(prov);
        if (from != NONE && w_.c(from).capital == prov && !w_.c(from).owned.empty()) moveCapital(from);
        if (from != NONE && w_.c(from).owned.empty()) {
            chooseLucky();
            for (const auto& [tag, list] : s_->inputs.rivals) if (std::count(list.begin(), list.end(), w_.c(from).tag)) if (const Ent e = w_.tag(tag); e != NONE) {
                simlab::Country& c = w_.c(e);
                c.powerProjection = std::max(0, c.powerProjection - 1000);
                if (e == to) { projection_[(size_t)(e - w_.nProv)] = c.powerProjection; base(e); }
            }
        }
        if (sited_.count(prov)) for (Ent k : {from, to}) if (k != NONE) base(k);
        lastOfState_ = state && !p.state && p.area != NONE && from != NONE;
        if (lastOfState_) for (Ent q : w_.areaProvinces[(size_t)p.area]) if (w_.p(q).owner == from) lastOfState_ = false;
    }
    // with its last province in the area the old owner loses the state there: only then the game looks at the autonomy of a ceded province again, which
    // becomes at least 50 (saves before and after the cession of 233 provinces to YUA: 47 of 47 such provinces that can tell, none of the 88 others;
    // 2731 has no other minimum). Not if the new owner has a state in the area (5372)
    void ceded(Ent prov) override { if (lastOfState_ && !counted_.empty()) counted_[(size_t)prov] = std::max(w_.p(prov).localAutonomy, 50000); lastOfState_ = false;
        if (!w_.neighbors.empty()) (void)harbourOf(w_, prov);              // chosen when a province changes hands, with the development of that moment
    }
    bool lastOfState_ = false;
    void setCapital(Ent country, Ent prov) override {
        simlab::Country& c = w_.c(country);
        if (c.capital != NONE) { auto& v = w_.capitalOf[(size_t)c.capital]; v.erase(std::remove(v.begin(), v.end(), country), v.end()); }
        c.capital = prov;
        if (prov != NONE) w_.capitalOf[(size_t)prov].push_back(country);
        ++w_.epoch;
    }
    int bindEffect(std::string_view name) override {
        if (name.substr(0, 4) == "add_") name.remove_prefix(4);
        for (size_t i = 0; i < std::size(EFFS); ++i) if (EFFS[i].name == name) return (int)i;
        return NONE;
    }
    void apply(int effect, Ent e, Fx amount) override {
        if (stale_) rebuild();
        const Eff k = EFFS[(size_t)effect].eff;
        auto add = [&](Fx& v, Fx lo, Fx hi) { v = (Fx)std::clamp<int64_t>((int64_t)v + amount, lo, hi); };
        if (w_.isProvince(e)) {
            simlab::Province& p = w_.p(e);
            switch (k) {
                case Eff::LocalAutonomy: case Eff::SetLocalAutonomy: {
                    if (k == Eff::SetLocalAutonomy) p.localAutonomy = std::clamp(amount, 0, 100000);
                    else {
                        if (amount > 0) p.localAutonomy = counted(e);        // an increase starts at the minimum, a decrease goes below it (0 -> 41 = 30 + 11)
                        add(p.localAutonomy, 0, 100000);
                    }
                    settle(e);                                            // the province's modifiers follow with their next change: syncAutonomy
                    break;
                }
                case Eff::Devastation: p.devastation = (Fx)std::clamp<int64_t>((int64_t)p.devastation + amount / 1000 * 1000, 0, 100000); break;      // whole points: 10.5 adds 10
                case Eff::BaseTax: develop(e, p.baseTax, amount); break;
                case Eff::BaseProduction: develop(e, p.baseProduction, amount); break;
                case Eff::BaseManpower: develop(e, p.baseManpower, amount); break;
                case Eff::Nationalism: add(p.nationalism, s_->min_nationalism, s_->max_nationalism); base(e); break;
                case Eff::Cardinal: if (amount && !p.cardinal) { p.cardinal = true; if (p.owner != NONE) ++w_.c(p.owner).cardinals; } break;
                default: break;
            }
            return;
        }
        simlab::Country& c = w_.c(e);
        switch (k) {
            case Eff::Stability: add(c.stability, -3000, 3000); break;
            case Eff::Legitimacy: if (hasAttribute(c, legit_) && !c.nomad) add(c.legitimacy, 0, 100000); break;
            case Eff::HordeUnity: if (c.nomad) add(c.hordeUnity, 0, 100000); break;
            case Eff::RepublicanTradition: if (hasAttribute(c, republic_)) add(c.republicanTradition, 0, 100000); break;
            case Eff::Devotion: if (hasAttribute(c, devotion_)) add(c.devotion, 0, 100000); break;
            case Eff::Prestige: add(c.prestige, -100000, 100000); break;
            case Eff::Corruption: add(c.corruption, 0, 100000); break;
            case Eff::WarExhaustion: add(c.warExhaustion, 0, 20000); break;
            case Eff::Rank: c.rank = amount / 1000; base(e); break;
            case Eff::Absolutism: add(c.absolutism, 0, 100000); break;
            case Eff::Mercantilism: add(c.mercantilism, 0, 100000); return;
            case Eff::Meritocracy: add(c.meritocracy, 0, 100000); break;
            case Eff::Mandate: add(c.mandate, 0, 100000); break;
            case Eff::ArmyTradition: add(c.armyTradition, 0, 100000); break;
            case Eff::NavyTradition: add(c.navyTradition, 0, 100000); break;
            case Eff::Piety: add(c.piety, -1000, 1000); return;
            case Eff::Treasury: add(c.treasury, simlab::FX_MIN, simlab::FX_MAX); return;
            case Eff::YearsOfIncome: return;                             // no income while paused; the reader's 7500 is far away (recon C 4)
            case Eff::Manpower: add(c.manpower, 0, maxManpower(e)); return;
            case Eff::PapalInfluence: add(c.papalInfluence, 0, 200000); return;
            case Eff::HeavyShip: if (builds(e, "heavy_ship")) { c.heavyShips += amount / 1000; refresh(c); } return;
            case Eff::LightShip: if (builds(e, "light_ship")) { c.lightShips += amount / 1000; refresh(c); } return;
            case Eff::Galley: if (builds(e, "galley")) { c.galleys += amount / 1000; refresh(c); } return;
            case Eff::Transport: if (builds(e, "transport")) { c.transports += amount / 1000; refresh(c); } return;
            case Eff::AdmTech: c.admTech += amount / 1000; ++w_.epoch; break;
            case Eff::DipTech: c.dipTech += amount / 1000; ++w_.epoch; break;
            case Eff::MilTech: c.milTech += amount / 1000; ++w_.epoch; break;
            default: return;
        }
        base(e);
        if (k == Eff::Legitimacy || k == Eff::HordeUnity) for (Ent x : c.subjects) if (rightToRule(w_.c(x)) != w_.c(x).legitimacy) base(x);
    }
    // trade is not worked out again while paused: as on the first day, when only CHC in Lima has any (its sector is served before 42 others)
    Ent mostProvincePower(Id node) override { return (size_t)node < provincePower_.size() ? provincePower_[(size_t)node] : NONE; }
    void firstTrade() {
        const int power = bind("province_trade_power");
        if (stale_) rebuild();
        provincePower_.assign(w_.nodeProvinces.size(), NONE);
        for (size_t n = 0; n < w_.nodeProvinces.size(); ++n) {
            std::map<Ent, int64_t> of;
            for (Ent p : w_.nodeProvinces[n]) if (w_.p(p).owner != NONE) if (const Fx v = value(power, p); v > 0) of[w_.p(p).owner] += v;
            for (const auto& [c, v] : of) if (provincePower_[n] == NONE || v > of[provincePower_[n]]) provincePower_[n] = c;
        }
    }
    std::vector<Ent> provincePower_;
    Fx tradeRange(Ent c) override {
        const auto& t = s_->defs.trade_range;
        const int64_t base = t.empty() ? 0 : (int64_t)t[(size_t)std::clamp<int32_t>(w_.c(c).dipTech, 0, (int32_t)t.size() - 1)] * 1000;
        return (Fx)std::max<int64_t>(0, (base + sum(tr_, c)) * (1000 + sum(trm_, c)) / 1000);
    }
    void setReforms(Ent country, const std::vector<Id>& reforms) override {
        Stack& st = stacks_[(size_t)(country - w_.nProv)];
        if (st.gov) { const Sym basic = st.reforms.empty() ? 0 : st.reforms[0]; st.reforms.assign(st.gov->levels.size() + 1, 0); st.reforms[0] = basic; } else st.reforms.clear();
        for (Id r : reforms) if (!st.gov || st.reforms[0] != s_->sym(w_.reforms.name(r))) addReform(country, r);
    }
    void addReform(Ent country, Id reform) override {
        if (stale_) rebuild();
        Stack& st = stacks_[(size_t)(country - w_.nProv)];
        const Sym r = s_->sym(w_.reforms.name(reform));
        int at = -1;
        if (st.gov) for (size_t k = 0; k < st.gov->levels.size(); ++k) if (std::find(st.gov->levels[k].begin(), st.gov->levels[k].end(), r) != st.gov->levels[k].end()) at = (int)k;
        if (at >= 0) { if (st.reforms[(size_t)at + 1] == r) return; st.reforms[(size_t)at + 1] = r; }         // one per level, the new one wins
        else { if (std::find(st.reforms.begin(), st.reforms.end(), r) != st.reforms.end()) return; st.reforms.push_back(r); }
        set_reforms(*s_, w_, country, st.reforms);
        ++w_.epoch;
        base(country);
    }
    // The new government starts with its basic reform only; reforms of no level (Pol_NominalEmpire) stay
    void changeGovernment(Ent country, Id government) override {
        if (stale_) rebuild();
        simlab::Country& c = w_.c(country);
        // a change to a monarchy costs a share of the legitimacy, even if the country is one already (DLI: 100 -> 75)
        if (s_->monarchy_penalty && w_.governments.name(government) == "monarchy") { c.legitimacy = (Fx)((int64_t)c.legitimacy * (1000 - s_->monarchy_penalty) / 1000); base(country); }
        if (c.government == government) return;
        Stack& st = stacks_[(size_t)(country - w_.nProv)];
        const size_t levels = st.gov ? st.gov->levels.size() + 1 : 0;
        std::vector<Sym> extra(st.reforms.begin() + (std::ptrdiff_t)std::min(levels, st.reforms.size()), st.reforms.end());
        st.gov = s_->defs.governments.get(s_->syms.find(w_.governments.name(government)));
        st.reforms.assign(st.gov ? st.gov->levels.size() + 1 : 1, 0);
        if (st.gov) st.reforms[0] = st.gov->basic_reform;
        st.reforms.insert(st.reforms.end(), extra.begin(), extra.end());
        c.government = government;
        set_reforms(*s_, w_, country, st.reforms);
        ++w_.epoch;
        base(country);
    }
    void setOverlord(Ent subject, Ent lord, Id type) override {
        if (stale_) rebuild();
        simlab::Country& c = w_.c(subject);
        if (c.overlord != NONE && c.overlord != lord) { auto& v = w_.c(c.overlord).subjects; v.erase(std::remove(v.begin(), v.end(), subject), v.end()); }
        if (lord != NONE && c.overlord != lord) { auto& v = w_.c(lord).subjects; v.insert(std::lower_bound(v.begin(), v.end(), subject), subject); }     // country order
        c.overlord = lord;
        c.subjectType = lord == NONE ? NONE : type;
        ++w_.epoch;
        base(subject);
    }
    void addInstitution(Ent prov, Id institution, Fx amount) override {
        Fx& v = w_.p(prov).institutions[(size_t)institution];
        v = (Fx)std::clamp<int64_t>((int64_t)v + amount, 0, 100000);      // countries embrace on a day tick: never while paused
        ++w_.epoch;
    }
    void addFactionInfluence(Ent country, Id faction, Fx amount) override {
        Fx& v = w_.c(country).factionInfluence[(size_t)faction];
        v = (Fx)std::clamp<int64_t>((int64_t)v + amount, 0, 100000);
    }
    void setBuilding(Ent prov, Id building, bool has) override { w_.p(prov).buildings[(size_t)building] = has; }     // no effect on a figure in use (recon C 6)
    void defineRuler(Ent country, int adm, int dip, int mil) override {
        if (stale_) rebuild();
        simlab::Ruler& r = w_.c(country).ruler;
        w_.c(country).armyTradition = 0;                                  // YUA: Modi_MilRecovery is the floor of 0.1 in every POP_Init
        w_.c(country).legitimacy = 50000;                                 // YUA: 39.9 before; its autonomy in POP_Init fits 50
        r = simlab::Ruler{}; r.adm = adm; r.dip = dip; r.mil = mil;
        ++w_.epoch;
        base(country);
    }
    void addTradeModifier(Ent, Ent, Fx, Id) override {}                   // node power only, no reader in the sim (recon C 6)

    // from the outside: also what the game adds up only now and then
    void recompute() override {
        for (Ent e = w_.nProv; e < w_.entities(); ++e) projection_[(size_t)(e - w_.nProv)] = w_.c(e).powerProjection;
        std::fill(over_.begin(), over_.end(), 0);
        counted_.clear();
        rebuild();
        settleAll();
        for (Ent e = w_.nProv; e < w_.entities(); ++e) if (const int64_t v = overextension(e, w_.c(e))) { over_[(size_t)(e - w_.nProv)] = v; base(e); }
    }
    void rebuild() {
        stale_ = false;
        for (auto& v : sums_) std::fill(v.begin(), v.end(), 0);
        std::fill(sumManpower_.begin(), sumManpower_.end(), 0); std::fill(manpowerOf_.begin(), manpowerOf_.end(), 0);
        for (auto& v : slots_) v.clear();
        for (Ent e = w_.nProv; e < w_.entities(); ++e) base(e);
        for (Ent e = 1; e < w_.nProv; ++e) base(e);
        for (Ent e = 1; e < w_.entities(); ++e) for (Id m : mods_[(size_t)e]) event(e, m, 1);
        for (auto& [tag, list] : s_->inputs.modifiers) if (Ent e = w_.tag(tag); e != NONE)
            for (auto& [key, v] : list) if (auto it = slotOf_.find(key); it != slotOf_.end()) sums_[(size_t)it->second][(size_t)e] += v;
    }

private:
    struct Handle { Fig fig; int32_t arg; bool constant; };
    struct Part { int slot; Fx value; };
    using Parts = std::vector<Part>;
    struct Stack { const Government* gov = nullptr; std::vector<Sym> reforms; };      // [0] basic reform, then one per level (0 = none), then others

    // ------------------------------------------------------------------------------------------------ sums
    int64_t sum(int slot, Ent e) const { return sums_[(size_t)slot][(size_t)e]; }

    int slot(std::string_view key) {
        auto [it, fresh] = slotOf_.try_emplace(std::string(key), (int)sums_.size());
        if (fresh) {
            sums_.emplace_back(n_, 0);
            bodies_.clear(); parts_.clear(); known_.clear();              // values per block have to be read again,
            stale_ = true;                                                // the sums before their next use: binding many keys costs one pass
        }
        return it->second;
    }
    // the values of a block for the keys somebody asked for; a key given twice counts twice
    const Parts& parts(const Block* b) {
        auto [it, fresh] = bodies_.try_emplace(b);
        if (fresh) for (const Node& n : *b) if (n.has_key && !n.block) if (auto s = slotOf_.find(std::string(n.key)); s != slotOf_.end()) if (Fx v = fixed(n.val)) it->second.push_back({s->second, v});
        return it->second;
    }
    const Block* body(Id mod) {
        const Sym y = s_->syms.find(sym_.modifiers.name(mod));
        const Block* b = y > 0 ? s_->defs.event_modifiers.get(y) : nullptr;
        return b || y <= 0 ? b : s_->defs.static_modifiers.get(y);
    }
    void change(Ent e, const Parts& p, Fx scale, int sign) {
        bool men = false;
        for (const Part& x : p) {
            sums_[(size_t)x.slot][(size_t)e] += (Fx)(sign * trunc3(x.value, scale));
            men |= x.slot == lm_ || x.slot == lmm_;
        }
        if (men && w_.isProvince(e)) manpower(e);
    }
    void event(Ent e, Id mod, int sign) {
        if ((size_t)mod >= known_.size()) { known_.resize((size_t)sym_.modifiers.size(), 0); parts_.resize(known_.size()); }
        if (!known_[(size_t)mod]) { known_[(size_t)mod] = 1; if (const Block* b = body(mod)) parts_[(size_t)mod] = parts(b); }
        if (!parts_[(size_t)mod].empty()) change(e, parts_[(size_t)mod], 1000, sign);
    }

    // base sources of an entity: take the old ones out, put the current ones in
    struct Source { const Block* block; Fx scale; };
    void base(Ent e) {
        auto& old = slots_[(size_t)e];
        for (const Source& x : old) change(e, parts(x.block), x.scale, -1);
        old.clear();
        auto put = [&](const Block* b, int64_t scale = 1000) { if (b && *b && scale) old.push_back({b, (Fx)scale}); };
        auto fixedMod = [&](const char* name, int64_t scale = 1000) { put(s_->defs.static_modifiers.get(s_->syms.find(name)), scale); };
        if (w_.isProvince(e)) provinceSources(e, w_.p(e), put, fixedMod); else countrySources(e, w_.c(e), put, fixedMod);
        for (const Source& x : old) change(e, parts(x.block), x.scale, 1);
        if (w_.isProvince(e)) { manpower(e); syncAutonomy(e); }
    }

    // recon C section 2; the scale is cut to three decimals before it is applied
    // modifiers bound to a place: a siege by the rebels of the history, built great projects. What they give to the country counts for the owner
    struct Site { const Block* block; bool local, country; };
    std::map<Ent, std::vector<Site>> sited_;
    std::vector<std::unique_ptr<std::array<Block, 3>>> keep_;
    std::map<const void*, std::unique_ptr<Block>> kept_;
    const Block* keep(const void* id, Block b) { auto& k = kept_[id]; if (!k) k = std::make_unique<Block>(b); return k.get(); }
    void site(Ent p, const Block* b, bool local, bool country) { if (b && *b) sited_[p].push_back({b, local, country}); }
    // the first eight of the list that exist and may be lucky; the next one follows when one disappears (save: ETH after the end of MNG)
    void chooseLucky() {
        std::vector<Ent> now;
        for (Sym t : s_->defs.lucky.names) if (Ent e = w_.tag(s_->str(t)); e != NONE && now.size() < 8 && !w_.c(e).owned.empty())
            if (const Country* c = s_->countries.get(t); c && decide(*s_, *s_->defs.lucky.get(t), *c) != 0) now.push_back(e);
        std::vector<Ent> changed;
        std::sort(now.begin(), now.end());
        std::set_symmetric_difference(now.begin(), now.end(), lucky_.begin(), lucky_.end(), std::back_inserter(changed));
        lucky_ = std::move(now);
        if (!stale_) for (Ent e : changed) base(e);
    }
    std::vector<Ent> lucky_;                                              // ascending
    template <class Put, class Fixed> void countrySources(Ent e, const simlab::Country& c, Put put, Fixed fixedMod) {
        const Defs& D = s_->defs;
        if (c.special || c.government == NONE) return;
        fixedMod("base_values");
        fixedMod("stability", c.stability);
        if (c.stability < 0) fixedMod("negative_stability", c.stability);
        fixedMod("corruption", c.corruption / 100);
        fixedMod("war_exhaustion", c.warExhaustion);
        fixedMod("prestige", c.prestige / 100);
        fixedMod("absolutism", c.absolutism / 100);
        fixedMod("army_tradition", c.armyTradition / 100);
        fixedMod("navy_tradition", c.navyTradition / 100);
        fixedMod("power_projection", projection_[(size_t)(e - w_.nProv)] / 100);
        fixedMod("innovativeness", c.innovativeness / 100);
        fixedMod("maintained_forts", forts(c));
        fixedMod("over_extension", over_[(size_t)(e - w_.nProv)]);
        // a horde with an elected leader (Pol_Leadership2: republic = yes) has both: autonomy of 18 provinces 0.25 / 1.5 lower
        if (c.nomad) fixedMod("horde_unity", c.hordeUnity / 100 - 500);
        if (hasAttribute(c, republic_)) fixedMod("republican_tradition", c.republicanTradition / 100);
        else if (c.nomad) {}
        else if (hasAttribute(c, devotion_)) fixedMod("devotion", c.devotion / 100 - 500);
        else if (hasAttribute(c, legit_)) fixedMod("legitimacy", rightToRule(c) / 100 - 500);
        if (w_.emperor == e) { fixedMod("emperor"); fixedMod("states_in_hre", hreStates() * 1000); }
        if (w_.celestialEmperor == e) {                                              // full strength at 0 and at 100 mandate, none at 50 (YUA at 10: 0.8)
            fixedMod("meritocracy", c.meritocracy / 100);
            if (c.meritocracy < 50000) fixedMod("low_meritocracy", (50000 - c.meritocracy) / 50);
            if (c.mandate < 50000) fixedMod("negative_mandate", (50000 - c.mandate) / 50);
            else fixedMod("positive_mandate", (c.mandate - 50000) / 50);
        }
        if (std::binary_search(lucky_.begin(), lucky_.end(), e)) fixedMod("luck");
        if (const Country& h = s_->countries.data[(size_t)(e - w_.nProv)]; h.in_league) {                 // the Hanse: 5 members, +0.15 trade power for FRL
            fixedMod("in_trade_league");
            if (h.league) fixedMod("scaled_trade_league_leader", h.league * 1000);
        }
        for (const auto& [type, skill] : s_->countries.data[(size_t)(e - w_.nProv)].hired) if (const Block* b = D.advisors.get(type)) {        // two of MAM: FC_NO_influence 0.1
            put(b);
            for (const Node& n : *b) if (n.key == "skill_scaled_modifier" && n.block) put(keep(&n, b->of(n).sub("modifier")), skill * 1000);
        }
        for (auto& [p, list] : sited_) if (w_.p(p).owner == e) for (const Site& x : list) if (x.country) put(x.block);
        if (c.overlord != NONE && c.subjectType != NONE) if (const auto* v = D.subject_modifiers.get(s_->syms.find(w_.subjectTypes.name(c.subjectType))))
            for (const SubjectModifier& m : *v) if (const Country* h = s_->countries.get(s_->syms.find(c.tag)); !m.trigger || (h && decide(*s_, m.trigger, *h) == 1)) put(D.static_modifiers.get(m.modifier));
        // half the trade range for the daimyos of a shogunate: 24 vassals of AKG have it, those of JAP and KKM do not (seen in the running game)
        if (c.overlord != NONE && c.subjectType == daimyo_) {
            const auto& r = stacks_[(size_t)(c.overlord - w_.nProv)].reforms;
            if (std::find(r.begin(), r.end(), shogunate_) != r.end()) fixedMod("daimyo_nation");
        }
        // recon C knew the 19 countries but not the source: Modi_ResourceSizeIneffic is 0.1 in them
        if (hasAttribute(c, city_) && c.capital != NONE && w_.p(c.capital).hre) fixedMod("free_city_in_hre");
        const std::array<int, 3> tech = {c.admTech, c.dipTech, c.milTech};
        for (size_t k = 0; k < 3; ++k) if (ahead(tech[k], k)) put(&D.ahead_of_time[k]);
        for (Sym r : stacks_[(size_t)(e - w_.nProv)].reforms) if (r && r != noEffect_) put(inner(D.reforms, r, "modifiers"));
        for (const Block* b : triggered_[(size_t)(e - w_.nProv)]) put(b);
        put(D.ranks.get(s_->syms.find(std::to_string(c.rank))));
        for (const simlab::Idea& g : c.ideas) {
            const Sym y = s_->syms.find(w_.ideaGroups.name(g.group));
            const auto& list = w_.ideasOfGroup[(size_t)g.group];
            put(innerGroup(y, "start"));
            for (int32_t i = 0; i < g.count && i < (int32_t)list.size(); ++i) put(D.ideas.get(s_->syms.find(w_.ideas.name(list[(size_t)i]))));
            if (!list.empty() && g.count >= (int32_t)list.size()) put(innerGroup(y, "bonus"));
        }
        if (c.religion != NONE) put(inner(D.religion_body, s_->syms.find(w_.religions.name(c.religion)), "country"));
        if (c.secondaryReligion != NONE) put(inner(D.religion_body, s_->syms.find(w_.religions.name(c.secondaryReligion)), "country_as_secondary"));
        for (size_t i = 0; i < c.embraced.size(); ++i) if (c.embraced[i]) put(inner(D.institutions, s_->syms.find(w_.institutions.name((Id)i)), "bonus"));
        if (c.topFaction != NONE) put(inner(D.factions, s_->syms.find(w_.factions.name(c.topFaction)), "modifier"));
        for (Id p : c.ruler.personalities) put(D.personalities.get(s_->syms.find(w_.personalities.name(p))));
    }
    // development without a core of the owner, 0.5 % a point (ORI 65: 0.325; a tenth less with overextension_impact_modifier: DXI 37: 0.166)
    int64_t overextension(Ent e, const simlab::Country& c) const {
        int64_t dev = 0;
        for (Ent p : c.owned) if (const simlab::Province& q = w_.p(p); std::find(q.cores.begin(), q.cores.end(), e) == q.cores.end()) dev += q.baseTax + q.baseProduction + q.baseManpower;
        return dev * s_->overextension / 1000 * std::max<int64_t>(0, 1000 + sum(oe_, e)) / 100000;
    }
    int oe_ = 0;
    std::vector<Fx> projection_;                                          // as last added up: with new provinces only (YUA), not with every effect (MGH, MDO, MYA, KHM keep a point)
    std::vector<int64_t> over_;                                           // as the click began: the script shrinks the provinces, the penalty stays (ORI, MPH after 6 iterations)
    // full strength at a fort per 30 development (ETH 1 of 58, PEG 3 of 116, MAM 4 of 514: the army tradition of the first day)
    int64_t forts(const simlab::Country& c) const {
        int64_t n = 0, dev = 0;
        for (Ent p : c.owned) {
            const simlab::Province& q = w_.p(p);
            for (Id b : forts_) if (q.buildings[(size_t)b]) { ++n; break; }
            dev += q.baseTax + q.baseProduction + q.baseManpower;
        }
        return dev > 0 ? std::min<int64_t>(1000, n * s_->fort_per_dev * 1000 / dev) : 0;
    }
    std::vector<Id> forts_;
    // the junior of a personal union has the legitimacy of its lord's ruler (CHU under a khan, TLE under Fez)
    bool inUnion(const simlab::Country& c) const {
        if (c.overlord == NONE || c.subjectType == NONE) return false;
        const char* u = s_->defs.subject_types.get(s_->syms.find(w_.subjectTypes.name(c.subjectType)));
        return u && *u;
    }
    Fx rightToRule(const simlab::Country& c) const {
        const simlab::Country* k = &c;
        for (int n = 0; n < 8 && inUnion(*k); ++n) k = &w_.c(k->overlord);
        return k == &c ? c.legitimacy : k->nomad ? k->hordeUnity : hasAttribute(*k, legit_) ? k->legitimacy : c.legitimacy;
    }
    template <class Put, class Fixed> void provinceSources(Ent prov, const simlab::Province& p, Put put, Fixed fixedMod) {
        if (p.kind != simlab::Kind::Land && p.kind != simlab::Kind::Wasteland) return;
        for (Id c : p.climates) put(s_->defs.static_modifiers.get(s_->syms.find(w_.climates.name(c))));
        if (p.owner == NONE) return;
        const simlab::Country& o = w_.c(p.owner);
        if (p.isCity) fixedMod("city");
        if (auto it = sited_.find(prov); it != sited_.end()) for (const Site& x : it->second) if (x.local) put(x.block);
        fixedMod("nationalism", p.nationalism);
        if (p.controller != p.owner) fixedMod("occupied");
        else if (o.defending && p.culture != NONE && o.culture != NONE && w_.groupOfCulture[(size_t)p.culture] == w_.groupOfCulture[(size_t)o.culture]
                 && std::find(p.cores.begin(), p.cores.end(), p.owner) != p.cores.end()) fixedMod("national_defense");
        if (std::find(p.cores.begin(), p.cores.end(), p.owner) == p.cores.end()) fixedMod(p.state ? "non_core" : "territory_non_core");
        else if (!p.state || std::find(p.territorialCores.begin(), p.territorialCores.end(), p.owner) != p.territorialCores.end()) fixedMod("territory_core");
        // the occupier's view of the culture counts: Poitevin provinces of FRA held by GUY have no penalty, a Brabantian one of BRB held by FLA has one
        const simlab::Country& by = p.controller == NONE || w_.c(p.controller).special ? o : w_.c(p.controller);
        if (p.culture != NONE && !w_.accepts(by, p.culture)) fixedMod(w_.sameCultureGroup(by, p.culture) ? "same_culture_group" : "non_accepted_culture");
    }
    // the static modifier local_autonomy counts with the autonomy that counts, as of the last change of one of the province's modifiers. An effect on the
    // autonomy does not touch it: "add_local_autonomy = -100" and then "modifier:local_autonomy" still has the old one in it (POP_StartUp.001).
    // Only this source is exchanged
    void syncAutonomy(Ent e) {
        if (!w_.isProvince(e) || w_.p(e).owner == NONE || !autonomyBlock_) return;
        auto& v = slots_[(size_t)e];
        const Block* b = autonomyBlock_;
        auto it = std::find_if(v.begin(), v.end(), [&](const Source& x) { return x.block == b; });
        const Fx before = it == v.end() ? 0 : it->scale, now = counted(e) / 100;
        if (before == now) return;
        if (before) change(e, parts(b), before, -1);
        if (now) change(e, parts(b), now, 1);
        if (it == v.end()) v.push_back({b, now});
        else if (now) it->scale = now;
        else { *it = v.back(); v.pop_back(); }
    }
    const Block* autonomyBlock_ = nullptr;

    // ------------------------------------------------------------------------------------------------ derived
    // max_manpower = sum of local_manpower of the owned provinces, at least 1; a province somebody else holds gives nothing (697 of 698 in
    // POP_Init to the last digit). The two country modifiers are 0 for every country today.
    void manpower(Ent p) {
        const simlab::Province& q = w_.p(p);
        const int64_t now = q.controller == q.owner ? std::max<int64_t>(0, sum(lm_, p) * std::max<int64_t>(0, 1000 + sum(lmm_, p)) / 1000) : 0;
        int64_t& v = manpowerOf_[(size_t)p];
        if (q.owner != NONE) sumManpower_[(size_t)(q.owner - w_.nProv)] += now - v;
        v = now;
    }
    Fx maxManpower(Ent c) const {
        const int64_t v = (sumManpower_[(size_t)(c - w_.nProv)] + sum(gm_, c)) * std::max<int64_t>(0, 1000 + sum(gmm_, c)) / 1000;
        return (Fx)std::clamp<int64_t>(v, 1000, simlab::FX_MAX);
    }
    Fx forcelimit(Ent c, int flat, int percent) const { return (Fx)std::max<int64_t>(0, sum(flat, c) * std::max<int64_t>(0, 1000 + sum(percent, c)) / 1000); }
    Fx development(const simlab::Country& c) const {
        int64_t t = 0;
        for (Ent p : c.owned) { const simlab::Province& q = w_.p(p); t += (int64_t)q.baseTax + q.baseProduction + q.baseManpower; }
        return (Fx)std::min<int64_t>(t, simlab::FX_MAX);
    }
    // A country gets a ship only if one of that type is enabled by its diplomatic technology and open to its technology group:
    // transports from 14 on, so none for Africa and the steppe (average_autonomy and TN_SectorScore in POP_Init)
    bool builds(Ent e, std::string_view type) {
        const Country& h = s_->countries.data[(size_t)(e - w_.nProv)];
        const Sym y = s_->syms.find(type);
        for (const ShipUnit& u : s_->defs.ships) if (u.type == y && u.dip_tech <= w_.c(e).dipTech && (!u.trigger || decide(*s_, u.trigger, h) != 0)) return true;
        return false;
    }
    // min_local_autonomy does not change the autonomy of a province, it is what everything that asks for the autonomy gets at least
    // (a save has 0 where the same province says 50 to the script)
    // What counts is written down when the autonomy is set and stays when the minimum moves later (YUA_Sim leaves: 49.5, not 50).
    void settle(Ent p) { if (!counted_.empty()) counted_[(size_t)p] = reported(p); }
    void settleAll() { counted_.assign((size_t)w_.nProv, 0); for (Ent p = 1; p < w_.nProv; ++p) { counted_[(size_t)p] = reported(p); syncAutonomy(p); } }
    Fx counted(Ent p) const { return counted_.empty() ? reported(p) : counted_[(size_t)p]; }          // empty while the game loads
    std::vector<Fx> counted_;
    Fx reported(Ent p) const { return (Fx)std::max<int64_t>(w_.p(p).localAutonomy, std::clamp<int64_t>(sum(min_, p), 0, 100000)); }
    // The country's cached average (719 of 720 countries of a save). The game computes it when it
    // starts and when a country gets a unit, nothing else does while it is paused
    void refresh(simlab::Country& c) {
        int64_t t = 0;
        for (Ent p : c.owned) t += counted(p);
        if (!c.owned.empty()) c.averageAutonomy = (Fx)(t / (int64_t)c.owned.size());
        c.totalDevelopment = development(c);
    }
    static void develop(Ent, Fx& v, Fx amount) { v = (Fx)std::clamp<int64_t>((int64_t)v + amount / 1000 * 1000, 0, 999000); }      // whole steps

    void moveCapital(Ent country) {                                       // rule unknown (recon B 4); the sim only does it to countries that vanish
        const auto& o = w_.c(country).owned;
        Ent best = o.front(); int64_t dev = -1;
        for (Ent p : o) { const auto& q = w_.p(p); int64_t d = (int64_t)q.baseTax + q.baseProduction + q.baseManpower; if (d > dev) { dev = d; best = p; } }
        setCapital(country, best);
    }
    bool ahead(int level, size_t k) const {
        const auto& y = s_->defs.tech_years[k];
        return level >= 0 && (size_t)level < y.size() && y[(size_t)level] > w_.startDate / 10000;
    }
    // members of the empire: countries whose capital lies in it, free cities not counted (118 for BOH in POP_Init)
    int64_t hreStates() {
        int64_t n = 0;
        for (auto& c : w_.country) n += !c.owned.empty() && c.capital != NONE && w_.p(c.capital).hre && w_.p(c.capital).owner == w_.tag(c.tag) && !hasAttribute(c, city_);
        return n;
    }

    // ------------------------------------------------------------------------------------------------ setup
    static bool hasAttribute(const simlab::Country& c, Id a) { return a != NONE && std::binary_search(c.attributes.begin(), c.attributes.end(), a); }
    template <class T> const Block* inner(const T& table, Sym name, const char* key) {
        auto [it, fresh] = inner_.try_emplace({&table, name, key});
        if (fresh) if (const Block* b = name > 0 ? table.get(name) : nullptr) if (Block x = b->sub(key)) it->second = std::make_unique<Block>(x);
        return it->second.get();
    }
    const Block* innerGroup(Sym name, const char* key) {
        auto [it, fresh] = inner_.try_emplace({&s_->defs.idea_groups, name, key});
        if (fresh) if (const IdeaGroup* g = name > 0 ? s_->defs.idea_groups.get(name) : nullptr) if (Block x = g->body.sub(key)) it->second = std::make_unique<Block>(x);
        return it->second.get();
    }
    void stacks() {
        legit_ = w_.reformAttributes.find("monarchy"); republic_ = w_.reformAttributes.find("republic"); devotion_ = w_.reformAttributes.find("has_devotion"); city_ = w_.reformAttributes.find("free_city");
        for (auto& c : s_->countries.data) {
            Stack st; st.gov = c.government ? s_->defs.governments.get(c.government) : nullptr;
            st.reforms = c.reform_stack;
            stacks_.push_back(std::move(st));
        }
    }
    // The faction whose modifier counts is chosen once: the largest FC_x_influence of ideas and reforms; ties go to the earlier one of
    // BU NO CL BG TR (recon C 3.4, checked with the top_faction of a save)
    void chooseFactions() {
        const char* order[] = {"FC_BU", "FC_NO", "FC_CL", "FC_BG", "FC_TR"};
        std::array<int, 5> sl{};
        for (size_t k = 0; k < 5; ++k) sl[k] = slot(std::string(order[k]) + "_influence");
        const Inputs& in = s_->inputs;
        for (Ent e = w_.nProv; e < w_.entities(); ++e) {
            simlab::Country& c = w_.c(e);
            c.topFaction = NONE;
            if (c.special || c.government == NONE) continue;
            if (auto it = in.top_faction.find(c.tag); it != in.top_faction.end()) { c.topFaction = w_.factions.find(it->second); continue; }
            if (w_.celestialEmperor == e) continue;                          // YUA is the one country of 720 without a top_faction in the save
            base(e);
            int best = -1; int64_t v = 0;
            for (size_t k = 0; k < 5; ++k) if (w_.factions.find(order[k]) != NONE && (best < 0 || sum(sl[k], e) > v)) { best = (int)k; v = sum(sl[k], e); }
            if (best >= 0) c.topFaction = w_.factions.find(order[best]);
        }
    }

    // A second look at the reforms of the history, now that absolutism has its value: Pol_Structure5 (needs 60 or the key Pol_Structure 4) and most
    // Pol_Centralisation are gone before the first script runs. Not visible in a figure, but in the keys Pol_* that the script writes when it adds
    // them again (BYZ, MOE, AAC ... in nine versions of POP_Init). The start steps above still have them: max_absolutism of 130 countries.
    void lateReforms() {
        for (Ent e = w_.nProv + 4; e < w_.entities(); ++e) {
            if (w_.c(e).owned.empty()) continue;
            Country now = s_->countries.data[(size_t)(e - w_.nProv)];
            Stack& st = stacks_[(size_t)(e - w_.nProv)];
            now.absolutism = w_.c(e).absolutism;
            bool lost = false;
            for (size_t k = 1; k < st.reforms.size(); ++k) if (const Block* b = st.reforms[k] ? s_->defs.reforms.get(st.reforms[k]) : nullptr)
                if (Block t = b->sub("trigger"); t && decide(*s_, t, now, true) == 0) { std::erase(now.reform_stack, st.reforms[k]); st.reforms[k] = 0; lost = true; }
            if (lost) set_reforms(*s_, w_, e, st.reforms);
        }
        ++w_.epoch;
    }

    // The game runs two monthly steps while it starts, before any script: v += gain / 12 - v * decay / 12 with the modifiers of the history.
    // Tradition begins at 5 + 2 * skill of the history's ruler (MIL, DIP; 3 without a ruler; the lord's in a personal union: 12 of 14), a quarter more in war (all 60),
    // prestige with 10 less for a subject.
    // Found in a day-0 save; Modi_MilRecovery of POP_Init needs the army's value.
    void startTicks() {
        struct T { Fx simlab::Country::* v; int gain, decay; };
        const T all[] = {{&simlab::Country::armyTradition, slot("army_tradition"), slot("army_tradition_decay")},
                         {&simlab::Country::navyTradition, slot("navy_tradition"), slot("navy_tradition_decay")},
                         {&simlab::Country::prestige, slot("prestige"), slot("prestige_decay")}};
        const T own[] = {{&simlab::Country::legitimacy, slot("legitimacy"), legit_}, {&simlab::Country::hordeUnity, slot("horde_unity"), w_.reformAttributes.find("nomad")},
                         {&simlab::Country::devotion, slot("devotion"), devotion_}};
        const int weary = slot("war_exhaustion"), maxAbs = slot("max_absolutism"), gainAbs = slot("yearly_absolutism");
        std::array<int, 3> top{};
        for (auto& c : w_.country) { top[0] = std::max(top[0], c.admTech); top[1] = std::max(top[1], c.dipTech); top[2] = std::max(top[2], c.milTech); }
        for (Ent e = w_.nProv + 4; e < w_.entities(); ++e) {
            simlab::Country& c = w_.c(e);
            if (c.owned.empty() || c.government == NONE) continue;
            const Country& h = s_->countries.data[(size_t)(e - w_.nProv)];
            const simlab::Country& r = inUnion(c) ? w_.c(c.overlord) : c;
            const Country& hr = s_->countries.data[(size_t)(&r - w_.country.data())];
            // a regency has got its rolled ruler by then (18 countries in Modi_MilRecovery), a country without any ruler counts as 3 (JOL, SNJ, MJE)
            const bool regency = hr.monarch.get("regent") == "yes";
            auto skill = [&](const char* k, int rolled) { int v = 3; if (auto t = hr.monarch.get(k); !t.empty()) whole(t, v); return regency ? rolled : v; };
            const int war = c.atWar ? 1250 : 1000;
            c.armyTradition += (5 + 2 * skill("mil", r.ruler.mil)) * war;
            c.navyTradition += (5 + 2 * skill("dip", r.ruler.dip)) * war;
            if (std::none_of(c.owned.begin(), c.owned.end(), [&](Ent p) { return w_.p(p).hasPort; })) c.navyTradition = 0;
            if (c.overlord != NONE) c.prestige -= 10000;
            // technology added by the history that nobody exceeds counts as reached first (JAP, UTS: 9 innovativeness)
            for (size_t k = 0; k < 3; ++k) if (h.techs[k] > 0 && std::array{c.admTech, c.dipTech, c.milTech}[k] == top[k]) c.innovativeness += s_->first_tech;
        }
        for (auto& m : w_.initMods) mods_[(size_t)m.ent].push_back(m.mod.mod);       // the history's modifiers count already,
        std::vector<std::vector<uint8_t>> embraced;                                  // the bonus of institutions does not yet (Legalism's 20 absolutism)
        for (auto& c : w_.country) { embraced.push_back(c.embraced); std::fill(c.embraced.begin(), c.embraced.end(), (uint8_t)0); }
        recompute();
        for (Ent e = w_.nProv + 4; e < w_.entities(); ++e) { Fx& a = w_.c(e).absolutism; a = (Fx)std::min<int64_t>(a, std::max<int64_t>(0, sum(maxAbs, e))); }
        for (size_t i = 0; i < embraced.size(); ++i) w_.country[i].embraced = std::move(embraced[i]);
        recompute();
        const Block* rest = s_->defs.static_modifiers.get(s_->syms.find("peace"));
        const Fx peace = rest ? fixed(rest->get("war_exhaustion", "0")) : 0;
        for (int month = 0; month < 2; ++month) {
            for (Ent e = w_.nProv + 4; e < w_.entities(); ++e) {
                simlab::Country& c = w_.c(e);
                if (c.owned.empty() || c.government == NONE) continue;
                for (const T& x : all) { Fx& v = c.*(x.v); v = (Fx)(v + sum(x.gain, e) / 12 - (int64_t)v * sum(x.decay, e) / 12000); }
                // legitimacy and its like: 100 -> 99.8 or so, which costs 0.001 of global_autonomy; republican tradition stays (save)
                for (const T& x : own) if (hasAttribute(c, x.decay) && (c.nomad == (x.v == &simlab::Country::hordeUnity)))
                    c.*(x.v) = (Fx)std::clamp<int64_t>(c.*(x.v) + sum(x.gain, e) / 12, 0, 100000);
                if (ahead(c.admTech, 0) || ahead(c.dipTech, 1) || ahead(c.milTech, 2)) c.innovativeness = std::min(100000, c.innovativeness + s_->ahead_bonus);
                // a month's modifiers in full, -0.1 of them in peace: 10 -> 9.8, 4 -> 3.96 in war with -0.02 (save), Modi_Birth of POP_Init
                c.warExhaustion = (Fx)std::clamp<int64_t>((int64_t)c.warExhaustion + sum(weary, e) + (c.atWar ? 0 : peace), 0, 20000);
                c.absolutism = (Fx)std::clamp<int64_t>(c.absolutism + sum(gainAbs, e) / 12, 0, std::clamp<int64_t>(sum(maxAbs, e), 0, 100000));
            }
            recompute();
        }
        for (Ent e = w_.nProv + 4; e < w_.entities(); ++e) {                          // seen in a save or in POP_Init, no rule known
            simlab::Country& c = w_.c(e);
            if (auto it = s_->inputs.legitimacy.find(c.tag); it != s_->inputs.legitimacy.end()) c.legitimacy = it->second;
            if (auto it = s_->inputs.absolutism.find(c.tag); it != s_->inputs.absolutism.end()) c.absolutism = it->second;
        }
        for (auto& v : mods_) v.clear();                                  // the engine adds them again
        stale_ = true;
    }

    struct InnerKey {
        const void* table; Sym name; std::string_view key;
        bool operator<(const InnerKey& o) const { return std::tie(table, name, key) < std::tie(o.table, o.name, o.key); }
    };

    simlab::World& w_; simlab::Symbols& sym_; std::shared_ptr<Start> s_; 
    size_t n_;
    std::vector<std::vector<Fx>> sums_;                                   // [slot][entity]
    std::unordered_map<std::string, int> slotOf_, bound_;
    std::vector<Handle> handles_;
    std::vector<std::vector<Id>> mods_;                                   // event modifiers per entity, any order
    std::vector<std::vector<Source>> slots_;                              // base sources per entity
    std::unordered_map<const Block*, Parts> bodies_;
    std::vector<Parts> parts_; std::vector<char> known_;                  // by modifier id
    std::map<InnerKey, std::unique_ptr<Block>> inner_;
    std::vector<int64_t> manpowerOf_, sumManpower_;
    std::vector<Stack> stacks_;
    std::vector<std::vector<const Block*>> triggered_;                    // by country
    Sym noEffect_ = 0, shogunate_ = 0;
    Id daimyo_ = NONE;
    Id legit_ = NONE, republic_ = NONE, devotion_ = NONE, city_ = NONE;
    int lm_ = -1, lmm_ = -1, gm_ = -1, gmm_ = -1, tp_ = -1, tpm_ = -1, gtpm_ = -1, me_ = -1, lf_ = -1, lfm_ = -1, nf_ = -1, nfm_ = -1, yl_ = -1, yc_ = -1, min_ = -1, tr_ = -1, trm_ = -1;
    bool stale_ = false;
};

}  // namespace

std::unique_ptr<simlab::WorldOps> make_ops(simlab::World& w, simlab::Symbols& sym, simlab::Diags& diags) {
    if (!w.loader) throw simlab::Fatal("makeWorldOps needs a World filled by loadStart");
    return std::make_unique<Ops>(w, sym, std::static_pointer_cast<Start>(w.loader), diags);
}

}  // namespace world

namespace simlab {

// Measured in the running game, a new one and a save: all 514 distances to inland provinces fit this rule. Raising the development of another port changes
// nothing until a province of the country changes hands. The walk over the land decides between ports of equal development: from the first province of the
// owner's list, neighbours in id order put on a stack, the last one taken first; the first port met keeps its place (27 of 27 ties, 14 countries).
Ent harbourOf(const World& w, Ent prov) {
    if (w.harbourEpoch != w.epoch) {
        w.harbourEpoch = w.epoch;
        w.harbour.resize(static_cast<size_t>(w.nProv), NONE);
        w.harbourMark.resize(static_cast<size_t>(w.nCountry), 0);
        std::vector<uint8_t> seen(static_cast<size_t>(w.nProv), 0);
        std::vector<Ent> todo, piece;
        const auto worth = [&](Ent e) { const Province& p = w.p(e); return int64_t{p.baseTax} + p.baseProduction + p.baseManpower; };
        for (Ent c = w.nProv; c < w.entities(); ++c) {
            const auto& owned = w.c(c).owned;
            uint64_t mark = 14695981039346656037ULL;
            for (const Ent e : owned) for (const Ent x : {e, w.p(e).controller}) mark = (mark ^ static_cast<uint32_t>(x)) * 1099511628211ULL;
            uint64_t& old = w.harbourMark[static_cast<size_t>(c - w.nProv)];
            if (old == mark) continue;
            old = mark;
            for (const Ent first : owned) {
                if (seen[static_cast<size_t>(first)]) continue;
                Ent best = NONE;
                piece.clear();
                todo.assign(1, first);
                seen[static_cast<size_t>(first)] = 1;
                while (!todo.empty()) {
                    const Ent at = todo.back();
                    todo.pop_back();
                    piece.push_back(at);
                    if (w.p(at).hasPort && (best == NONE || worth(at) > worth(best))) best = at;
                    for (const Ent n : w.neighbors[static_cast<size_t>(at)])
                        if (uint8_t& s = seen[static_cast<size_t>(n)]; !s && w.p(n).owner == c && w.p(n).controller == w.p(at).controller) { s = 1; todo.push_back(n); }
                }
                for (const Ent e : piece) w.harbour[static_cast<size_t>(e)] = best;
            }
        }
    }
    return w.harbour[static_cast<size_t>(prov)];
}
std::unique_ptr<WorldOps> makeWorldOps(World& w, Symbols& sym, const Files&, Diags& diags) { return world::make_ops(w, sym, diags); }

}  // namespace simlab
