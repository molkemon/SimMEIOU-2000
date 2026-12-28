// A tiny made-up world and helpers for the script tests.
#pragma once
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <map>
#include <memory>
#include <string>

#include "front/library.hpp"
#include "vm/compile.hpp"
#include "vm/run.hpp"

namespace test {

using namespace simlab;

inline int failures = 0;

template <class A, class B> void equal(const A& a, const B& b, const char* what, const char* file, int line) {
    if (a == b) return;
    ++failures;
    std::printf("%s:%d: %s\n", file, line, what);
    if constexpr (std::is_arithmetic_v<A> && std::is_arithmetic_v<B>) std::printf("    got %lld, expected %lld\n", static_cast<long long>(a), static_cast<long long>(b));
}
#define EQUAL(a, b) test::equal(a, b, #a " == " #b, __FILE__, __LINE__)
#define CHECK(a) test::equal(static_cast<bool>(a), true, #a, __FILE__, __LINE__)

inline int report(const char* name) {
    std::printf("%s: %s\n", name, failures ? "FAILED" : "ok");
    return failures ? 1 : 0;
}

// Figures by name, settable; every modifier exists and adds 1 to "modifier:<its name>"
struct Ops : WorldOps {
    World& w;
    Symbols& sym;
    Interner names;
    std::map<std::pair<int, Ent>, Fx> figures;
    Ops(World& w_, Symbols& s_) : w(w_), sym(s_) {}
    int bind(std::string_view n) override { return n == "nonsense" || n.find('$') != std::string_view::npos ? NONE : names.intern(n); }
    Fx value(int h, Ent e) override { const auto it = figures.find({h, e}); return it == figures.end() ? 0 : it->second; }
    bool constant(int) const override { return false; }
    void modifierAdded(Ent e, Id m) override { figures[{names.intern("modifier:" + sym.modifiers.name(m)), e}] += 1000; }
    void modifierRemoved(Ent e, Id m) override { figures[{names.intern("modifier:" + sym.modifiers.name(m)), e}] -= 1000; }
    bool modifierExists(Id m) const override { return sym.modifiers.name(m) != "undefined_modifier"; }
    void cedeProvince(Ent p, Ent c) override {
        const Ent old = w.p(p).owner;
        if (old != NONE) std::erase(w.c(old).owned, p);
        w.p(p).owner = w.p(p).controller = c;
        w.c(c).owned.push_back(p);
        ++w.epoch;
    }
    void setCapital(Ent c, Ent p) override { w.c(c).capital = p; ++w.epoch; }
    int bindEffect(std::string_view n) override { return n.substr(0, 4) == "add_" && n != "add_nonsense" ? names.intern(n.substr(4)) : NONE; }
    void apply(int h, Ent e, Fx x) override { figures[{h, e}] = fx::add(value(h, e), x); }
    void addReform(Ent c, Id r) override { w.c(c).reforms.push_back(r); ++w.epoch; }
    void addInstitution(Ent, Id, Fx) override {}
    void addFactionInfluence(Ent, Id, Fx) override {}
    Fx range = 100000;
    Fx tradeRange(Ent) override { return range; }
    void setBuilding(Ent, Id, bool) override {}
    void defineRuler(Ent, int, int, int) override {}
    void setOverlord(Ent s, Ent lord, Id type) override {
        if (w.c(s).overlord != NONE) std::erase(w.c(w.c(s).overlord).subjects, s);
        if (lord != NONE) w.c(lord).subjects.push_back(s);
        w.c(s).overlord = lord; w.c(s).subjectType = type; ++w.epoch;
    }
    void addTradeModifier(Ent, Ent, Fx, Id) override {}
    void recompute() override {}
};

// 9 provinces: 1-6 land, 7 wasteland, 8 sea, 9 land without pixels. FRA owns 1 2 5, ENG 3 4; 6 has no owner.
inline void smallWorld(World& w) {
    w.nProv = 10;
    w.nCountry = 7;
    w.prov.resize(10);
    w.country.resize(7);
    const char* tags[] = {"---", "REB", "PIR", "NAT", "FRA", "ENG", "AAA"};
    for (int i = 0; i < 7; ++i) {
        w.country[static_cast<size_t>(i)].tag = tags[i];
        w.country[static_cast<size_t>(i)].special = i < 4;
        w.tags[tags[i]] = 10 + i;
    }
    for (Ent p = 1; p < 10; ++p) {
        Province& q = w.p(p);
        q.kind = p == 7 ? Kind::Wasteland : p == 8 ? Kind::Sea : Kind::Land;
        q.onMap = p != 9;
        q.area = w.areas.intern(p <= 3 ? "north_area" : "south_area");
        q.region = w.regions.intern("some_region");
        q.terrain = w.terrains.intern(p % 2 ? "hills" : "plains");
        q.tradeNode = w.tradeNodes.intern(p <= 4 ? "node_a" : "node_b");
    }
    // file order, not id order
    w.areaProvinces = {{3, 1, 2}, {6, 4, 5, 7, 8, 9}};
    w.regionProvinces = {{3, 1, 2, 6, 4, 5, 7, 8, 9}};
    w.nodeProvinces = {{4, 1, 3, 2}, {5, 6, 7, 8, 9}};
    w.groups.intern("odd_group");
    w.groupProvinces = {{5, 1, 3}};
    w.climates.intern("arid");
    w.climateProvinces = {{1, 4}};
    w.ideaGroups.intern("war_ideas");
    w.ideasOfGroup = {{}};
    w.seaStarts = {8};
    w.neighbors.assign(10, {});
    w.seaNeighbors.assign(10, {});
    w.neighbors[1] = {2, 3, 6};
    w.seaNeighbors[1] = {8};
    auto own = [&](Ent p, Ent c) { w.p(p).owner = w.p(p).controller = c; w.p(p).isCity = true; w.c(c).owned.push_back(p); };
    own(1, 14); own(2, 14); own(5, 14); own(3, 15); own(4, 15);
    w.c(14).capital = 2;
    w.c(15).capital = 3;
    w.c(14).ideas = {{w.ideaGroups.find("war_ideas"), 4}};
    w.c(16).owned = {};
    w.reforms.intern("some_reform");
    w.subjectTypes.intern("warlord");
    w.subjectTypes.intern("vassal");
}

struct Lab {
    std::filesystem::path dir;
    Diags diags;
    std::unique_ptr<Files> files;
    std::unique_ptr<Library> lib;
    Symbols sym;
    World w;
    std::unique_ptr<Ops> ops;
    Program p;
    std::unique_ptr<Compiler> comp;
    std::unique_ptr<Machine> m;
    std::vector<std::string> trace;

