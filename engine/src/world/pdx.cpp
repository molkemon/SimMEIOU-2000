#include "pdx.hpp"

namespace world {

static inline bool space(unsigned char c) { return (c >= 9 && c <= 13) || (c >= 28 && c <= 32) || c == 0xA0; }
static inline bool special(unsigned char c) {
    return c == '{' || c == '}' || c == '=' || c == '<' || c == '>' || c == '!' || c == '"' || c == '#';
}

namespace {
struct Lexer {
    const std::string& t;
    size_t p = 0;
    // returns false at the end; op = true for = < > <= >= !=
    bool next(std::string_view& tok, bool& op, bool& quoted) {
        op = quoted = false;
        const size_t n = t.size();
        while (p < n) {
            unsigned char c = (unsigned char)t[p];
            if (space(c)) { ++p; continue; }
            if (c == '#') { while (p < n && t[p] != '\n') ++p; continue; }
            if (c == '"') {
                size_t e = t.find('"', p + 1);
                if (e == std::string::npos) { ++p; continue; }
                tok = std::string_view(t).substr(p + 1, e - p - 1); p = e + 1; quoted = true;
                return true;
            }
            if (c == '{' || c == '}') { tok = std::string_view(t).substr(p++, 1); return true; }
            if (c == '=' || c == '<' || c == '>' || c == '!') {
                if (c != '=' && p + 1 < n && t[p + 1] == '=') { tok = std::string_view(t).substr(p, 2); p += 2; op = true; return true; }
                if (c == '!') { ++p; continue; }
                tok = std::string_view(t).substr(p++, 1); op = true;
                return true;
            }
            size_t b = p;
            while (p < n && !space((unsigned char)t[p]) && !special((unsigned char)t[p])) ++p;
            tok = std::string_view(t).substr(b, p - b);
            return true;
        }
        return false;
    }
};
bool brace(std::string_view s, bool quoted, char c) { return !quoted && s.size() == 1 && s[0] == c; }
}  // namespace

void Doc::parse() {
    if (text_.size() >= 3 && (unsigned char)text_[0] == 0xEF && (unsigned char)text_[1] == 0xBB && (unsigned char)text_[2] == 0xBF)
        text_[0] = text_[1] = text_[2] = ' ';
    nodes_.clear();
    nodes_.reserve(text_.size() / 12 + 2);
    nodes_.emplace_back();                         // 0 = the file itself; also "none"
    nodes_[0].block = true;
    struct Open { uint32_t node, last; };
    std::vector<Open> st{{0, 0}};
    auto add = [&](Node x) {
        uint32_t i = (uint32_t)nodes_.size();
        nodes_.push_back(x);
        Open& o = st.back();
        if (o.last) nodes_[o.last].next = i; else nodes_[o.node].first = i;
        o.last = i;
        return i;
    };
    Lexer lx{text_};
    std::string_view a; bool op, q;
    bool have = lx.next(a, op, q);
    while (have) {
        if (brace(a, q, '}')) { if (st.size() > 1) st.pop_back(); have = lx.next(a, op, q); continue; }
        if (brace(a, q, '{')) {
            Node x; x.block = true;
            st.push_back({add(x), 0});
            have = lx.next(a, op, q); continue;
        }
        std::string_view key = a;
        have = lx.next(a, op, q);
        if (have && op) {
            have = lx.next(a, op, q);
            if (!have) break;
            Node x; x.key = key; x.has_key = true;
            if (brace(a, q, '{')) { x.block = true; st.push_back({add(x), 0}); }
            else if (brace(a, q, '}')) { if (st.size() > 1) st.pop_back(); }
            else { x.val = a; add(x); }
            have = lx.next(a, op, q);
        } else {
            Node x; x.val = key; add(x);
        }
    }
}

const Node* Block::find(std::string_view key) const {
    if (base_) for (const Node& n : *this) if (n.has_key && n.key == key) return &n;
    return nullptr;
}
std::string_view Block::get(std::string_view key, std::string_view def) const {
    const Node* n = find(key);
    return n && !n->block ? n->val : def;
}
Block Block::sub(std::string_view key) const {
    const Node* n = find(key);
    return n ? of(*n) : Block();
}
std::vector<std::string_view> Block::items() const {
    std::vector<std::string_view> o;
    if (base_) for (const Node& n : *this) if (!n.has_key && !n.block) o.push_back(n.val);
    return o;
}
std::vector<int> Block::ints() const {
    std::vector<int> o; int v;
    if (base_) for (const Node& n : *this) if (!n.has_key && !n.block && whole(n.val, v)) o.push_back(v);
    return o;
}

int32_t fixed(std::string_view s, bool* ok) {
    size_t i = 0; bool neg = false;
    if (i < s.size() && (s[i] == '-' || s[i] == '+')) neg = s[i++] == '-';
    int64_t v = 0;
    while (i < s.size() && s[i] >= '0' && s[i] <= '9') { v = v * 10 + (s[i++] - '0'); if (v > 9000000000000LL) v = 9000000000000LL; }
    v *= 1000;
    if (i < s.size() && s[i] == '.') {
        ++i;
        for (int k = 100; i < s.size() && s[i] >= '0' && s[i] <= '9'; ++i) { v += k * (s[i] - '0'); k /= 10; }
    }
    if (ok) *ok = i == s.size();
    if (neg) v = -v;
    return v > INT32_MAX ? INT32_MAX : v < INT32_MIN ? INT32_MIN : (int32_t)v;
}
bool whole(std::string_view s, int& out) {
    size_t i = 0; bool neg = false;
    if (!s.empty() && s[0] == '-') { neg = true; i = 1; }
    if (i == s.size() || s.size() - i > 9) return false;
    int v = 0;
    for (; i < s.size(); ++i) { if (s[i] < '0' || s[i] > '9') return false; v = v * 10 + (s[i] - '0'); }
    out = neg ? -v : v;
    return true;
}
bool digits(std::string_view s) {
    if (s.empty()) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    return true;
}
bool parse_date(std::string_view s, Date& o) {
    size_t a = s.find('.'); if (a == std::string_view::npos) return false;
    size_t b = s.find('.', a + 1); if (b == std::string_view::npos) return false;
    auto mm = s.substr(a + 1, b - a - 1), dd = s.substr(b + 1);
    size_t n = 0;                                      // the game takes the digits it finds: "450.1.l" is a date
    while (n < dd.size() && dd[n] >= '0' && dd[n] <= '9') ++n;
    o.d = 0;
    return whole(s.substr(0, a), o.y) && digits(mm) && whole(mm, o.m) && dd.find('.') == std::string_view::npos && !dd.empty() && (n == 0 || whole(dd.substr(0, n), o.d));
}
bool is_zero_number(std::string_view s) {
    for (char c : s) if (c >= '1' && c <= '9') return false;
    return true;
}

std::string to_utf8(std::string_view s) {
    static const uint16_t hi[32] = {0x20AC, 0xFFFD, 0x201A, 0x0192, 0x201E, 0x2026, 0x2020, 0x2021, 0x02C6, 0x2030, 0x0160, 0x2039, 0x0152, 0xFFFD, 0x017D, 0xFFFD,
                                    0xFFFD, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2013, 0x2014, 0x02DC, 0x2122, 0x0161, 0x203A, 0x0153, 0xFFFD, 0x017E, 0x0178};
    std::string o; o.reserve(s.size());
    for (unsigned char c : s) {
        unsigned u = c < 0x80 || c >= 0xA0 ? c : hi[c - 0x80];
        if (u < 0x80) o += (char)u;
        else if (u < 0x800) { o += (char)(0xC0 | u >> 6); o += (char)(0x80 | (u & 63)); }
        else { o += (char)(0xE0 | u >> 12); o += (char)(0x80 | ((u >> 6) & 63)); o += (char)(0x80 | (u & 63)); }
    }
    return o;
}
std::string json_string(std::string_view s) {
    static const char* hex = "0123456789abcdef";
    std::string u = to_utf8(s), o = "\"";
    for (char ch : u) {
        unsigned char c = (unsigned char)ch;
        if (c == '"' || c == '\\') { o += '\\'; o += ch; }
        else if (c < 32) { o += "\\u00"; o += hex[c >> 4]; o += hex[c & 15]; }
        else o += ch;
    }
    return o += '"';
}
std::string node_json(const Block& parent, const Node& n) {
    if (!n.block) return json_string(n.val);
    std::string o = "[";
    Block b = parent.of(n);
    for (const Node& c : b) {
        if (o.size() > 1) o += ',';
        o += '['; o += c.has_key ? json_string(c.key) : "null"; o += ','; o += node_json(b, c); o += ']';
    }
    return o += ']';
}

}  // namespace world
