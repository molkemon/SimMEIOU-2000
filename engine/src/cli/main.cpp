// simlab-engine: command line of the simulation engine. The contract with the server is server/ENGINE-PROTOCOL.md.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

#include "app/json.hpp"
#include "app/output.hpp"
#include "app/params.hpp"
#include "app/profile.hpp"
#include "app/sim.hpp"

using namespace simlab;

namespace {

#ifndef SIMLAB_VERSION
#define SIMLAB_VERSION "0+unknown"
#endif
constexpr const char* VERSION = SIMLAB_VERSION;      // file VERSION + hash of the sources (CMakeLists.txt): stored results belong to it

struct Args {
    std::string command;
    std::multimap<std::string, std::string> opt;
    std::vector<std::string> rest;
    std::string get(const std::string& k, const std::string& d = {}) const { auto it = opt.find(k); return it == opt.end() ? d : it->second; }
    bool has(const std::string& k) const { return opt.count(k) > 0; }
    std::string need(const std::string& k) const {
        const std::string v = get(k);
        if (v.empty()) throw Fatal("--" + k + " is missing");
        return v;
    }
    int number(const std::string& k, int d) const { return has(k) ? std::atoi(get(k).c_str()) : d; }
};

std::vector<std::string> split(const std::string& s, char c = ',') {
    std::vector<std::string> r;
    std::stringstream in(s);
    for (std::string x; std::getline(in, x, c);) if (!x.empty()) r.push_back(x);
    return r;
}

std::string readAll(const std::string& path) {
    std::ifstream f(std::filesystem::path(reinterpret_cast<const char8_t*>(path.c_str())), std::ios::binary);
    if (!f) throw Fatal("cannot read " + path);
    std::stringstream s;
    s << f.rdbuf();
    return s.str();
}
void writeAll(const std::string& path, const std::string& text) {
    if (path == "-") { std::fwrite(text.data(), 1, text.size(), stdout); return; }
    std::ofstream f(std::filesystem::path(reinterpret_cast<const char8_t*>(path.c_str())), std::ios::binary);
    f << text;
    f.close();
    if (!f) throw Fatal("cannot write " + path);
}

double seconds() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

SimOptions common(const Args& a) {
    SimOptions o;
    o.src = a.need("src");
    o.eu4 = a.get("eu4");
    o.rolls = a.get("rolls");
    o.state = a.get("state");
    o.iters = a.number("iters", 350);
    o.seed = static_cast<uint32_t>(std::strtoul(a.get("seed", "1").c_str(), nullptr, 10));
    o.finalise = !a.has("no-finalise");
    o.rulers = static_cast<uint32_t>(std::strtoul(a.get("rulers", "0").c_str(), nullptr, 10));
    o.run.lenient = a.has("lenient");
    return o;
}

void applySets(const Args& a, Sim& s) {              // --set file:pos:text=value
    const auto r = a.opt.equal_range("set");
    for (auto it = r.first; it != r.second; ++it) {
        const std::string& v = it->second;
        const size_t e = v.rfind('='), t = v.rfind(':', e), p = v.rfind(':', t - 1);
        if (e == std::string::npos || t == std::string::npos || p == std::string::npos) throw Fatal("--set file:pos:old=new");
        s.files.patch(v.substr(0, p), {std::atoi(v.substr(p + 1).c_str()), v.substr(t + 1, e - t - 1), v.substr(e + 1)});
    }
}

void printDiags(const Diags& d, bool all) {
    for (const auto& x : d.list)
        if (all || x.level != Level::Info)
            std::fprintf(stderr, "%s%s%s%s: %s\n", x.level == Level::Error ? "error " : x.level == Level::Warn ? "warning " : "", x.file.c_str(), x.line ? ":" : "", x.line ? std::to_string(x.line).c_str() : "", x.msg.c_str());
}

void line(const std::string& s) {
    if (std::fputs((s + "\n").c_str(), stdout) < 0 || std::fflush(stdout) != 0) std::exit(3);        // the server is gone
}

std::string loopText(const Sim& s, int32_t pc) {
    const Site at = s.program.sites[static_cast<size_t>(pc)];
    return (at.file >= 0 ? s.program.files[static_cast<size_t>(at.file)] : std::string("?")) + ":" + std::to_string(at.line) + " in " + s.definitionAt(at);
}

// ---------------------------------------------------------------------------------------------------- run

int runJob(const Args& a) {
    const json::Value job = json::parse(readAll(a.need("job")));
    SimOptions o;
    o.src = job.str("src");
    o.eu4 = job.str("eu4");
    o.iters = static_cast<int32_t>(job.num("iters", 350));
    o.seed = static_cast<uint32_t>(job.num("seed", 1));
    o.finalise = job.flag("finalise", true);
    o.rolls = job.str("rolls");
    o.state = job.str("state");
    o.rulers = static_cast<uint32_t>(job.num("rulers", 0));
    const std::string out = job.str("out");
    if (o.src.empty() || out.empty()) throw Fatal("the job needs src and out");
    if (o.iters < 1 || o.iters > 5000) throw Fatal("iters must be 1 to 5000");
    checkFolder(out);
    Sim s(o);
    if (const json::Value* v = job.get("overrides"))
        for (const json::Value& x : v->items) {
            const std::string value = x.str("value"), text = x.str("text");
            Fx f;
            if (!fx::parse(value, f)) throw Fatal("override of " + x.str("id") + ": not a number: " + value);
            s.files.patch(x.str("file"), {static_cast<int32_t>(x.num("pos", -1)), text, value});
        }
    std::vector<std::string> keys;
    int32_t every = 0;
    if (const json::Value* r = job.get("record")) {
        every = static_cast<int32_t>(r->num("province_every", 0));
        if (const json::Value* k = r->get("keys")) for (const auto& x : k->items) keys.push_back(x.s);
    }
    s.onPhase = [](const char* p) { line(std::string("{\"t\":\"phase\",\"phase\":\"") + p + "\"}"); };
    s.prepare();
    Recorder rec(s, keys, every);
    rec.begin();
    {
        std::string w;
        for (const auto& n : rec.worldNames()) w += (w.empty() ? "" : ",") + json::quote(n);
        line("{\"t\":\"start\",\"iters\":" + std::to_string(o.iters) + ",\"world\":[" + w + "]}");
    }
    int shown = 0;
    for (const auto& d : s.diags.list)
        if (d.level != Level::Info && ++shown <= 100) line("{\"t\":\"log\",\"level\":\"warn\",\"msg\":" + json::quote(d.msg + (d.file.empty() ? "" : " (" + d.file + ":" + std::to_string(d.line) + ")")) + "}");
    s.onIteration = [&](int32_t n) {
        rec.iteration(n);
        std::string w;
        for (const Fx v : s.machine->series) w += (w.empty() ? "" : ",") + fx::str(v);
        line("{\"t\":\"progress\",\"iter\":" + std::to_string(n) + ",\"iters\":" + std::to_string(o.iters) + ",\"world\":[" + w + "]}");
    };
    const auto warn = [](const std::string& t) { line("{\"t\":\"log\",\"level\":\"warn\",\"msg\":" + json::quote(t) + "}"); };
    int loops = 0;
    s.machine->onLongLoop = [&](const Machine::LongLoop& l) {
        if (++loops <= 50) warn("endless loop cut off after 100,000 passes, as the game does: while at " + loopText(s, l.pc) + ", first " + s.when(l.first));
    };
    s.run();
    loops = 0;
    for (const auto& l : s.machine->longLoops)
        if (l.count > 1 && ++loops <= 50) warn("endless loop cut off " + std::to_string(l.count) + " times in this run: while at " + loopText(s, l.pc));
    loops = 0;
    for (const auto& [i, n] : s.machine->skipped)
        if (++loops <= 50) { const auto& u = s.program.unsupported[static_cast<size_t>(i)]; warn("skipped " + std::to_string(n) + " times in a side event, the engine does not know it: " + u.what + " in " + u.where); }
    line("{\"t\":\"phase\",\"phase\":\"write\"}");
    rec.write(out, std::string("simlab-engine ") + VERSION);
    const auto& st = s.machine->stats;
    line("{\"t\":\"log\",\"level\":\"info\",\"msg\":\"" + std::to_string(st.saturated) + " results at the limit of the number range, " + std::to_string(st.wrapped) + " wrapped, " + std::to_string(st.divZero) + " divisions by zero\"}");
    line("{\"t\":\"done\"}");
    return 0;
}

// ---------------------------------------------------------------------------------------------------- reports

int check(const Args& a) {
    Sim s(common(a));
    applySets(a, s);
    const double t0 = seconds();
    s.prepare();
    s.compileReachable();
    const size_t must = s.program.unsupported.size();
    s.compileReactions(false);
    s.compileReachable();
    const double t1 = seconds();
    printDiags(s.diags, a.has("v"));
    const Program& p = s.program;
    std::printf("%zu events, %zu definitions, %zu functions, %zu instructions, %d variables, %zu sets, %zu triggers, %.2f s\n", p.events.size(), s.compiler->usedDefs().size(), p.funcs.size(), p.code.size(),
                s.sym.vars.size(), p.sets.size(), p.trigs.size(), t1 - t0);
    std::map<std::pair<int32_t, int32_t>, int> lines;                       // one source line can appear with many arguments
    for (size_t i = 0; i < p.unsupported.size(); ++i) {
        const auto& u = p.unsupported[i];
        if (i == must) std::puts("in side events (skipped when they are reached):");
        if (lines[{u.site.file, u.site.line}]++ && !a.has("v")) continue;
        std::printf("unsupported: %s:%d in %s: %s\n", u.site.file >= 0 ? p.files[static_cast<size_t>(u.site.file)].c_str() : "?", u.site.line, u.where.c_str(), u.what.c_str());
    }
    std::printf("%zu unsupported statements, %zu more in side events\n", must, p.unsupported.size() - must);
    return must ? 1 : 0;
}

int params(const Args& a) {
    Sim s(common(a));
    s.prepare();
    s.compileReachable();
    writeAll(a.get("out", "-"), paramLines(s));
    if (a.has("writes")) writeAll(a.get("writes"), writeList(s));
    return 0;
}

// trace --def NAME,.. --watch 116.Class_Total,FRA.iter --show Key,FRA.Key --from N --to N
int trace(const Args& a) {
    SimOptions o = common(a);
    for (const auto& d : split(a.get("def"))) o.compile.traceDefs.insert(d);
    o.compile.inlineSmall = a.has("fast");         // keep every call visible in the chain
    o.watch = split(a.get("watch"));
    o.show = split(a.get("show"));
    Sim s(o);
    applySets(a, s);
    s.prepare();
    const int from = a.number("from", 0), to = a.number("to", 1 << 30), only = a.has("scope") ? 1 : 0;
    const std::string scope = "[" + a.get("scope") + "]";
    int32_t iter = 0;
    s.machine->traceOut = [&](const std::string& t) { if (iter >= from && iter <= to && (!only || t.find(scope) != std::string::npos)) std::puts(t.c_str()); };
    s.onIteration = [&](int32_t n) { iter = n; if (n >= from && n <= to) std::printf("---- iteration %d done\n", n); };
    s.run();
    return 0;
}

int bench(const Args& a) {
    SimOptions o = common(a);
    if (a.has("out")) checkFolder(a.need("out"));
    Sim s(o);
    double last = seconds();
    std::string name;
    const auto lap = [&](const std::string& next) {
        const double t = seconds();
        if (!name.empty()) std::printf("%-10s %8.3f s\n", name.c_str(), t - last);
        last = t;
        name = next;
    };
    s.onPhase = [&](const char* p) { lap(p); };
    std::vector<double> t;
    double prev = 0;
    s.onIteration = [&](int32_t) { const double n = seconds(); if (prev > 0) t.push_back(n - prev); prev = n; };
    s.prepare();
    s.machine->profile = a.has("profile");
    s.run();
    lap("");
    if (!t.empty()) {
        std::sort(t.begin(), t.end());
        std::printf("iteration: median %.3f s, best %.3f s, worst %.3f s\n", t[t.size() / 2], t.front(), t.back());
    }
    const auto& st = s.machine->stats;
    std::printf("saturated %llu, wrapped %llu, divided by zero %llu, wrong scope %llu, unsupported %llu, endless while %llu, draws %llu\n", static_cast<unsigned long long>(st.saturated),
                static_cast<unsigned long long>(st.wrapped), static_cast<unsigned long long>(st.divZero), static_cast<unsigned long long>(st.wrongScope), static_cast<unsigned long long>(st.unsupported),
                static_cast<unsigned long long>(st.longWhile), static_cast<unsigned long long>(st.draws));
    for (const auto& l : s.machine->longLoops) std::printf("endless loop: while at %s, first %s, %llu times\n", loopText(s, l.pc).c_str(), s.when(l.first).c_str(), static_cast<unsigned long long>(l.count));
    for (const auto& [i, n] : s.machine->skipped) std::printf("skipped in a side event, %llu times: %s in %s\n", static_cast<unsigned long long>(n), s.program.unsupported[static_cast<size_t>(i)].what.c_str(), s.program.unsupported[static_cast<size_t>(i)].where.c_str());
    if (a.has("profile")) {
        std::printf("%llu instructions\n", static_cast<unsigned long long>(st.instructions));
        std::map<std::string, uint64_t> ops, funcs;
        const Program& p = s.program;
        for (size_t f = 0; f < p.funcs.size(); ++f) {
            const auto& fn = p.funcs[f];
            for (int32_t i = fn.entry; i < fn.entry + fn.size && static_cast<size_t>(i) < s.machine->hits.size(); ++i) {
                ops[opName(p.code[static_cast<size_t>(i)].op)] += s.machine->hits[static_cast<size_t>(i)];
                funcs[fn.name] += s.machine->hits[static_cast<size_t>(i)];
            }
        }
        for (const auto* m : {&ops, &funcs}) {
            std::vector<std::pair<uint64_t, std::string>> v;
            for (const auto& [k, n] : *m) v.emplace_back(n, k);
            std::sort(v.rbegin(), v.rend());
            std::puts("");
            for (size_t i = 0; i < v.size() && i < 45; ++i) std::printf("%14llu %5.1f%% %s\n", static_cast<unsigned long long>(v[i].first), 100.0 * static_cast<double>(v[i].first) / static_cast<double>(st.instructions), v[i].second.c_str());
        }
    }
    if (a.has("out")) { Recorder r(s, {}, 0); r.begin(); r.write(a.get("out"), VERSION); }
    return 0;
}

// work by definition: the last iterations of a short run, and Finalise
int profile(const Args& a) {
    SimOptions o = common(a);
    o.iters = a.number("iters", 12);
    o.compile.profile = true;
    const int skip = a.number("skip", std::max(o.iters - 3, o.iters / 2));
    if (o.iters < 1 || skip < 0 || skip >= o.iters) throw Fatal("--skip must be smaller than --iters");
    Sim s(o);
    applySets(a, s);
    Profiler p(s, skip);
    p.run();
    writeAll(a.get("o", a.get("out", "-")), p.text(VERSION));
    return 0;
}

int digest(const Args& a) {
    Sim s(common(a));
    s.lib = std::make_unique<Library>(s.files, s.diags);
    struct None : WorldOps {
        int bind(std::string_view) override { return NONE; }
        Fx value(int, Ent) override { return 0; }
        bool constant(int) const override { return true; }
        void modifierAdded(Ent, Id) override {}
        void modifierRemoved(Ent, Id) override {}
        bool modifierExists(Id) const override { return true; }
        void cedeProvince(Ent, Ent) override {}
        void setCapital(Ent, Ent) override {}
        int bindEffect(std::string_view) override { return NONE; }
        void apply(int, Ent, Fx) override {}
        void addReform(Ent, Id) override {}
        void addInstitution(Ent, Id, Fx) override {}
        void addFactionInfluence(Ent, Id, Fx) override {}
        void setBuilding(Ent, Id, bool) override {}
        void defineRuler(Ent, int, int, int) override {}
        void addTradeModifier(Ent, Ent, Fx, Id) override {}
        void recompute() override {}
    } none;
    Compiler c(*s.lib, s.sym, s.world, none, s.program, s.diags);
    for (const auto& id : a.rest) {
        const auto g = c.digestEvent(id);
        std::printf("%s %llu %llu\n", id.c_str(), static_cast<unsigned long long>(g.h), static_cast<unsigned long long>(g.len));
    }
    printDiags(s.diags, false);
    return 0;
}

int disasm(const Args& a) {
    Sim s(common(a));
    s.prepare();
    s.compileReachable();
    const std::string name = a.need("def");
    int n = 0;
    for (const auto& f : s.program.funcs)
        if (f.name == name && (!a.has("args") || f.args.find(a.get("args")) != std::string::npos) && n++ < a.number("max", 1))
            std::printf("%s { %s }\n%s\n", f.name.c_str(), f.args.c_str(), s.program.disassemble(f.entry, f.entry + f.size, s.sym).c_str());
    return n ? 0 : 1;
}

int command(const Args& a) {
    if (a.command == "version") {
        std::printf("{\"engine\": \"simlab-engine\", \"version\": \"%s\", \"params\": true, \"profile\": true, \"start_state\": false}\n", VERSION);
        return 0;
    }
    if (a.command == "run") return runJob(a);
    if (a.command == "params") return params(a);
    if (a.command == "check") return check(a);
    if (a.command == "trace") return trace(a);
    if (a.command == "bench") return bench(a);
    if (a.command == "profile") return profile(a);
    if (a.command == "digest") return digest(a);
    if (a.command == "disasm") return disasm(a);
    std::fprintf(stderr, "usage: simlab-engine COMMAND\n"
                         "  version\n"
                         "  run --job FILE\n"
                         "  params --src DIR [--eu4 DIR] --out FILE [--writes FILE]\n"
                         "  check --src DIR [--eu4 DIR] [--v]            unsupported statements the simulation can reach\n"
                         "  trace --src DIR [--eu4 DIR] [--iters N] [--seed N] [--rolls FILE] [--def NAME,..] [--watch 116.Key,FRA.Key] [--show Key,FRA.Key]\n"
                         "        [--from N] [--to N] [--scope 116]\n"
                         "  bench --src DIR [--eu4 DIR] [--iters N] [--profile] [--out DIR] [--rolls FILE] [--state FILE]      state: a game saved by EU4, tools/save_state.py\n"
                         "  profile --src DIR [--eu4 DIR] [--iters 12] [--skip N] [-o FILE]            work of every effect, trigger and event in one simulated year\n"
                         "  disasm --src DIR [--eu4 DIR] --def NAME [--args TEXT]\n"
                         "  digest --src DIR EVENT ...\n");
    return 2;
}

}  // namespace

