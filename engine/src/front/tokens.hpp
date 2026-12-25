// Tokens exactly as MEIOU's build script cuts them: line by line, a `#` with a quoted string behind it cuts the line,
// then quoted strings are taken out, then `#` starts a comment.
#pragma once
#include <cstdint>
#include <string>
#include <string_view>

#include "simlab/pdx.hpp"

namespace simlab::pdx {

struct Token {
    enum Type : uint8_t { Text, Op, Open, Close, Param } type = Text;
    char op = '=';
    bool quoted = false;
    int32_t line = 0, pos = 0;
    std::string_view text;                           // without quotes; for Param the name in [[name]
};

class Tokens {
public:
    explicit Tokens(const std::string& text, int32_t pos = 0, int32_t line = 1);     // pos may be in the middle of a line
    bool next(Token& t);
    int32_t line() const { return line_; }

private:
    bool loadLine();
    const std::string& s_;
    int32_t p_ = 0, end_ = 0, eol_ = 0, line_ = 0;   // cursor, end of the text part of this line, end of the line
    int32_t loneQuote_ = -1;                         // a quote without partner is an ordinary character
};

void indexLines(File& f);
// single: stop after the first complete `key = value` / `key = { }` at the top level
void parseTokens(File& f, Tokens& tk, Block& root, bool single, Diags& diags);

}  // namespace simlab::pdx
