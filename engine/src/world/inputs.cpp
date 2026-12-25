#include "inputs.hpp"

#include "files.hpp"

namespace world {

namespace {

// Minimal JSON reader: calls back per value, numbers stay text (no floating point anywhere).
struct Json {
    std::string_view t; const std::string& name; size_t p = 0; int depth = 0;
    [[noreturn]] void fail(const std::string& m) {
        int line = 1;
        for (size_t i = 0; i < p && i < t.size(); ++i) line += t[i] == '\n';
        throw Error(name + ":" + std::to_string(line) + ": " + m);
    }
    void ws() { while (p < t.size() && (t[p] == ' ' || t[p] == '\n' || t[p] == '\r' || t[p] == '\t')) ++p; }
    char peek() { ws(); return p < t.size() ? t[p] : '\0'; }
    bool take(char c) { if (peek() != c) return false; ++p; return true; }
    void need(char c) { if (!take(c)) fail(std::string("expected '") + c + "'"); }
    std::string str() {
        need('"');
        std::string o;
        while (p < t.size() && t[p] != '"') {
            char c = t[p++];
            if (c == '\\' && p < t.size()) {
                c = t[p++];
                switch (c) {
                    case 'n': c = '\n'; break; case 't': c = '\t'; break; case 'r': c = '\r'; break;
                    case 'u': p += 4; c = '?'; break;           // only names are read: ASCII
                    default: break;
                }
            }
            o += c;
        }
        if (p >= t.size()) fail("text without an end");
        ++p;
        return o;
    }
    std::string_view num() {
        ws(); size_t b = p;
        while (p < t.size() && ((t[p] >= '0' && t[p] <= '9') || t[p] == '-' || t[p] == '+' || t[p] == '.')) ++p;
        if (p == b) fail("expected a number");
        return t.substr(b, p - b);
    }
    int32_t fx() { bool ok; int32_t v = fixed(num(), &ok); if (!ok) fail("bad number"); return v; }
    int integer() { int v; if (!whole(num(), v)) fail("expected a whole number"); return v; }
    template <class F> void object(F f) {                       // f(key) must consume the value
        need('{');
        if (++depth > 50) fail("nested too deep");
        if (!take('}')) { do { std::string k = str(); need(':'); f(k); } while (take(',')); need('}'); }
        --depth;
    }
    template <class F> void array(F f) {
        need('[');
        if (++depth > 50) fail("nested too deep");
        if (!take(']')) { do f(); while (take(',')); need(']'); }
        --depth;
    }
    void skip() {
        char c = peek();
        if (c == '{') object([&](const std::string&) { skip(); });
        else if (c == '[') array([&] { skip(); });
        else if (c == '"') str();
        else { size_t b = p; while (p < t.size() && t[p] != ',' && t[p] != '}' && t[p] != ']' && t[p] != '\n') ++p; if (p == b) fail("expected a value"); }
    }
};

}  // namespace

void Inputs::merge(std::string_view text, const std::string& name) {
    Json j{text, name};
    auto skill = [&](const std::string& tag) { int v = j.integer(); if (v < 0 || v > 6) j.fail("skill of " + tag + " is not 0 to 6"); return v; };
    j.object([&](const std::string& part) {
        if (part == "rulers") j.object([&](const std::string& tag) {
            RulerInput& r = rulers[tag];
            j.object([&](const std::string& k) {
                if (k == "adm") r.adm = skill(tag);
                else if (k == "dip") r.dip = skill(tag);
                else if (k == "mil") r.mil = skill(tag);
                else if (k == "personalities") { r.has_personalities = true; r.personalities.clear(); j.array([&] { r.personalities.push_back(j.str()); }); }
                else j.fail("unknown ruler field " + k);
            });
        });
        else if (part == "ai") j.object([&](const std::string& tag) { ai[tag] = j.str(); });
        else if (part == "top_faction") j.object([&](const std::string& tag) { top_faction[tag] = j.str(); });
        else if (part == "rivals") j.object([&](const std::string& tag) { auto& v = rivals[tag]; v.clear(); j.array([&] { v.push_back(j.str()); }); });
        else if (part == "opinion_ai") {
            opinion_ai.clear();
            j.object([&](const std::string& tag) { j.object([&](const std::string& other) { auto& v = opinion_ai[tag][other]; j.array([&] { v.push_back(j.fx()); }); }); });
        }
        else if (part == "rival_pool") {
            rival_pool.clear();
            j.object([&](const std::string& tag) {
                if (tag == "games") { rival_games = std::max(1, j.integer()); return; }
                j.object([&](const std::string& other) { rival_pool[tag][other] = j.integer(); });
            });
        }
        else if (part == "trade_top") j.object([&](const std::string& node) { trade_top[node] = j.str(); });
        else if (part == "average_autonomy" || part == "average_autonomy_fixed") j.object([&](const std::string&) { j.fx(); });   // older files: computed now
        else if (part == "modifiers") j.object([&](const std::string& tag) { j.object([&](const std::string& key) { modifiers[tag][key] = j.fx(); }); });
        else if (part == "power_projection") j.object([&](const std::string& tag) { power_projection[tag] = j.fx(); });
        else if (part == "army_size") j.object([&](const std::string& tag) { army_size[tag] = j.integer(); });
        else if (part == "capitals") j.object([&](const std::string& tag) { capitals[tag] = j.integer(); });
        else if (part == "cultures_dropped") j.object([&](const std::string& tag) { cultures_dropped[tag] = j.integer(); });
        else if (part == "islands") j.array([&] { islands.insert(j.integer()); });
        else if (part == "terrain") j.object([&](const std::string& id) { int i; if (!whole(id, i)) j.fail("province id expected"); terrain[i] = j.str(); });
        else if (part == "threatened") j.array([&] { threatened.insert(j.str()); });
        else if (part == "opinion_table") j.object([&](const std::string& a) { j.object([&](const std::string& b) { opinion_table[{a, b}] = j.fx(); }); });
        else if (part == "opinions") j.object([&](const std::string& a) { j.object([&](const std::string& b) { opinions[{a, b}] = j.fx(); }); });
        else if (part == "countries") j.object([&](const std::string& tag) {
            j.object([&](const std::string& k) {
                if (k == "rank") rank[tag] = j.integer();
                else if (k == "corruption") corruption[tag] = j.fx();
                else if (k == "stability") stability[tag] = j.fx();
                else if (k == "legitimacy") legitimacy[tag] = j.fx();
                else if (k == "absolutism") absolutism[tag] = j.fx();
                else j.fail("unknown country field " + k);
            });
        });
        else if (part == "about") j.skip();
        else j.fail("unknown part \"" + part + "\"");
    });
    if (j.peek()) j.fail("text after the end");
}

const Inputs& shipped_inputs() {
    static const Inputs in = [] {
        std::string t;
        for (const char* const* p = default_inputs; *p; ++p) t += *p;
        Inputs i; i.merge(t, "shipped inputs");
        return i;
    }();
    return in;
}

}  // namespace world
