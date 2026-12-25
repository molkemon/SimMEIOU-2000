#include "front/library.hpp"

#include <algorithm>

#include "front/tokens.hpp"

namespace simlab {

namespace {
bool starts(std::string_view s, std::string_view p) { return s.substr(0, p.size()) == p; }
bool coreFile(std::string_view rel) {
    const std::string_view n = rel.substr(rel.rfind('/') + 1);
    return n == "00-scripts.txt" || n == "00-scripts_core.txt" || n == "00-triggers.txt" || n == "00-triggers_core.txt" || starts(n, "000-meta-");
}
}  // namespace

Library::Library(const Files& files, Diags& diags) : files_(files), diags_(diags) {
    for (const auto& f : files.folder("common/scripted_effects")) scan(f, false, false);
    for (const auto& f : files.folder("common/scripted_triggers")) scan(f, true, false);
    for (const auto& f : files.folder("events"))
        if (!starts(f, "events/00-POP_Init-")) scan(f, false, true);
}

void Library::scan(const std::string& rel, bool trigger, bool events) {
    auto file = std::make_unique<pdx::File>();
    file->path = rel;
    file->text = files_.read(rel);
    pdx::indexLines(*file);
    const bool core = !events && coreFile(rel);
    pdx::Tokens tk(file->text);
    pdx::Token t, last{};
    bool haveLast = false, op = false;
    int depth = 0;
    // the entry being read
    std::string_view name, id;
    int32_t pos = 0, line = 0;
    int idState = 0;                                 // 1 = saw `id`, 2 = saw `id =`
    auto finish = [&] {
        if (events) {
            if (name != "country_event" && name != "province_event") return;
            if (id.empty()) { diags_.add(Level::Warn, "event without id", rel, line); return; }
            if (events_.count(id)) { diags_.add(Level::Info, "duplicate event " + std::string(id), rel, line); return; }
            auto e = std::make_unique<Event>();
            e->id = id;
            e->province = name == "province_event";
            e->file = file.get();
            e->pos = pos;
            e->line = line;
            events_.emplace(e->id, std::move(e));
            return;
        }
        auto d = std::make_unique<Def>();
        d->name = name;
        d->file = file.get();
        d->pos = pos;
        d->line = line;
        d->trigger = trigger;
        d->core = core;
        Def*& slot = defs_[name];
        if (slot) diags_.add(Level::Warn, "duplicate definition " + std::string(name) + " (also in " + slot->file->path + "), the last one counts", rel, line);
        slot = d.get();
        store_.push_back(std::move(d));
    };
    while (tk.next(t)) {
        switch (t.type) {
            case pdx::Token::Open:
            case pdx::Token::Param:
                if (depth == 0) {
                    if (op && haveLast) { name = last.text; pos = last.pos; line = last.line; id = {}; idState = 0; }
                    else { name = {}; }
                }
                ++depth;
                haveLast = op = false;
                break;
            case pdx::Token::Close:
                if (depth == 0) { diags_.add(Level::Warn, "surplus closing bracket", rel, t.line); break; }
                if (--depth == 0 && !name.empty()) finish();
                haveLast = op = false;
                break;
            case pdx::Token::Op:
                op = true;
                if (depth == 1 && idState == 1) idState = 2;
                break;
            case pdx::Token::Text:
                if (depth == 1) {
                    if (idState == 2 && id.empty()) { id = t.text; idState = 3; }
                    else if (idState < 2) idState = t.text == "id" ? 1 : 0;
                }
                if (depth == 0) { last = t; haveLast = true; op = false; }
                break;
        }
    }
    if (depth > 0) {
        diags_.add(Level::Warn, "missing closing bracket at the end of the file", rel, tk.line());
        if (!name.empty()) finish();
    }
    sources_.push_back(std::move(file));
}

Def& Library::body(Def& d) {
    if (!d.parsed) {
        d.parsed = true;
        pdx::Tokens tk(d.file->text, d.pos, d.line);
        pdx::Block root;
        pdx::parseTokens(*d.file, tk, root, true, diags_);
        if (!root.empty() && root[0].block) d.body = std::move(*root[0].block);
        // several statements in a scripted trigger belong together (the build adds the AND, except in 00-triggers.txt)
    }
    return d;
}

Event* Library::event(std::string_view id) {
    auto it = events_.find(id);
    if (it == events_.end()) return nullptr;
    Event& e = *it->second;
    if (!e.parsed) {
        e.parsed = true;
        pdx::Tokens tk(e.file->text, e.pos, e.line);
        pdx::Block* root = e.file->newBlock();
        pdx::parseTokens(*e.file, tk, *root, true, diags_);
        e.node = root->empty() ? nullptr : &(*root)[0];
    }
    return &e;
}

std::string_view Library::subst(std::string_view text, const Env& env) {
    if (env.empty() || text.find('$') == std::string_view::npos) return text;
    std::string s(text), pat;
    bool changed = false;
    for (const Arg& a : env) {
        pat = "$" + strings.name(a.name) + "$";
        const std::string& v = strings.name(a.value);
        for (size_t i = 0; (i = s.find(pat, i)) != std::string::npos; i += v.size()) { s.replace(i, pat.size(), v); changed = true; }
        if (s.size() > 100000) throw Fatal("an argument grows without limit: " + s.substr(0, 60));
    }
    if (!changed) return text;
    return strings.name(strings.intern(s));
}

void Library::blockText(const pdx::Block& b, const Env& env, std::string& out) {
    out += "{ ";
    for (const auto& n : b) {
        if (!n.key.empty()) {
            if (n.op == '[') { out += "[[" + std::string(n.key) + "] "; }
            else { out += subst(n.key, env); out += n.op == 'l' ? " <= " : n.op == 'g' ? " >= " : n.op == '<' ? " < " : n.op == '>' ? " > " : n.op == 'n' ? " != " : " = "; }
        }
        if (n.block) blockText(*n.block, env, out);
        else {
            if (n.quoted) out += '"';
            out += subst(n.text, env);
            if (n.quoted) out += '"';
        }
        out += ' ';
    }
    out += '}';
}

Env Library::args(const pdx::Node& call, const Env& env) {
    Env r;
    if (!call.block) return r;
    auto add = [&](auto&& self, const pdx::Block& b) -> void {
        for (const auto& n : b) {
            if (n.op == '[' && n.block) {                                    // [[p] ... ] around arguments
                if (has(env, n.key, strings)) self(self, *n.block);
                continue;
            }
            if (n.key.empty()) continue;
            Id v;
            if (n.block) { std::string t; blockText(*n.block, env, t); v = strings.intern(t); }
            else if (n.quoted) v = strings.intern('"' + std::string(subst(n.text, env)) + '"');
            else v = strings.intern(subst(n.text, env));
            r.push_back({strings.intern(subst(n.key, env)), v});
        }
    };
    add(add, *call.block);
    return r;
}

const pdx::Block& Library::textBlock(std::string_view text) {
    auto it = textBlocks_.find(text);
    if (it == textBlocks_.end()) {
        auto f = pdx::parse("(argument)", std::string(text), diags_);
        const std::string_view key = strings.name(strings.intern(text));
        it = textBlocks_.emplace(key, std::move(f)).first;
    }
    const pdx::Block& r = it->second->root;
    if (r.size() == 1 && r[0].key.empty() && r[0].block) return *r[0].block;
    return r;
}

bool Library::has(const Env& env, std::string_view name, const Interner& strings) {
    return std::any_of(env.begin(), env.end(), [&](const Arg& a) { return strings.name(a.name) == name; });
}

std::unordered_map<std::string, std::string> Library::keys() const {
    std::unordered_map<std::string, std::string> r;
    if (!files_.exists("keys.txt")) return r;
    const std::string s = files_.read("keys.txt");
    size_t i = 0;
    auto trim = [](std::string_view v) {
        while (!v.empty() && (v.front() == ' ' || v.front() == '\t' || v.front() == '\r')) v.remove_prefix(1);
        while (!v.empty() && (v.back() == ' ' || v.back() == '\t' || v.back() == '\r')) v.remove_suffix(1);
        return v;
    };
    while (i < s.size()) {
        const size_t e = std::min(s.find('\n', i), s.size());
        const std::string_view line(s.data() + i, e - i);
        i = e + 1;
        if (!line.empty() && line[0] == '#') continue;
        const size_t c = line.find(':');
        if (c == std::string_view::npos) continue;
        const auto k = trim(line.substr(0, c)), v = trim(line.substr(c + 1));
        if (!k.empty() && !v.empty()) r.emplace(std::string(k), std::string(v));
    }
    return r;
}

}  // namespace simlab
