#include "app/json.hpp"

#include <cstdlib>

#include "simlab/diag.hpp"

namespace simlab::json {

const Value* Value::get(std::string_view k) const {
    for (size_t i = 0; i < names.size(); ++i) if (names[i] == k) return &items[i];
    return nullptr;
}
std::string Value::str(std::string_view k, const std::string& otherwise) const {
    const Value* v = get(k);
    return v && (v->type == String || v->type == Number) ? v->s : otherwise;
}
int64_t Value::num(std::string_view k, int64_t otherwise) const {
    const Value* v = get(k);
    return v && v->type == Number ? std::strtoll(v->s.c_str(), nullptr, 10) : otherwise;
}
bool Value::flag(std::string_view k, bool otherwise) const {
    const Value* v = get(k);
    return v && v->type == Bool ? v->b : otherwise;
}

namespace {
void utf8(std::string& o, uint32_t c) {
    if (c < 0x80) o += static_cast<char>(c);
    else if (c < 0x800) { o += static_cast<char>(0xc0 | c >> 6); o += static_cast<char>(0x80 | (c & 63)); }
    else if (c < 0x10000) { o += static_cast<char>(0xe0 | c >> 12); o += static_cast<char>(0x80 | (c >> 6 & 63)); o += static_cast<char>(0x80 | (c & 63)); }
    else { o += static_cast<char>(0xf0 | c >> 18); o += static_cast<char>(0x80 | (c >> 12 & 63)); o += static_cast<char>(0x80 | (c >> 6 & 63)); o += static_cast<char>(0x80 | (c & 63)); }
}

struct Reader {
    std::string_view t;
    size_t i = 0;
    int depth = 0;
    [[noreturn]] void bad(const char* why) const { throw Fatal("JSON: " + std::string(why) + " at byte " + std::to_string(i)); }
    void space() { while (i < t.size() && (t[i] == ' ' || t[i] == '\n' || t[i] == '\r' || t[i] == '\t')) ++i; }
    char peek() { space(); if (i >= t.size()) bad("unexpected end"); return t[i]; }
    uint32_t hex() {
        uint32_t v = 0;
        for (int n = 0; n < 4; ++n, ++i) {
            if (i >= t.size()) bad("unexpected end");
            const char c = t[i];
            v = v * 16 + static_cast<uint32_t>(c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : (bad("bad \\u"), 0));
        }
        return v;
    }
    std::string text() {
        std::string r;
        for (++i;; ++i) {
            if (i >= t.size()) bad("open string");
            if (t[i] == '"') { ++i; return r; }
            if (t[i] != '\\') { r += t[i]; continue; }
            if (++i >= t.size()) bad("open string");
            switch (t[i]) {
                case 'n': r += '\n'; break;
                case 't': r += '\t'; break;
                case 'r': r += '\r'; break;
                case 'b': r += '\b'; break;
                case 'f': r += '\f'; break;
                case 'u': {
                    ++i;
                    uint32_t c = hex();
                    if (c >= 0xd800 && c < 0xdc00 && i + 1 < t.size() && t[i] == '\\' && t[i + 1] == 'u') { i += 2; c = 0x10000 + ((c - 0xd800) << 10) + (hex() - 0xdc00); }
                    utf8(r, c);
                    --i;
                    break;
                }
                default: r += t[i];
            }
        }
    }
    Value value() {
        Value v;
        if (++depth > 100) bad("nested too deeply");
        const char c = peek();
        if (c == '{') {
            v.type = Value::Object;
            ++i;
            if (peek() == '}') ++i;
            else for (;;) {
                if (peek() != '"') bad("name expected");
                std::string k = text();
                if (peek() != ':') bad("':' expected");
                ++i;
                v.items.push_back(value());
                v.names.push_back(std::move(k));
                if (peek() == ',') { ++i; continue; }
                if (t[i] != '}') bad("'}' expected");
                ++i;
                break;
            }
        } else if (c == '[') {
            v.type = Value::Array;
            ++i;
            if (peek() == ']') ++i;
            else for (;;) {
                v.items.push_back(value());
                if (peek() == ',') { ++i; continue; }
                if (t[i] != ']') bad("']' expected");
                ++i;
                break;
            }
        } else if (c == '"') { v.type = Value::String; v.s = text(); }
        else if (t.substr(i, 4) == "true") { v.type = Value::Bool; v.b = true; i += 4; }
        else if (t.substr(i, 5) == "false") { v.type = Value::Bool; i += 5; }
        else if (t.substr(i, 4) == "null") i += 4;
        else {
            const size_t s = i;
            while (i < t.size() && ((t[i] >= '0' && t[i] <= '9') || t[i] == '-' || t[i] == '+' || t[i] == '.' || t[i] == 'e' || t[i] == 'E')) ++i;
            if (i == s) bad("value expected");
            v.type = Value::Number;
            v.s = t.substr(s, i - s);
        }
        --depth;
        return v;
    }
};
}  // namespace

Value parse(std::string_view text) {
    Reader r{text};
    Value v = r.value();
    r.space();
    if (r.i != text.size()) r.bad("text after the end");
    return v;
}

std::string quote(std::string_view s) {
    std::string r = "\"";
    for (size_t i = 0; i < s.size(); ++i) {
        const auto c = static_cast<uint8_t>(s[i]);
        if (c == '"' || c == '\\') { r += '\\'; r += static_cast<char>(c); }
        else if (c < 0x20) { static const char* h = "0123456789abcdef"; r += "\\u00"; r += h[c >> 4]; r += h[c & 15]; }
        else if (c < 0x80) r += static_cast<char>(c);
        else {
            const size_t n = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : c >= 0xc2 ? 1 : 0;
            bool ok = n > 0 && i + n < s.size();
            for (size_t k = 1; ok && k <= n; ++k) ok = (static_cast<uint8_t>(s[i + k]) & 0xc0) == 0x80;
            if (ok) { r.append(s.substr(i, n + 1)); i += n; }
            else utf8(r, c);
        }
    }
    return r + "\"";
}

}  // namespace simlab::json
