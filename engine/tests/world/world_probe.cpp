// world_probe SRC EU4 [INPUTS.json] < commands: drives loadStart and WorldOps from a text, for the checks in tools/ (no arguments: skipped).
//   mod ENT NAME | unmod ENT NAME | set ENT EFFECT AMOUNT | reform TAG NAME | cede PROV TAG | capital TAG PROV | ruler TAG A D M
//   get NAME p|c        one line per province / country: "NAME ENT VALUE" (thousandths)
//   opinions            the rule alone, without the shipped differences (for tools/world_defaults.py)
//   recheck             recompute() must change nothing
#include <chrono>
#include <cstdio>
#include <iostream>
#include <sstream>

#include "simlab/world.hpp"
#include "../../src/world/inputs.hpp"

using namespace simlab;

int main(int argc, char** argv) {
    if (argc < 3) { std::puts("world_probe: no source tree given (skipped)"); return 0; }
    try {
        World w; Symbols sym; Diags d; Files f(argv[1], argv[2]); LoadOptions o;
        if (argc > 3) o.rollsFile = argv[3];
        auto t0 = std::chrono::steady_clock::now();
        loadStart(w, sym, f, o, d);
        auto t1 = std::chrono::steady_clock::now();
        auto ops = makeWorldOps(w, sym, f, d);
        auto t2 = std::chrono::steady_clock::now();
        auto ms = [](auto a, auto b) { return (int)std::chrono::duration_cast<std::chrono::milliseconds>(b - a).count(); };
        std::fprintf(stderr, "loadStart %d ms, makeWorldOps %d ms, %d messages\n", ms(t0, t1), ms(t1, t2), (int)d.list.size());
        for (auto& m : w.initMods) ops->modifierAdded(m.ent, m.mod.mod);
        auto ent = [&](const std::string& s) { return s[0] >= '0' && s[0] <= '9' ? (Ent)std::stoi(s) : w.tag(s); };
        auto extra = [](const std::string& x, const std::string& y) { const auto& m = world::shipped_inputs().opinions; auto it = m.find({x, y}); return it == m.end() ? 0 : it->second; };
        std::vector<int> handles; std::string line;
        while (std::getline(std::cin, line)) {
            std::istringstream in(line); std::string c, a, b, x; in >> c >> a >> b >> x;
            if (c == "mod") ops->modifierAdded(ent(a), sym.modifiers.intern(b));
            else if (c == "unmod") ops->modifierRemoved(ent(a), sym.modifiers.intern(b));
            else if (c == "set") { Fx v; fx::parse(x, v); int h = ops->bindEffect(b); if (h == NONE) throw Fatal("effect " + b); ops->apply(h, ent(a), v); }
            else if (c == "reform") ops->addReform(ent(a), w.reforms.find(b));
            else if (c == "cede") ops->cedeProvince(ent(a), ent(b));
            else if (c == "capital") ops->setCapital(ent(a), ent(b));
            else if (c == "ruler") { std::string y; in >> y; ops->defineRuler(ent(a), std::stoi(b), std::stoi(x), std::stoi(y)); }
            else if (c == "get") {
                int h = ops->bind(a);
                if (h == NONE) throw Fatal("unknown figure " + a);
                handles.push_back(h);
                if (b == "p") for (Ent e = 1; e < w.nProv; ++e) { if (w.p(e).owner != NONE) std::printf("%s %d %d\n", a.c_str(), e, ops->value(h, e)); }
                else for (Ent e = w.nProv + 4; e < w.entities(); ++e) if (!w.c(e).owned.empty()) std::printf("%s %s %d\n", a.c_str(), w.c(e).tag.c_str(), ops->value(h, e));
            }
            else if (c == "recheck") {
                std::vector<Fx> before;
                for (int h : handles) for (Ent e = 1; e < w.entities(); ++e) before.push_back(ops->value(h, e));
                ops->recompute();
                size_t i = 0; int bad = 0;
                for (int h : handles) for (Ent e = 1; e < w.entities(); ++e) bad += before[i++] != ops->value(h, e);
                std::printf("recheck %d of %d values changed\n", bad, (int)before.size());
            }
            else if (c == "topfaction") for (Ent e = w.nProv + 4; e < w.entities(); ++e) { if (!w.c(e).owned.empty()) std::printf("topfaction %s %s\n", w.c(e).tag.c_str(), w.c(e).topFaction == NONE ? "-" : w.factions.name(w.c(e).topFaction).c_str()); }
            else if (c == "opinions") { for (Ent a2 = w.nProv + 4; a2 < w.entities(); ++a2) if (!w.c(a2).owned.empty()) for (Ent b2 = w.nProv + 4; b2 < w.entities(); ++b2) if (a2 != b2 && !w.c(b2).owned.empty()) std::printf("opinion %s %s %d\n", w.c(a2).tag.c_str(), w.c(b2).tag.c_str(), w.opinion(a2, b2) - extra(w.c(a2).tag, w.c(b2).tag)); }
            else if (c == "messages") for (auto& m : d.list) std::printf("message %d %s\n", (int)m.level, m.msg.c_str());
            else if (!c.empty() && c[0] != '#') throw Fatal("unknown command " + c);
        }
    } catch (const std::exception& e) { std::fprintf(stderr, "error: %s\n", e.what()); return 1; }
    return 0;
}
