#include "simlab/fx.hpp"

#include <algorithm>

namespace simlab::fx {

Fx sqrt(Fx v) {
    if (v <= 0) return 0;
    int32_t g = static_cast<int32_t>(std::min<int64_t>(static_cast<int64_t>(v) * 1000 / 2000, 100000));
    if (g == 0) g = v;
    const int32_t eps = static_cast<int32_t>(static_cast<int64_t>(v) * 10 / 1000);
    for (;;) {
        const int32_t diff = wrap(static_cast<int64_t>(wrap(static_cast<int64_t>(g) * g / 1000)) - v);
        const int32_t step = g ? wrap(static_cast<int64_t>(diff) * 1000 / (2 * static_cast<int64_t>(g))) : -1;
        g = wrap(static_cast<int64_t>(g) - step);    // the last step still counts
        if (!((diff > eps || diff < -eps) && step != 0)) return g;
    }
}

bool parse(std::string_view s, Fx& out) {
    size_t i = 0;
    bool neg = false;
    if (i < s.size() && (s[i] == '-' || s[i] == '+')) neg = s[i++] == '-';
    int64_t whole = 0;
    size_t digits = 0;
    for (; i < s.size() && s[i] >= '0' && s[i] <= '9'; ++i, ++digits)
        if (whole < (int64_t{1} << 40)) whole = whole * 10 + (s[i] - '0');
    int64_t frac = 0;
    if (i < s.size() && s[i] == '.') {
        int n = 0;
        for (++i; i < s.size() && s[i] >= '0' && s[i] <= '9'; ++i, ++digits)
            if (n < 3) { frac = frac * 10 + (s[i] - '0'); ++n; }
        for (; n < 3; ++n) frac *= 10;
    }
    const int64_t v = whole * 1000 + frac;
    out = wrap(neg ? -v : v);
    return digits > 0 && i == s.size();
}

std::string str(Fx v) {
    const int64_t a = v < 0 ? -static_cast<int64_t>(v) : v;
    std::string r = v < 0 ? "-" : "";
    r += std::to_string(a / 1000);
    int f = static_cast<int>(a % 1000);
    if (f) {
        char d[4] = {'.', static_cast<char>('0' + f / 100), static_cast<char>('0' + f / 10 % 10), static_cast<char>('0' + f % 10)};
        size_t n = 4;
        while (d[n - 1] == '0') --n;
        r.append(d, n);
    }
    return r;
}

}  // namespace simlab::fx
