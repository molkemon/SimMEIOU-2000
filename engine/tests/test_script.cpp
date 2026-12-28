// Small scripts for every rule of the script language the simulation relies on.
#include "support.hpp"

using namespace simlab;
using test::Lab;

namespace {

std::string set(const char* v, const char* x) { return std::string("set_variable = { which = ") + v + " value = " + x + " }\n"; }
std::string op(const char* o, const char* v, const char* x) { return std::string(o) + "_variable = { which = " + v + " value = " + x + " }\n"; }
std::string opv(const char* o, const char* v, const char* x) { return std::string(o) + "_variable = { which = " + v + " which = " + x + " }\n"; }

void numbers() {
    auto lit = [](const char* t) { Fx v = 0; CHECK(fx::parse(t, v)); return v; };
    EQUAL(lit("0.0125"), 12);
    EQUAL(lit("-0.5"), -500);
    EQUAL(lit("1.9999"), 1999);
    EQUAL(lit("7"), 7000);
    EQUAL(lit("-3.25"), -3250);
    EQUAL(lit(".5"), 500);
    Fx v;
    CHECK(!fx::parse("yes", v));
    CHECK(!fx::parse("1x", v));
    EQUAL(fx::str(-500), std::string("-0.5"));
    EQUAL(fx::str(12345), std::string("12.345"));
    EQUAL(fx::str(7000), std::string("7"));
    EQUAL(fx::str(FX_MIN), std::string("-2147483.648"));

    EQUAL(fx::mul(1500000, 1500000), FX_MAX);
    EQUAL(fx::mul(3000000, 3000000), 410065408);
    EQUAL(fx::mul(-1500000, 1500000), FX_MIN);
    EQUAL(fx::mul(-1, 500), 0);
    EQUAL(fx::mul(-3, 500), -1);
    EQUAL(fx::div(1000, 3000), 333);
    EQUAL(fx::div(-1000, 3000), -333);
    EQUAL(fx::div(5000, 0), 5000000);
    EQUAL(fx::div(3000000, 1), FX_MAX);
    EQUAL(fx::add(2000000000, 200000000), FX_MAX);
    EQUAL(fx::sub(-2000000000, 200000000), FX_MIN);
    EQUAL(fx::sqrt(500), 708);
    EQUAL(fx::sqrt(2000), 1415);
    EQUAL(fx::sqrt(100000), 10001);
    EQUAL(fx::sqrt(12345000), 111109);
    EQUAL(fx::sqrt(0), 0);
    EQUAL(fx::sqrt(-5), 0);
}

void arithmetic() {
    Lab l(set("a", "10") + op("multiply", "a", "0.1") + op("divide", "a", "3") + set("b", "2.5") + opv("change", "b", "a") + opv("subtract", "b", "nothing") +
          set("c", "3000") + op("multiply", "c", "3000") + set("d", "5") + opv("divide", "d", "nothing") + "sqrt_variable = { which = b }");
    l.run();
    EQUAL(l.aaa("a"), 333);
    EQUAL(l.aaa("c"), 410065408);
    EQUAL(l.aaa("d"), 5000000);
    EQUAL(l.aaa("b"), fx::sqrt(2833));
    EQUAL(l.m->stats.wrapped, 1u);
    EQUAL(l.m->stats.divZero, 1u);
}

void scopes() {
    Lab l(set("a", "7") + R"(
        FRA = {
            set_variable = { which = a value = 1 }
            capital_scope = {
                set_variable = { which = b which = PREV }          # FRA.b
                PREV = { set_variable = { which = c value = 3 }    # FRA
                         PREV = { set_variable = { which = c value = 4 } } }      # back in province 2
                owner = { change_variable = { which = a value = 1 } }
                ROOT = { set_variable = { which = b value = 9 } }
            }
        }
        6 = { owner = { set_variable = { which = a value = 100 } }             # no owner: skipped
              set_variable = { which = a value = 5 }
              set_variable = { which = a which = owner }                       # no owner: 0
              set_variable = { which = export value = 6 }
              export_to_variable = { which = export value = some_figure who = owner }            # no owner: export keeps its value
              save_event_target_as = here }
        event_target:here = { set_variable = { which = d value = 2 } }
        event_target:never = { ROOT = { set_variable = { which = d value = 1 } } }
        set_variable = { which = c which = ENG }
    )");
    l.run();
    EQUAL(l.get(14, "a"), 2000);
    EQUAL(l.get(14, "c"), 3000);
    EQUAL(l.get(2, "c"), 4000);
    EQUAL(l.aaa("b"), 9000);
    EQUAL(l.get(6, "a"), 0);
    EQUAL(l.get(6, "d"), 2000);
    EQUAL(l.get(6, "export"), 6000);
    EQUAL(l.aaa("d"), 0);
    EQUAL(l.aaa("a"), 7000);
}

void conditions() {
    // each line sets bit n of `a` when its condition holds
    struct C { const char* text; bool expect; };
    const C cs[] = {
        {"always = yes", true}, {"always = no", false}, {"always = foo", false}, {"", true},
        {"check_variable = { which = x value = 5 }", true}, {"check_variable = { which = x value = 5.001 }", false},
        {"is_variable_equal = { which = x value = 5 }", true}, {"is_variable_equal = { which = unset value = 0 }", true},
        {"check_variable = { which = x which = y }", true}, {"check_variable = { which = y which = x }", false},
        {"NOT = { always = no always = no }", true}, {"NOT = { always = yes always = no }", false}, {"NOT = { }", true},
        {"OR = { }", false}, {"AND = { }", true}, {"OR = { always = no check_variable = { which = x value = 1 } }", true},
        {"NOT = { check_variable = { which = x value = 6 } check_variable = { which = x value = 5 } }", false},
        {"NOT = { check_variable = { which = x value = 6 } check_variable = { which = x value = 7 } }", true},
        {"has_global_flag = g", true}, {"has_global_flag = other", false}, {"has_country_flag = f", true}, {"NOT = { has_country_flag = f }", false},
        {"FRA = { capital_scope = { province_id = 2 } }", true}, {"FRA = { capital_scope = { province_id = 1 } }", false},
        {"6 = { owner = { always = yes } }", false}, {"NOT = { 6 = { owner = { always = yes } } }", true},
        {"FRA = { NOT = { capital_scope = { province_id = 1 } } }", true},
        {"FRA = { any_owned_province = { province_id = 5 } }", true}, {"FRA = { any_owned_province = { province_id = 3 } }", false},
        {"FRA = { NOT = { any_owned_province = { province_id = 3 } } }", true}, {"FRA = { all_owned_province = { is_city = yes } }", true},
        {"FRA = { all_owned_province = { province_id = 1 } }", false}, {"any_province = { is_wasteland = yes }", true},
        {"1 = { owned_by = FRA area = north_area has_terrain = hills }", true}, {"1 = { owned_by = FRA area = south_area }", false},
        {"1 = { has_monsoon = mild_monsoon }", false}, {"1 = { NOT = { has_monsoon = mild_monsoon } }", true},
        {"1 = { same_trade_node_as = 4 }", true}, {"1 = { same_trade_node_as = 5 }", false}, {"1 = { province_group = odd_group }", true},
        {"1 = { has_climate = arid }", true}, {"2 = { has_climate = arid }", false}, {"1 = { NOT = { has_climate = temperate } }", true},
        {"FRA = { war_ideas = 4 }", true}, {"FRA = { war_ideas = 5 }", false}, {"ENG = { war_ideas = 1 }", false},
        {"if = { limit = { always = yes } always = no }", false}, {"if = { limit = { always = no } always = no }", true},
        {"if = { limit = { always = no } always = yes } else = { check_variable = { which = x value = 6 } }", false},
        {"tag = AAA", true}, {"tag = FRA", false}, {"exists = FRA", true}, {"exists = no", true}, {"some_figure = 3", true}, {"some_figure = 4", false},
        {"custom_trigger_tooltip = { tooltip = t always = no }", false}, {"calc_true_if = { amount = 2 always = yes }", false},
        {"calc_true_if = { amount = 2 always = yes tag = AAA }", true}, {"both = yes", true}, {"both = no", false}, {"neither = no", true},
        {"OR = { both = yes always = no }", true}, {"OR = { neither = yes always = no }", false}, {"is_at_least = { v = x n = 5 }", true},
    };
    for (const C& c : cs) {
        const std::string pre = set("x", "5") + set("y", "4") + "set_global_flag = g set_country_flag = f\n";
        const std::string trig = "both = { check_variable = { which = x value = 5 } check_variable = { which = y value = 4 } }\n"
                                 "neither = { check_variable = { which = x value = 5 } check_variable = { which = y value = 5 } }\n"
                                 "is_at_least = { check_variable = { which = $v$ value = $n$ } }\n";
        for (const bool inverse : {false, true}) {
            const std::string t = inverse ? "NOT = { AND = { " + std::string(c.text) + " } }" : c.text;
            Lab l(pre + "if = { limit = { " + t + " } set_variable = { which = r value = 1 } } else = { set_variable = { which = r value = 2 } }", "", trig);
            l.ops->figures[{l.ops->names.intern("some_figure"), 16}] = 3000;
            l.run();
            const bool got = l.aaa("r") == 1000;
            if (got != (c.expect != inverse)) { ++test::failures; std::printf("condition %s: %s\n", inverse ? "(inverted)" : "", c.text); }
            for (const auto& u : l.p.unsupported) { ++test::failures; std::printf("unsupported: %s\n", u.what.c_str()); }
        }
    }
}

void chains() {
    const std::string e = R"(
        pick = { if = { limit = { check_variable = { which = x value = 3 } } set_variable = { which = r value = 3 } }
                 else_if = { limit = { check_variable = { which = x value = 2 } } set_variable = { which = r value = 2 } }
                 else = { set_variable = { which = r value = 1 } } }
        tail = { else = { set_variable = { which = r value = 9 } } }
        opt = { [[p] set_variable = { which = r value = $p$ } ] set_variable = { which = q$n$ value = 1 } }
        swap = { set_variable = { which = $a$ value = 1 } set_variable = { which = $b$ value = 2 } }
        outer = { swap = { a = $x$ b = $y$ } }
    )";
    for (const int x : {1, 2, 3, 4}) {
        Lab l(set("x", std::to_string(x).c_str()) + "pick = yes", e);
        l.run();
        EQUAL(l.aaa("r"), std::min(x, 3) * 1000);
    }
    Lab l("if = { limit = { always = no } } tail = yes  opt = { n = 1 } outer = { x = u y = v }", e);
    l.run();
    EQUAL(l.aaa("r"), 9000);
    EQUAL(l.aaa("q1"), 1000);
    EQUAL(l.aaa("u"), 1000);
    EQUAL(l.aaa("v"), 2000);
    Lab l2("opt = { p = 4 n = 2 }", e);
    l2.run();
    EQUAL(l2.aaa("r"), 4000);
    // switch: the first branch that holds, numeric figures count as >=
    Lab s("trigger_switch = { on_trigger = fig 5 = { set_variable = { which = r value = 5 } } 3 = { set_variable = { which = r value = 3 } } 1 = { set_variable = { which = r value = 1 } } }");
    s.ops->figures[{s.ops->names.intern("fig"), 16}] = 4000;
    s.run();
    EQUAL(s.aaa("r"), 3000);
}