static int start(const std::vector<std::string>& argv) {        // UTF-8
    const int argc = static_cast<int>(argv.size());
#ifdef _WIN32
    _setmode(_fileno(stdout), _O_BINARY);            // no \r in front of \n
#endif
    Args a;
    if (argc > 1) a.command = argv[1];
    for (int i = 2; i < argc; ++i) {
        const std::string& s = argv[static_cast<size_t>(i)];
        if (s == "-o" && i + 1 < argc) a.opt.emplace("o", argv[static_cast<size_t>(++i)]);
        else if (s.rfind("--", 0) == 0) {
            const bool value = i + 1 < argc && argv[static_cast<size_t>(i) + 1].rfind("--", 0) != 0;
            a.opt.emplace(s.substr(2), value ? argv[static_cast<size_t>(++i)] : "");
        } else a.rest.push_back(s);
    }
    try {
        return command(a);
    } catch (const std::exception& e) {
        std::fflush(stdout);
        if (a.command == "run") { std::printf("{\"t\":\"error\",\"msg\":%s}\n", json::quote(e.what()).c_str()); std::fflush(stdout); }
        std::fprintf(stderr, "error: %s\n", e.what());
        return 1;
    }
}

#ifdef _MSC_VER
// The narrow arguments of Windows are in the code page of the user: a home folder with an umlaut would not be found
int wmain(int argc, wchar_t** argv) {
    std::vector<std::string> v;
    for (int i = 0; i < argc; ++i) {
        const std::u8string s = std::filesystem::path(argv[i]).u8string();
        v.emplace_back(reinterpret_cast<const char*>(s.data()), s.size());
    }
    return start(v);
}
#else
int main(int argc, char** argv) { return start(std::vector<std::string>(argv, argv + argc)); }
#endif
