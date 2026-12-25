#include "front/tokens.hpp"

#include <algorithm>
#include <array>
#include <cstring>

namespace simlab::pdx {

namespace {
enum : uint8_t { Plain, Space, Quote, Punct };
constexpr std::array<uint8_t, 256> classes() {
    std::array<uint8_t, 256> t{};
    for (char c : {' ', '\t', '\r', '\f', '\v', '\x1c', '\x1d', '\x1e', '\x1f'}) t[static_cast<uint8_t>(c)] = Space;
    t[0x85] = t[0xa0] = Space;                       // what Python's str.split() takes as white space in Latin-1
    t['"'] = Quote;
    for (char c : {'{', '}', ']', '^', '<', '>', '=', '!', '['}) t[static_cast<uint8_t>(c)] = Punct;
    return t;
}
constexpr auto CLASS = classes();
bool word(char c) { return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_' || c == '&' || c == '$' || static_cast<uint8_t>(c) >= 0xc0; }
}  // namespace

Tokens::Tokens(const std::string& text, int32_t pos, int32_t line) : s_(text) {
    int32_t start = pos;
    while (start > 0 && s_[static_cast<size_t>(start) - 1] != '\n') --start;
    eol_ = start - 1;
    line_ = line - 1;
    if (loadLine()) p_ = std::max(p_, pos);
}

bool Tokens::loadLine() {
    const int32_t n = static_cast<int32_t>(s_.size());
    if (eol_ >= n) { p_ = end_ = n; return false; }
    p_ = eol_ + 1;
    const void* q = std::memchr(s_.data() + p_, '\n', static_cast<size_t>(n - p_));
    eol_ = q ? static_cast<int32_t>(static_cast<const char*>(q) - s_.data()) : n;
    end_ = eol_;
    ++line_;
    loneQuote_ = -1;
    const char* b = s_.data();
    const auto* hash = static_cast<const char*>(std::memchr(b + p_, '#', static_cast<size_t>(end_ - p_)));
    const auto* quote = static_cast<const char*>(std::memchr(b + p_, '"', static_cast<size_t>(end_ - p_)));
    if (hash && !quote) end_ = static_cast<int32_t>(hash - b);
    else if (quote) {
        if (hash && std::count(hash, b + end_, '"') >= 2) end_ = static_cast<int32_t>(hash - b);
        for (int32_t i = p_; i < end_; ++i) {        // pair the quotes; a `#` outside of them ends the line
            if (b[i] == '#') { end_ = i; break; }
            if (b[i] != '"') continue;
            const auto* e = static_cast<const char*>(std::memchr(b + i + 1, '"', static_cast<size_t>(end_ - i - 1)));
            if (!e) {
                loneQuote_ = i;
                if (const auto* h = static_cast<const char*>(std::memchr(b + i, '#', static_cast<size_t>(end_ - i)))) end_ = static_cast<int32_t>(h - b);
                break;
            }
            i = static_cast<int32_t>(e - b);
        }
    }
    return true;
}

bool Tokens::next(Token& t) {
    const char* b = s_.data();
    for (;;) {
        while (p_ < end_ && CLASS[static_cast<uint8_t>(b[p_])] == Space) ++p_;
        if (p_ < end_) break;
        if (!loadLine()) return false;
    }
    t.line = line_;
    t.pos = p_;
    t.quoted = false;
    const char c = b[p_];
    if (c == '"' && p_ != loneQuote_) {
        const auto* e = static_cast<const char*>(std::memchr(b + p_ + 1, '"', static_cast<size_t>(end_ - p_ - 1)));
        const int32_t q = static_cast<int32_t>(e - b);
        t.type = Token::Text;
        t.quoted = true;
        t.text = std::string_view(b + p_ + 1, static_cast<size_t>(q - p_ - 1));
        p_ = q + 1;
        return true;
    }
    switch (c) {
        case '{': t.type = Token::Open; ++p_; return true;
        case '}': case ']': case '^': t.type = Token::Close; ++p_; return true;
        case '=': case '<': case '>': case '!': {
            int32_t q = p_;
            while (q < end_ && (b[q] == '=' || b[q] == '<' || b[q] == '>' || b[q] == '!')) ++q;
            const std::string_view op(b + p_, static_cast<size_t>(q - p_));
            p_ = q;
            t.type = Token::Op;
            t.text = op;
            t.op = op == "=" ? '=' : op == "<" ? '<' : op == ">" ? '>' : op == "<=" ? 'l' : op == ">=" ? 'g' : op == "!=" ? 'n' : op == "==" ? 'e' : '?';
            return true;
        }
        case '[':
            if (p_ + 1 < end_ && b[p_ + 1] == '[') {
                int32_t q = p_ + 2;
                while (q < end_ && word(b[q])) ++q;
                if (q < end_ && b[q] == ']') {
                    t.type = Token::Param;
                    t.text = std::string_view(b + p_ + 2, static_cast<size_t>(q - p_ - 2));
                    p_ = q + 1;
                    return true;
                }
            }
            break;
        default: break;
    }
    int32_t q = p_ + 1;
    while (q < end_) {
        const uint8_t k = CLASS[static_cast<uint8_t>(b[q])];
        if (k == Plain) { ++q; continue; }
        if (k == Quote && q == loneQuote_) { ++q; continue; }
        if (k == Punct && b[q] == '[' && !(q + 1 < end_ && b[q + 1] == '[')) { ++q; continue; }
        break;
    }
    t.type = Token::Text;
    t.text = std::string_view(b + p_, static_cast<size_t>(q - p_));
    p_ = q;
    return true;
}

}  // namespace simlab::pdx