void loops() {
    // order of visits: PREV collects 10 * a + id
    auto visits = [](const std::string& loop, Ent root = 16) {
        Lab l(loop);
        l.run(root);
        return l.get(root, "a") / 1000;
    };
    const std::string note = "set_variable = { which = n value = 0 } save_event_target_as = x NUM "
                             "PREV = { multiply_variable = { which = a value = 10 } change_variable = { which = a which = PREV } }";
    std::string num;
    for (int i = 1; i < 10; ++i) num += "if = { limit = { province_id = " + std::to_string(i) + " } set_variable = { which = a value = " + std::to_string(i) + " } } ";
    std::string body = note;
    body.replace(body.find("NUM"), 3, num);
    EQUAL(visits("every_province = { " + body + " }"), 1234567);             // land with pixels, wasteland included
    EQUAL(visits("every_province = { limit = { is_city = yes } " + body + " }"), 12345);
    EQUAL(visits("every_province = { limit = { is_city = yes NOT = { province_id = 3 } } " + body + " }"), 1245);
    EQUAL(visits("odd_group = { " + body + " }"), 513);
    EQUAL(visits("some_region = { limit = { has_terrain = hills is_wasteland = no } " + body + " }"), 3159);
    EQUAL(visits("sea_starts = { " + body + " }"), 8);
    EQUAL(visits("every_owned_province = { " + body + " }", 14), 125);
    {   // from a province: the visited provinces report to PREV = province 1
        Lab l("1 = { set_variable = { which = a value = 0 } every_neighbor_province = { " + body + " } }");
        l.run();
        EQUAL(l.get(1, "a"), 23000);                 // 6 has no owner
        Lab m("1 = { set_variable = { which = a value = 0 } every_trade_node_member_province = { " + body + " } }");
        m.run();
        CHECK(m.get(1, "a") != 0);
    }
    // the limit of an element is tested after the bodies before it ...
    Lab lazy("every_province = { limit = { NOT = { ROOT = { check_variable = { which = n value = 2 } } } } ROOT = { change_variable = { which = n value = 1 } } }");
    lazy.run();
    EQUAL(lazy.aaa("n"), 2000);
    // ... except in trade nodes: all limits first
    Lab pre("1 = { every_trade_node_member_province = { limit = { NOT = { ROOT = { check_variable = { which = n value = 2 } } } } ROOT = { change_variable = { which = n value = 1 } } } }");
    pre.run();
    EQUAL(pre.aaa("n"), 4000);
    Lab co("every_country = { limit = { exists = yes } ROOT = { change_variable = { which = n value = 1 } } }");
    co.run();
    EQUAL(co.aaa("n"), 2000);
    Lab wh("while = { limit = { NOT = { check_variable = { which = n value = 5 } } } change_variable = { which = n value = 1 } }");
    wh.run();
    EQUAL(wh.aaa("n"), 5000);
    Lab wi("while = { limit = { always = yes } change_variable = { which = n value = 0.001 } }");
    wi.run();
    EQUAL(wi.aaa("n"), 100000);
    EQUAL(wi.m->stats.longWhile, 1u);
    // a list that shrinks while it is walked
    Lab ce("every_province = { limit = { owned_by = FRA } cede_province = ENG ROOT = { change_variable = { which = n value = 1 } } } every_province = { limit = { owned_by = ENG } ROOT = { change_variable = { which = m value = 1 } } }");
    ce.run();
    EQUAL(ce.aaa("n"), 3000);
    EQUAL(ce.aaa("m"), 5000);
}

