#include "app/params.hpp"

#include <algorithm>
#include <map>
#include <set>

#include "app/json.hpp"

namespace simlab {

namespace {

bool number(std::string_view s) {                    // the same shape the server and tools/pdxlit.py accept
    if (!s.empty() && (s[0] == '-' || s[0] == '+')) s.remove_prefix(1);
    size_t digits = 0, dots = 0;
    for (const char c : s) {
        if (c >= '0' && c <= '9') ++digits;
        else if (c == '.') ++dots;
        else return false;
    }
    return digits > 0 && dots < 2 && !(dots && s.back() == '.' && digits == 0);
}

struct Lister {
    std::string out;
    const pdx::File* file = nullptr;
    std::string def;
    int32_t uses = 0;
    std::map<std::string, int32_t> seen;

    std::string statement(const pdx::Node& n, int32_t blockPos) const {
        const std::string& t = file->text;
        const int line = file->lineAt(n.textPos);
        size_t a = static_cast<size_t>(file->lineStart[static_cast<size_t>(line) - 1]);
        const size_t e = std::min(t.find('\n', static_cast<size_t>(n.textPos)), t.size());
        // a short block that starts one line above
        if (blockPos >= 0 && static_cast<size_t>(blockPos) < a) {
            std::string_view between(t.data() + blockPos, static_cast<size_t>(n.textPos - blockPos));
            while (!between.empty() && (between.front() == '{' || between.front() == '\n' || between.front() == '\r' || between.front() == '\t' || between.front() == ' ')) between.remove_prefix(1);
            if (between.find('\n') == std::string_view::npos) a = static_cast<size_t>(file->lineStart[static_cast<size_t>(file->lineAt(blockPos)) - 1]);
        }
        std::string s;
        bool space = true, comment = false;
        for (size_t i = a; i < e; ++i) {
            const char c = t[i];
            if (c == '#') comment = true;
            if (c == '\n') comment = false;
            if (comment) continue;
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n') { if (!space) s += ' '; space = true; }
            else { s += c; space = false; }
        }
        while (!s.empty() && s.back() == ' ') s.pop_back();
        return s.substr(0, 200);
    }

    static std::string subject(const std::string& stmt, std::string_view key) {
        const size_t i = stmt.find("lhs");
        if (i != std::string::npos) {
            size_t a = stmt.find_first_not_of(" =", i + 3);
            if (a != std::string::npos) return stmt.substr(a, stmt.find_first_of(" {}=", a) - a);
        }
        return std::string(key);
    }

    void walk(const pdx::Block& b, const std::string& path, int32_t blockPos) {
        for (const pdx::Node& n : b) {
            if (n.op == '[') { walk(*n.block, path, blockPos); continue; }
            if (n.block) { walk(*n.block, path + std::string(n.key) + ".", n.textPos); continue; }
            if (n.quoted || !number(n.text)) continue;
            const std::string base = file->path + "#" + def + "#" + path + std::string(n.key);
            const std::string stmt = statement(n, blockPos), key = subject(stmt, n.key);
            out += "{\"id\":" + json::quote((base + "#" + std::to_string(seen[base]++)).substr(0, 400)) + ",\"file\":" + json::quote(file->path) + ",\"def\":" + json::quote(def) +
                   ",\"line\":" + std::to_string(file->lineAt(n.textPos)) + ",\"col\":" + std::to_string(file->column(n.textPos)) + ",\"pos\":" + std::to_string(n.textPos) +
                   ",\"text\":" + json::quote(n.text) + ",\"stmt\":" + json::quote(stmt) + (key.empty() ? "" : ",\"key\":" + json::quote(key)) + ",\"used_by\":" + std::to_string(uses) + "}\n";
        }
    }
};

}  // namespace

std::string paramLines(Sim& s) {
    Lister l;
    std::vector<const Def*> defs;
    // files the simulation uses, whole: numbers of definitions it never calls have used_by 0 (a knob may cover them as well)
    std::set<const pdx::File*> used;
    for (const auto& d : s.lib->defs()) if (d->uses > 0 && !d->core) used.insert(d->file);
    for (const auto& d : s.lib->defs())
        if (used.count(d->file) && !d->core && s.lib->def(d->name) == d.get()) { s.lib->body(*d); defs.push_back(d.get()); }
    std::vector<const Event*> events;
    for (const EventRec& e : s.program.events) if (e.entry >= 0) events.push_back(e.ev);
    std::sort(defs.begin(), defs.end(), [](const Def* a, const Def* b) { return a->file->path != b->file->path ? a->file->path < b->file->path : a->pos < b->pos; });
    std::sort(events.begin(), events.end(), [](const Event* a, const Event* b) { return a->file->path != b->file->path ? a->file->path < b->file->path : a->pos < b->pos; });
    for (const Def* d : defs) {
        l.file = d->file;
        l.def = d->name;
        l.uses = d->uses;
        l.walk(d->body, "", -1);
    }
    for (const Event* e : events) {
        l.file = e->file;
        l.def = e->id;
        l.uses = 1;
        for (const pdx::Node& n : *e->node->block)
            if (n.block && (n.key == "immediate" || n.key == "trigger" || n.key == "option" || n.key == "after")) l.walk(*n.block, std::string(n.key) + ".", n.textPos);
    }
    // the event modifiers the script adds or takes away
    std::vector<std::unique_ptr<pdx::File>> keep;
    for (const std::string& rel : s.files.folder("common/event_modifiers")) {
        keep.push_back(pdx::parse(rel, s.files.read(rel), s.diags));
        l.file = keep.back().get();
        l.uses = 1;
        for (const pdx::Node& n : l.file->root)
            if (n.block && s.compiler->usesModifier(n.key)) { l.def = n.key; l.walk(*n.block, "", -1); }
    }
    return std::move(l.out);
}

std::string writeList(Sim& s) {
    std::map<std::string, std::set<std::string>> all;
    for (const auto& [def, vars] : s.compiler->writes)
        for (const Id v : vars) all[def].insert(s.sym.varName(v));
    std::string r = "{";
    for (const auto& [def, vars] : all) {
        r += (r.size() > 1 ? ",\n" : "\n") + json::quote(def) + ":[";
        bool first = true;
        for (const auto& v : vars) { r += (first ? "" : ",") + json::quote(v); first = false; }
        r += "]";
    }
    return r + "\n}\n";
}

}  // namespace simlab
