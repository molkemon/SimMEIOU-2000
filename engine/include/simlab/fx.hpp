// Fixed point numbers of the game: a signed 32-bit count of thousandths. Integer arithmetic only.
// The rules (what wraps, what saturates, what truncates) are described in docs/recon/A-semantics.md, section 3.
#pragma once
#include <cstdint>
#include <limits>
#include <string>
#include <string_view>

namespace simlab {

using Fx = int32_t;
inline constexpr Fx FX_ONE = 1000;
inline constexpr Fx FX_MAX = std::numeric_limits<int32_t>::max();
inline constexpr Fx FX_MIN = std::numeric_limits<int32_t>::min();

namespace fx {

constexpr int32_t wrap(int64_t x) { return static_cast<int32_t>(static_cast<uint32_t>(static_cast<uint64_t>(x))); }

constexpr int32_t sat(int32_t a, int32_t b, int32_t r) {
    if (a == 0 || b == 0) return r;
    if ((a > 0) == (b > 0)) return r < 0 ? FX_MAX : r;
    return r > 0 ? FX_MIN : r;
}
constexpr Fx mul(Fx a, Fx b) { return sat(a, b, wrap(static_cast<int64_t>(a) * b / 1000)); }
constexpr Fx div(Fx a, Fx b) {
    if (b == 0) b = 1;
    const int32_t r = wrap(static_cast<int64_t>(a) * 1000 / b);
    return (b > -1000 && b < 1000) ? sat(a, b, r) : r;
}
constexpr Fx add(Fx a, Fx b) {
    const int32_t r = wrap(static_cast<int64_t>(a) + b);
    if (a > 0 && b > 0 && r < 0) return FX_MAX;
    if (a < 0 && b < 0 && r > 0) return FX_MIN;
    return r;
}
constexpr Fx sub(Fx a, Fx b) {
    const int32_t r = wrap(static_cast<int64_t>(a) - b);
    if (a > 0 && b < 0 && r < 0) return FX_MAX;
    if (a < 0 && b > 0 && r > 0) return FX_MIN;
    return r;
}
Fx sqrt(Fx v);                                       // the game's approximate root (within 1 % of the radicand)

// Number of a script literal: integer part, at most three decimals (cut, not rounded), optional sign.
// Returns false when the text is not a number from end to end; `out` still holds what the game would read.
bool parse(std::string_view text, Fx& out);
std::string str(Fx v);                               // shortest decimal text: "12.345", "-0.5", "7"

// 30-bit draw, two steps of the generator (A-semantics 4.5)
constexpr uint32_t draw(uint32_t& s) {
    const uint32_t lo = s * 214013u + 2531011u;
    s = lo * 214013u + 2531011u;
    return (((s >> 16) & 0x7fffu) << 15) | ((lo >> 16) & 0x7fffu);
}

}  // namespace fx
}  // namespace simlab