void flagsAndModifiers() {
    Lab l(R"(1 = { set_province_flag = f add_province_modifier = { name = mod duration = -1 } add_province_modifier = { name = mod duration = -1 }
                   add_permanent_province_modifier = { name = perm duration = -1 hidden = yes } add_province_modifier = { name = undefined_modifier duration = -1 }
                   export_to_variable = { which = export value = modifier:mod } set_variable = { which = b which = export }
                   remove_province_modifier = mod remove_province_modifier = nothing
                   export_to_variable = { which = export value = modifier:mod } set_variable = { which = c which = export }
                   if = { limit = { has_province_modifier = perm NOT = { has_province_modifier = mod } has_province_flag = f } set_variable = { which = a value = 1 } }
                   FRA = { PREV = { set_province_flag = Post@PREV } } ENG = { PREV = { if = { limit = { has_province_flag = Post@FRA NOT = { has_province_flag = Post@PREV } has_province_flag = PostFRA } set_variable = { which = d value = 1 } } } }
                   clr_province_flag = f if = { limit = { has_province_flag = f } set_variable = { which = a value = 2 } }
                   add_local_autonomy = 2.5 }
              FRA = { add_country_modifier = { name = mod duration = -1 } })");
    l.run();
    EQUAL(l.get(1, "a"), 1000);
    EQUAL(l.get(1, "b"), 1000);
    EQUAL(l.get(1, "c"), 0);
    EQUAL(l.get(1, "d"), 1000);
    EQUAL(l.m->mods(1).size(), size_t{1});
    EQUAL(static_cast<int>(l.m->mods(1)[0].hidden), 1);
    EQUAL(static_cast<int>(l.m->mods(1)[0].permanent), 1);
    EQUAL(l.m->mods(14).size(), size_t{1});
    EQUAL(l.ops->value(l.ops->names.intern("local_autonomy"), 1), 2500);
}

