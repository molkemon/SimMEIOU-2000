// Writes compressed samples; the python side (tests/run_checks.py) and any zlib can unpack them. Here: a small own inflater.
#include <cstdint>
#include <cstdio>
#include <string>

#include "app/zlib.hpp"
#include "app/json.hpp"

namespace {
struct In {
    const std::string& s;
    size_t i = 2;
    int bit = 0;
    int get(int n) {
        int v = 0;
        for (int k = 0; k < n; ++k) { v |= (static_cast<uint8_t>(s[i]) >> bit & 1) << k; if (++bit == 8) { bit = 0; ++i; } }
        return v;
    }
};
struct Tree {
    int count[16] = {}, sym[320] = {};
    Tree(const int* len, int n) {
        for (int i = 0; i < n; ++i) ++count[len[i]];
        count[0] = 0;
        int at[16] = {};
        for (int i = 1; i < 15; ++i) at[i + 1] = at[i] + count[i];
        for (int i = 0; i < n; ++i) if (len[i]) sym[at[len[i]]++] = i;
    }
    int read(In& in) const {
        int code = 0, first = 0, index = 0;
        for (int l = 1; l < 16; ++l) {
            code |= in.get(1);
            if (code - count[l] < first) return sym[index + code - first];
            index += count[l];
            first = (first + count[l]) << 1;
            code <<= 1;
        }
        return -1;
    }
};
std::string inflate(const std::string& z) {
    static const int lb[] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
    static const int lx[] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
    static const int db[] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
    static const int order[] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
    In in{z};
    std::string out;
    for (bool last = false; !last;) {
        last = in.get(1) != 0;
        if (in.get(2) != 2) return "?";
        const int nl = in.get(5) + 257, nd = in.get(5) + 1, nc = in.get(4) + 4;
        int cl[19] = {}, len[320] = {};
        for (int i = 0; i < nc; ++i) cl[order[i]] = in.get(3);
        const Tree ct(cl, 19);
        for (int i = 0; i < nl + nd;) {
            const int s = ct.read(in);
            if (s < 16) { len[i++] = s; continue; }
            const int v = s == 16 ? len[i - 1] : 0;
            for (int n = s == 16 ? 3 + in.get(2) : s == 17 ? 3 + in.get(3) : 11 + in.get(7); n; --n) len[i++] = v;
        }
        const Tree lt(len, nl), dt(len + nl, nd);
        for (int s; (s = lt.read(in)) != 256;) {
            if (s < 0) return "?";
            if (s < 256) { out += static_cast<char>(s); continue; }
            int n = lb[s - 257];
            n += in.get(lx[s - 257]);
            const int d = dt.read(in), bits = d < 2 ? 0 : d / 2 - 1;
            int back = db[d];
            back += in.get(bits);
            for (; n; --n) out += out[out.size() - static_cast<size_t>(back)];
        }
    }
    return out;
}
}  // namespace

int main() {
    int bad = 0;
    uint32_t r = 1;
    const auto rnd = [&] { r = r * 1103515245u + 12345u; return r >> 16; };
    for (const int kind : {0, 1, 2, 3, 4})
        for (const size_t n : {size_t{0}, size_t{1}, size_t{3}, size_t{4}, size_t{300}, size_t{70000}, size_t{400000}}) {
            std::string s;
            for (size_t i = 0; i < n; ++i)
                s += static_cast<char>(kind == 0 ? 0 : kind == 1 ? rnd() : kind == 2 ? rnd() % 3 : kind == 3 ? (i % 4 ? 0 : rnd() % 50) : (rnd() % 200 ? 7 : rnd()));
            const std::string z = simlab::zlibCompress(s);
            if (inflate(z) != s) { ++bad; std::printf("kind %d size %zu: does not unpack\n", kind, n); }
            if (n == 400000) std::printf("kind %d: %zu -> %zu\n", kind, n, z.size());
        }
    const auto j = simlab::json::parse(R"({"a": [1, -2.5e3, "x\u00e9\n"], "b": {"c": true}, "d": null})");
    if (j.get("a")->items.size() != 3 || j.get("a")->items[2].s != "x\xc3\xa9\n" || !j.get("b")->flag("c")) { ++bad; std::puts("json"); }
    if (simlab::json::quote("a\"\n\xe9\xc3\xa9") != "\"a\\\"\\u000a\xc3\xa9\xc3\xa9\"") { ++bad; std::puts("quote"); }
    std::puts(bad ? "zlib, json: FAILED" : "zlib, json: ok");
    return bad != 0;
}