    // effects, triggers: the text of one file each; body: the immediate of event t.1
    Lab(const std::string& body, const std::string& effects = "", const std::string& triggers = "", const std::string& events = "", CompileOptions co = {}, RunOptions ro = {}) {
        static int n = 0;
        dir = std::filesystem::temp_directory_path() / ("simlab-test-" + std::to_string(reinterpret_cast<uintptr_t>(this)) + "-" + std::to_string(++n));
        auto put = [&](const std::string& rel, const std::string& text) {
            std::filesystem::create_directories((dir / rel).parent_path());
            std::ofstream(dir / rel, std::ios::binary) << text;
        };
        put("common/scripted_effects/e.txt", effects);
        put("common/scripted_triggers/t.txt", triggers);
        put("events/x.txt", "namespace = t\ncountry_event = {\n\tid = t.1\n\timmediate = {\n" + body + "\n\t}\n\toption = { name = a }\n}\n" + events);
        files = std::make_unique<Files>(dir.string(), "");
        lib = std::make_unique<Library>(*files, diags);
        smallWorld(w);
        ops = std::make_unique<Ops>(w, sym);
        for (const char* v : {"a", "b", "c", "d"}) sym.vars.intern(v);
        comp = std::make_unique<Compiler>(*lib, sym, w, *ops, p, diags, std::move(co));
        const int32_t e = comp->eventIndex("t.1");
        comp->compileEvent(e);
        comp->compileAll();
        m = std::make_unique<Machine>(p, w, *ops, sym, *comp, std::move(ro));
        m->traceOut = [this](const std::string& s) { trace.push_back(s); };
    }
    ~Lab() { std::error_code e; std::filesystem::remove_all(dir, e); }
    Lab& run(Ent scope = 16, uint32_t seed = 1) { m->runEvent(comp->eventIndex("t.1"), scope, scope, seed); return *this; }
    Fx get(Ent e, const std::string& v) { return m->var(e, sym.vars.intern(v)); }
    Fx aaa(const std::string& v) { return get(16, v); }
};

}  // namespace test