void eventsAndDice() {
    // FROM of a nested event is the caller's ROOT; PREV and ROOT are the country itself; the option waits for the end
    const std::string ev = R"(
        country_event = { id = t.2 trigger = { NOT = { has_country_flag = no_event } }
            immediate = { set_variable = { which = a value = 1 } FROM = { set_variable = { which = b value = 2 } } ROOT = { set_variable = { which = c value = 3 } }
                          PREV = { change_variable = { which = c value = 1 } } }
            option = { name = x set_variable = { which = a value = 50 } } }
        province_event = { id = t.3 immediate = { set_variable = { which = a value = 8 } } }
        country_event = { id = t.4 immediate = { random_list = { 1 = { } 1 = { set_variable = { which = r value = 1 } } } } }
    )";
    Lab l("FRA = { capital_scope = { owner = { country_event = { id = t.2 } } } set_variable = { which = d which = THIS } } FRA = { set_variable = { which = seen which = a } } "
          "1 = { province_event = { id = t.3 } country_event = { id = t.2 } } ENG = { set_country_flag = no_event country_event = { id = t.2 } country_event = { id = t.2 days = 5 } }", "", "", ev);
    l.run();
    EQUAL(l.aaa("b"), 2000);
    EQUAL(l.get(14, "c"), 4000);
    EQUAL(l.get(14, "a"), 1000);
    EQUAL(l.get(1, "a"), 8000);
    EQUAL(l.get(15, "a"), 0);
    EQUAL(l.m->stats.wrongScope, 1u);
    l.m->runDeferred([](const std::string&) { return false; });
    EQUAL(l.get(14, "a"), 50000);
    EQUAL(l.get(15, "a"), 0);

    // dice: a scope starts again from the event's base seed, a loop shares one state
    Lab d(R"(random = { chance = 50 change_variable = { which = a value = 1 } }
             FRA = { random = { chance = 50 change_variable = { which = a value = 1 } } }
             ENG = { random = { chance = 50 change_variable = { which = a value = 1 } } }
             every_province = { random = { chance = 50 change_variable = { which = a value = 1 } } }
             FRA = { random_owned_province = { limit = { NOT = { province_id = 1 } } set_variable = { which = p value = 1 } } }
             random_list = { 1 = { set_variable = { which = l value = 1 } } 3 = { set_variable = { which = l value = 2 } } })");
    for (const uint32_t seed : {1u, 77u, 518039163u}) {
        d.run(16, seed);
        uint32_t s = seed;
        const uint32_t first = fx::draw(s);
        const bool hit = first % 100 < 50;
        EQUAL(d.aaa("a") != 0, hit);
        EQUAL(d.get(14, "a"), d.aaa("a"));
        EQUAL(d.get(15, "a"), d.aaa("a"));
        uint32_t loop = seed;
        for (Ent e = 1; e < 8; ++e) { EQUAL(d.get(e, "a") != 0, fx::draw(loop) % 100 < 50); d.m->setVar(e, d.sym.vars.intern("a"), 0); }
        uint32_t pick = seed;
        const Ent e = fx::draw(pick) % 2 ? 5 : 2;
        EQUAL(d.get(e, "p"), 1000);
        EQUAL(d.get(e == 5 ? 2 : 5, "p"), 0);
        d.m->setVar(e, d.sym.vars.intern("p"), 0);
        EQUAL(d.aaa("l"), fx::draw(s) % 4 < 1 ? 1000 : 2000);
        for (const Ent c : {14, 15, 16}) d.m->setVar(c, d.sym.vars.intern("a"), 0);
    }
}

void failuresAreLoud() {
    auto message = [](const std::string& body, const std::string& effects = "") {
        try { Lab l(body, effects); l.run(); }
        catch (const Fatal& e) { return std::string(e.what()); }
        return std::string();
    };
    CHECK(message("do_a_dance = 5").find("do_a_dance") != std::string::npos);
    CHECK(message("if = { limit = { always = no } do_a_dance = 5 }").empty());                     // never executed
    CHECK(message("if = { limit = { strange_trigger = yes } }").find("strange_trigger") != std::string::npos);
    CHECK(message("set_variable = { which = a value = $p$ }").find("set_variable") != std::string::npos);
    CHECK(message("loop = yes", "loop = { loop = yes }").find("recursive") != std::string::npos);
    CHECK(message("country_event = { id = t.99 }").find("t.99") != std::string::npos);
    CHECK(message("custom_tooltip = x log = \"text\" set_saved_name = { key = a }").empty());
    CHECK(message("set_variable = { which = a value = 1 } } }").empty());                          // surplus brackets are only reported
}

void trace() {
    CompileOptions co;
    co.traceDefs = {"f"};
    RunOptions ro;
    Lab probe("f = yes", "f = { set_variable = { which = a value = 5 } }");
    ro.watch.push_back({16, probe.sym.vars.intern("a")});
    ro.show.push_back({NONE, probe.sym.vars.intern("a")});
    Lab l("f = yes", "f = { set_variable = { which = a value = 5 } }", "", "", co, ro);
    l.run();
    EQUAL(l.trace.size(), size_t{3});
    if (l.trace.size() == 3) {
        EQUAL(l.trace[0], std::string("> f [AAA]  a=0"));
        CHECK(l.trace[1].find("AAA.a: 0 -> 5  [AAA] at common/scripted_effects/e.txt:1 in f") == 0);
        EQUAL(l.trace[2], std::string("< f [AAA]  a=5"));
    }
}

// profiling: the same results, work counted as written and by definition
void work() {
    CompileOptions co;
    co.profile = true;
    const std::string effects = "outer = {\n every_province = { limit = { small = yes } add_one = yes }\n if = { limit = { small = yes } set_variable = { which = c value = 1 } }\n tail = yes\n}\n"
                                "add_one = { change_variable = { which = a value = 1 } add_province_modifier = { name = m duration = -1 } }\n"
                                "tail = { else = { set_variable = { which = d value = 7 } } }\n";
    const std::string body = "outer = yes outer = yes country_event = { id = t.2 }", events = "country_event = {\n\tid = t.2\n\timmediate = { export_to_variable = { which = b value = prestige } }\n}\n";
    Lab plain(body, effects, "small = { NOT = { province_id = 3 } is_city = yes }", events), l(body, effects, "small = { NOT = { province_id = 3 } is_city = yes }", events, co);
    l.m->profile = true;
    plain.run(), l.run();
    for (const char* v : {"a", "b", "c", "d"}) for (Ent e = 1; e < 17; ++e) EQUAL(l.get(e, v), plain.get(e, v));
    EQUAL(l.aaa("d"), 7000);

    const auto id = [&](const char* n) { return static_cast<int32_t>(std::find(l.p.placeNames.begin(), l.p.placeNames.end(), n) - l.p.placeNames.begin()); };
    std::map<std::pair<int32_t, int>, uint64_t> own;
    std::map<int32_t, uint64_t> entered;
    for (size_t i = 0; i < l.m->hits.size(); ++i) {
        const int32_t def = l.p.places[static_cast<size_t>(l.p.sites[i].in)].def;
        if (l.m->work.kinds[i] != Work::None) own[{def, l.m->work.kinds[i]}] += l.m->hits[i];
        own[{def, Work::Modifier}] += l.m->work.changed[i];
        own[{def, Work::Idle}] -= l.m->work.changed[i];
        if (l.p.code[i].op == Op::Nop && l.p.code[i].x == 1) entered[def] += l.m->hits[i];
    }
    std::map<int32_t, const Work::Func*> funcs;
    for (const auto& [place, f] : l.m->work.funcs) funcs[l.p.places[static_cast<size_t>(place)].def] = &f;
    EQUAL(funcs[id("outer")]->entered, uint64_t{2});
    EQUAL(funcs[id("add_one")]->entered, uint64_t{8});                       // 4 cities, twice
    EQUAL((own[{id("add_one"), Work::Arith}]), uint64_t{8});
    EQUAL((own[{id("add_one"), Work::Modifier}]), uint64_t{4});               // the second time it is there already
    EQUAL((own[{id("add_one"), Work::Idle}]), uint64_t{4});
    EQUAL((own[{id("outer"), Work::Scope}]), uint64_t{16});                   // the loop and its 7 provinces, those that fail the limit too
    EQUAL(entered[id("small")], uint64_t{16});                                // 7 provinces and the `if`, twice
    EQUAL((own[{id("small"), Work::Check}]), uint64_t{30});                   // province 3 ends at the first condition
    EQUAL(entered[id("tail")], uint64_t{2});
    EQUAL((own[{id("tail"), Work::Arith}]), uint64_t{2});                     // an `else` that came through a call
    EQUAL((own[{id("event:t.2"), Work::Export}]), uint64_t{1});
    EQUAL(funcs[id("event:t.1")]->all, l.m->work.total);
    EQUAL(l.m->work.open.size(), size_t{0});
}

}  // namespace

// what countries know, reach and hold together
void places() {
    const std::string body = "every_province = { limit = { is_in_capital_area = yes } set_province_flag = connected }\n"
                             "every_province = { limit = { is_state = yes } set_province_flag = state }\n"
                             "every_province = { limit = { is_territory = yes } set_province_flag = territory }\n"
                             "every_province = { limit = { is_state_core = owner } set_province_flag = core }\n"
                             "every_province = { limit = { trade_range = FRA } set_province_flag = near }\n"
                             "every_province = { limit = { is_overseas = yes } set_province_flag = overseas }\n"
                             "FRA = { if = { limit = { knows_country = ENG } set_country_flag = knows } }\n"
                             "ENG = { if = { limit = { knows_country = FRA } set_country_flag = knows } }\n";
    Lab l(body);
    World& w = l.w;
    w.neighbors[2] = {1};
    w.p(1).state = w.p(2).state = w.p(3).state = true;
    w.p(1).cores = {14};
    w.p(5).cores = {14};
    w.nodeLocation = {3, 6};
    w.p(1).x = 0; w.p(3).x = 175; w.p(5).x = 1000; w.p(6).x = 1000; w.p(6).y = 176;        // 100 units = 175 pixels
    w.p(5).continent = w.continents.intern("over_there");
    w.p(3).continent = w.p(5).continent;             // near its capital, itself
    w.overseasDistance = 500000;                     // 875 pixels; 5 is 1000 away
    w.c(14).techGroup = w.techGroups.intern("western");
    w.c(15).techGroup = w.techGroups.intern("eastern");
    w.p(3).discoveredByGroups = {w.c(14).techGroup};
    l.run();
    const auto flagged = [&](const char* f) {
        std::string s;
        for (Ent e = 1; e < 10; ++e) if (const Id id = l.p.flags.find(std::string("p:") + f); id != NONE && l.m->flag(e, id)) s += static_cast<char>('0' + e);
        return s;
    };
    CHECK(flagged("connected") == "123");            // 3 is a capital itself; 4 and 5 touch nothing of their owner
    CHECK(flagged("state") == "123");
    CHECK(flagged("territory") == "45");
    CHECK(flagged("core") == "1");
    CHECK(flagged("overseas") == "5");
    CHECK(flagged("near") == "12457");                // 5 has a core itself; 3 and 6 are 175 and 176 pixels from the next one
    const Id knows = l.p.flags.find("c:knows");
    CHECK(knows != NONE && l.m->flag(14, knows) && !l.m->flag(15, knows));
}

// blocks the game runs itself: as functions of their own, called by the effects
int32_t block(Lab& l, const std::string& text) {
    static std::vector<std::unique_ptr<pdx::File>> kept;
    const auto rel = "common/on_actions/" + std::to_string(kept.size()) + ".txt";
    std::filesystem::create_directories((l.dir / rel).parent_path());
    std::ofstream(l.dir / rel, std::ios::binary) << "x = {\n" + text + "\n}\n";
    kept.push_back(pdx::parse(rel, l.files->read(rel), l.diags));
    return l.comp->compileBlock(kept.back()->root[0], "x", kept.back().get());
}

void subjectsAndAnswers() {
    // ENG falls to FRA: FRA is told, what on_annexed does not hand over passes to FRA, and the fallen one is still a subject while it is let go
    Lab l("REB = { create_subject = { subject_type = warlord subject = ENG } } ENG = { create_subject = { subject_type = vassal subject = PIR } } 3 = { cede_province = FRA } 4 = { cede_province = FRA }");
    l.w.c(12).owned = {6};                           // PIR lives
    l.m->onAction.annexed = block(l, "set_variable = { which = a value = 1 } FROM = { set_variable = { which = a value = 2 } unknown_effect = yes }");
    l.m->onAction.dependencyGained = block(l, "change_variable = { which = b value = 1 } FROM = { change_variable = { which = c value = 1 } }");
    l.m->onAction.dependencyLost = block(l, "FROM = { if = { limit = { is_subject_of_type = warlord } set_variable = { which = d value = 14 } } }");
    l.run();
    EQUAL(l.get(14, "a"), 1000);
    EQUAL(l.get(15, "a"), 2000);
    EQUAL(l.w.c(12).overlord, 14);
    EQUAL(l.w.c(12).subjectType, l.w.subjectTypes.find("vassal"));
    EQUAL(l.w.c(15).overlord, NONE);
    EQUAL(l.get(12, "c"), 2000);                     // gained by ENG, then by FRA
    EQUAL(l.get(15, "d"), 14000);
    EQUAL(l.m->skipped.size(), size_t{1});           // unknown there: skipped and reported, no error

    // the AI's answer: weights with modifiers, options whose trigger fails, `after` always; not before the click is over
    const char* ev = "country_event = {\n\tid = t.2\n\timmediate = { set_variable = { which = b value = 1 } }\n"
                     "\toption = { ai_chance = { factor = 100 modifier = { factor = 0 has_country_flag = never NOT = { tag = ENG } } modifier = { factor = 0.1 tag = AAA } } set_variable = { which = a value = 1 } }\n"
                     "\toption = { ai_chance = { factor = 20 } set_variable = { which = a value = 2 } }\n"
                     "\toption = { trigger = { tag = FRA } ai_chance = { factor = 900 } set_variable = { which = a value = 3 } }\n"
                     "\tafter = { set_variable = { which = c value = 5 } }\n}\n";
    Lab q("country_event = { id = t.2 } set_variable = { which = d which = a }", "", "", ev);
    q.run();
    EQUAL(q.aaa("a"), 0);
    q.m->runDeferred([](const std::string&) { return false; });
    EQUAL(q.aaa("a"), 2000);
    EQUAL(q.aaa("c"), 5000);
    EQUAL(q.aaa("d"), 0);
    EQUAL(q.get(16, "option weight 1"), 0);          // no trace in the result
    // fire_only_once: once in a game, whoever gets it (flavor_spa.8001, called for every country at the start)
    Lab once("country_event = { id = t.2 } country_event = { id = t.2 } FRA = { country_event = { id = t.2 } }", "", "",
             "country_event = { id = t.2 fire_only_once = yes trigger = { tag = AAA } immediate = { change_variable = { which = a value = 1 } } option = { change_variable = { which = b value = 1 } } }");
    once.run();
    once.m->runDeferred([](const std::string&) { return false; });
    EQUAL(once.aaa("a"), 1000);
    EQUAL(once.aaa("b"), 1000);
    // while the game loads, events are lost and plain effects are not
    Lab n("set_variable = { which = a value = 0 }", "", "", ev);
    n.m->runWhileLoading(block(n, "set_variable = { which = d value = 7 } country_event = { id = t.2 }"), 16);
    n.m->runDeferred([](const std::string&) { return false; });
    EQUAL(n.aaa("d"), 7000);
    EQUAL(n.aaa("b"), 0);
}

// trade_range: a straight line to the asking province, the shorter way around the map, or by sea from port to port; land connected with the owner's port is free
void tradeRanges() {
    Lab l("every_province = { limit = { trade_range = FRA } set_province_flag = near }");
    World& w = l.w;
    w.mapWidth = 5000;
    w.seaNeighbors.assign(static_cast<size_t>(w.nProv), {});
    const auto at = [&](Ent p, int x, int y) { w.p(p).x = x; w.p(p).y = y; };
    const auto own = [&](Ent p, Ent c) { for (Ent k = w.nProv; k < w.entities(); ++k) { auto& o = w.c(k).owned; o.erase(std::remove(o.begin(), o.end(), p), o.end()); } w.p(p).owner = w.p(p).controller = c; if (c != NONE) w.c(c).owned.push_back(p); };
    w.neighbors.assign(static_cast<size_t>(w.nProv), {});
    for (Ent p = 1; p < 10; ++p) { own(p, NONE); w.p(p).cores.clear(); w.p(p).hasPort = false; at(p, 2500, 1500); }
    // 1 belongs to FRA with a core, port on the sea 8, next to 9
    own(1, 14); w.p(1).cores = {14}; at(1, 10, 0); w.p(1).hasPort = true; w.p(1).seaZone = 8;
    at(8, 10, 50); at(9, 210, 50); w.seaNeighbors[8] = {9}; w.seaNeighbors[9] = {8};
    w.seaCost.assign(10, {}); w.seaCost[8] = {80000}; w.seaCost[9] = {999000};          // the way back is another one
    w.portOut.assign(10, 0); w.portIn.assign(10, 0); w.portOut[1] = 10000; w.portIn[1] = 5000; w.portIn[5] = 2000; w.portOut[5] = 999000;
    at(2, 110, 0);                                   // 100 pixels: just in range
    at(3, 111, 0);                                   // one too far, nobody's
    at(7, 71, 80);                                   // 100.6: whole pixels count
    at(4, 4910, 0);                                  // around the edge of the map
    own(5, 15); at(5, 210, 60); w.p(5).hasPort = true; w.p(5).seaZone = 9;       // by sea: 10 + 80 + 2 = 92
    own(6, 15); at(6, 900, 900);                     // inland, connected with the ports 3 and 5: the more developed one counts
    own(3, 15); w.p(3).hasPort = true; w.p(3).seaZone = 9; w.p(3).baseTax = 1000; w.portIn[3] = 500000; w.p(5).baseTax = 2000;
    w.neighbors[6] = {3, 5}; w.neighbors[3] = {6}; w.neighbors[5] = {6};
    const auto near = [&] {
        ++w.epoch;
        l.run();
        std::string s;
        const Id id = l.p.flags.find("p:near");
        for (Ent e = 1; e < 8; ++e) if (l.m->flag(e, id)) s += static_cast<char>('0' + e);
        return s;
    };
    CHECK(near() == "124567");
    // flags stay, so the shorter range is asked in a world of its own
    Lab k("every_province = { limit = { trade_range = FRA } set_province_flag = near }");
    k.w.prov = w.prov; k.w.country = w.country; k.w.seaNeighbors = w.seaNeighbors; k.w.neighbors = w.neighbors; k.w.seaCost = w.seaCost; k.w.portOut = w.portOut; k.w.portIn = w.portIn; k.w.mapWidth = w.mapWidth; k.w.epoch = 7;
    dynamic_cast<test::Ops&>(*k.ops).range = 91999;
    k.run();
    const Id id = k.p.flags.find("p:near");
    CHECK(k.m->flag(1, id)); CHECK(!k.m->flag(2, id)); CHECK(!k.m->flag(5, id)); CHECK(!k.m->flag(6, id));
    // an occupied province is cut off from the port, and so is one that touches no land of its owner
    for (const bool occupied : {true, false}) {
        Lab o("every_province = { limit = { trade_range = FRA } set_province_flag = near }");
        o.w.prov = w.prov; o.w.country = w.country; o.w.seaNeighbors = w.seaNeighbors; o.w.neighbors = w.neighbors; o.w.seaCost = w.seaCost; o.w.portOut = w.portOut; o.w.portIn = w.portIn; o.w.mapWidth = w.mapWidth; o.w.epoch = 9;
        if (occupied) o.w.p(6).controller = 14; else o.w.neighbors.assign(static_cast<size_t>(w.nProv), {});
        o.run();
        const Id flag = o.p.flags.find("p:near");
        CHECK(o.m->flag(5, flag)); CHECK(!o.m->flag(6, flag));
    }
}

// The port of inland provinces: most developed one of the connected land under one control; chosen when provinces change hands, not when development does;
// at equal development the first one met on a walk that takes the last neighbour first
void harbours() {
    Lab l("set_variable = { which = a value = 1 }");
    World& w = l.w;
    for (Ent k = w.nProv; k < w.entities(); ++k) w.c(k).owned.clear();
    w.c(14).owned = {1, 2, 3, 4};
    for (Ent p = 1; p < 10; ++p) { w.p(p).owner = w.p(p).controller = p < 5 ? 14 : NONE; w.p(p).hasPort = p == 2 || p == 3; w.p(p).baseTax = 1000; w.p(p).baseProduction = w.p(p).baseManpower = 0; }
    w.neighbors.assign(10, {}); w.neighbors[1] = {2, 3, 4}; w.neighbors[2] = {1}; w.neighbors[3] = {1}; w.neighbors[4] = {1};
    ++w.epoch;
    EQUAL(harbourOf(w, 1), 3); EQUAL(harbourOf(w, 4), 3);                    // a tie: 3 is taken before 2
    w.p(2).baseTax = 5000; ++w.epoch;
    EQUAL(harbourOf(w, 1), 3);                                               // development alone changes nothing
    w.p(4).controller = 15; ++w.epoch;
    EQUAL(harbourOf(w, 1), 2); EQUAL(harbourOf(w, 4), NONE);                 // the control of 4 did, and cuts it off
    w.p(3).controller = 15; w.neighbors[3] = {1, 4}; w.neighbors[4] = {1, 3}; ++w.epoch;
    EQUAL(harbourOf(w, 4), 3); EQUAL(harbourOf(w, 1), 2);                    // what the occupier holds is a piece of its own
}

// remove_opinion takes the value of one modifier of the history out of the pair, for the direction and the modifier named, and never below -200
void opinionsRemoved() {
    Lab l("FRA = { ENG = { remove_opinion = { who = PREV modifier = hate } remove_opinion = { who = PREV modifier = nothing } PREV = { remove_opinion = { who = PREV modifier = love } } } }");
    const size_t n = static_cast<size_t>(l.w.nCountry), f = static_cast<size_t>(14 - l.w.nProv), e = static_cast<size_t>(15 - l.w.nProv);
    l.w.opinionTable.assign(n * n, 0);
    l.w.opinionTable[f * n + e] = -190000; l.w.opinionTable[e * n + f] = -155000;
    const Id hate = l.sym.modifiers.intern("hate"), love = l.sym.modifiers.intern("love");
    l.w.opinionMods = {{15, 14, hate, -60000}, {15, 14, hate, -40000}, {14, 15, hate, -100000}, {14, 15, love, 50000}};
    l.run();
    EQUAL(l.w.opinion(15, 14), -55000);
    EQUAL(l.w.opinion(14, 15), -200000);
    EQUAL(l.w.opinionMods.size(), size_t{1});
}

int main() {
    numbers();
    arithmetic();
    scopes();
    conditions();
    chains();
    loops();
    flagsAndModifiers();
    eventsAndDice();
    failuresAreLoud();
    trace();
    work();
    places();
    subjectsAndAnswers();
    opinionsRemoved();
    tradeRanges();
    harbours();
    return test::report("script");
}
