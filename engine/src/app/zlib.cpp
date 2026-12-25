#include "app/zlib.hpp"

#include <algorithm>
#include <array>
#include <utility>
#include <vector>

namespace simlab {

namespace {

constexpr std::array<uint16_t, 29> LEN_BASE = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
constexpr std::array<uint8_t, 29> LEN_BITS = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
constexpr std::array<uint16_t, 30> DIST_BASE = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
constexpr std::array<uint8_t, 30> DIST_BITS = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};

int lenCode(int len) { return static_cast<int>(std::upper_bound(LEN_BASE.begin(), LEN_BASE.end(), len) - LEN_BASE.begin()) - 1; }
int distCode(int d) { return static_cast<int>(std::upper_bound(DIST_BASE.begin(), DIST_BASE.end(), d) - DIST_BASE.begin()) - 1; }

struct Bits {
    std::string out;
    uint64_t acc = 0;
    int n = 0;
    void put(uint32_t v, int bits) {
        acc |= static_cast<uint64_t>(v) << n;
        for (n += bits; n >= 8; n -= 8, acc >>= 8) out += static_cast<char>(acc & 0xff);
    }
    void flush() { if (n > 0) out += static_cast<char>(acc & 0xff); acc = 0; n = 0; }
};

// code lengths of at most `limit` bits: plain Huffman, the counts are flattened until the depth fits
std::vector<uint8_t> lengths(std::vector<uint32_t> freq, int limit) {
    const size_t n = freq.size();
    std::vector<uint8_t> len(n, 0);
    for (;;) {
        std::vector<std::pair<uint64_t, int>> heap;  // weight, node
        std::vector<int> parent(n, -1);
        for (size_t i = 0; i < n; ++i) if (freq[i]) heap.emplace_back(freq[i], static_cast<int>(i));
        if (heap.empty()) return len;
        if (heap.size() == 1) { len[static_cast<size_t>(heap[0].second)] = 1; return len; }
        const auto cmp = [](const auto& a, const auto& b) { return a > b; };
        std::make_heap(heap.begin(), heap.end(), cmp);
        while (heap.size() > 1) {
            std::pop_heap(heap.begin(), heap.end(), cmp);
            const auto a = heap.back(); heap.pop_back();
            std::pop_heap(heap.begin(), heap.end(), cmp);
            const auto b = heap.back(); heap.pop_back();
            const int node = static_cast<int>(parent.size());
            parent.push_back(-1);
            parent[static_cast<size_t>(a.second)] = parent[static_cast<size_t>(b.second)] = node;
            heap.emplace_back(a.first + b.first, node);
            std::push_heap(heap.begin(), heap.end(), cmp);
        }
        int most = 0;
        for (size_t i = 0; i < n; ++i) {
            if (!freq[i]) continue;
            int d = 0;
            for (int p = parent[i]; p >= 0; p = parent[static_cast<size_t>(p)]) ++d;
            most = std::max(most, d);
            len[i] = static_cast<uint8_t>(std::min(d, 255));
        }
        if (most <= limit) return len;
        for (auto& f : freq) if (f) f = f / 4 + 1;
    }
}

std::vector<uint16_t> codes(const std::vector<uint8_t>& len) {
    std::array<uint16_t, 17> count{}, next{};
    for (const uint8_t l : len) if (l) ++count[l];
    uint16_t c = 0;
    for (size_t b = 1; b < 16; ++b) { c = static_cast<uint16_t>((c + count[b - 1]) << 1); next[b] = c; }
    std::vector<uint16_t> r(len.size(), 0);
    for (size_t i = 0; i < len.size(); ++i) {
        if (!len[i]) continue;
        uint16_t v = next[len[i]]++, rev = 0;
        for (int b = 0; b < len[i]; ++b, v = static_cast<uint16_t>(v >> 1)) rev = static_cast<uint16_t>(rev << 1 | (v & 1));
        r[i] = rev;                                  // the stream wants the first bit of the code lowest
    }
    return r;
}

struct Sym { uint16_t len; uint16_t dist; };         // dist 0: len is a byte

void block(Bits& b, const std::vector<Sym>& s, bool last) {
    std::vector<uint32_t> lf(286, 0), df(30, 0);
    for (const Sym& x : s) {
        if (!x.dist) ++lf[x.len];
        else { ++lf[static_cast<size_t>(257 + lenCode(x.len))]; ++df[static_cast<size_t>(distCode(x.dist))]; }
    }
    lf[256] = 1;
    if (std::all_of(df.begin(), df.end(), [](uint32_t f) { return f == 0; })) df[0] = 1;
    const auto ll = lengths(lf, 15), dl = lengths(df, 15);
    const auto lc = codes(ll), dc = codes(dl);
    size_t nl = 286, nd = 30;
    while (nl > 257 && !ll[nl - 1]) --nl;
    while (nd > 1 && !dl[nd - 1]) --nd;
    // the two length tables, run-length coded
    std::vector<std::pair<uint8_t, uint8_t>> rle;
    std::vector<uint8_t> all(ll.begin(), ll.begin() + static_cast<std::ptrdiff_t>(nl));
    all.insert(all.end(), dl.begin(), dl.begin() + static_cast<std::ptrdiff_t>(nd));
    for (size_t i = 0; i < all.size();) {
        size_t n = 1;
        while (i + n < all.size() && all[i + n] == all[i]) ++n;
        const uint8_t v = all[i];
        i += n;
        if (v == 0) {
            while (n >= 11) { const size_t k = std::min<size_t>(n, 138); rle.emplace_back(uint8_t{18}, static_cast<uint8_t>(k - 11)); n -= k; }
            if (n >= 3) { rle.emplace_back(uint8_t{17}, static_cast<uint8_t>(n - 3)); n = 0; }
        } else {
            rle.emplace_back(v, uint8_t{0});
            --n;
            while (n >= 3) { const size_t k = std::min<size_t>(n, 6); rle.emplace_back(uint8_t{16}, static_cast<uint8_t>(k - 3)); n -= k; }
        }
        for (; n; --n) rle.emplace_back(v, uint8_t{0});
    }
    std::vector<uint32_t> cf(19, 0);
    for (const auto& r : rle) ++cf[r.first];
    const auto cl = lengths(cf, 7);
    const auto cc = codes(cl);
    static constexpr std::array<uint8_t, 19> order = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
    size_t nc = 19;
    while (nc > 4 && !cl[order[nc - 1]]) --nc;
    b.put(last ? 1 : 0, 1);
    b.put(2, 2);
    b.put(static_cast<uint32_t>(nl - 257), 5);
    b.put(static_cast<uint32_t>(nd - 1), 5);
    b.put(static_cast<uint32_t>(nc - 4), 4);
    for (size_t i = 0; i < nc; ++i) b.put(cl[order[i]], 3);
    for (const auto& r : rle) {
        b.put(cc[r.first], cl[r.first]);
        if (r.first == 16) b.put(r.second, 2);
        else if (r.first == 17) b.put(r.second, 3);
        else if (r.first == 18) b.put(r.second, 7);
    }
    for (const Sym& x : s) {
        if (!x.dist) { b.put(lc[x.len], ll[x.len]); continue; }
        const auto k = static_cast<size_t>(lenCode(x.len)), d = static_cast<size_t>(distCode(x.dist));
        b.put(lc[257 + k], ll[257 + k]);
        b.put(static_cast<uint32_t>(x.len - LEN_BASE[k]), LEN_BITS[k]);
        b.put(dc[d], dl[d]);
        b.put(static_cast<uint32_t>(x.dist - DIST_BASE[d]), DIST_BITS[d]);
    }
    b.put(lc[256], ll[256]);
}

}  // namespace

std::string zlibCompress(std::string_view data) {
    Bits b;
    b.out = "\x78\x01";
    const auto* p = reinterpret_cast<const uint8_t*>(data.data());
    const size_t n = data.size();
    constexpr int HASH = 15;
    std::vector<int64_t> head(size_t{1} << HASH, -1), prev(32768, -1);
    std::vector<Sym> syms;
    syms.reserve(65536);
    const auto hash = [&](size_t i) { return ((static_cast<uint32_t>(p[i]) | static_cast<uint32_t>(p[i + 1]) << 8 | static_cast<uint32_t>(p[i + 2]) << 16 | static_cast<uint32_t>(p[i + 3]) << 24) * 2654435761u) >> (32 - HASH); };
    const auto insert = [&](size_t i) { const uint32_t h = hash(i); prev[i & 32767] = head[h]; head[h] = static_cast<int64_t>(i); };
    for (size_t i = 0; i < n;) {
        size_t best = 0, dist = 0;
        if (i + 4 <= n) {
            int64_t c = head[hash(i)];
            const size_t most = std::min<size_t>(258, n - i);
            for (int tries = 0; tries < 8 && c >= 0 && i - static_cast<size_t>(c) <= 32768 - 1; ++tries) {
                const auto q = static_cast<size_t>(c);
                size_t k = 0;
                while (k < most && p[q + k] == p[i + k]) ++k;
                if (k > best) { best = k; dist = i - q; if (k == most) break; }
                const int64_t next = prev[q & 32767];
                if (next >= c) break;
                c = next;
            }
        }
        if (best >= 4) {
            syms.push_back({static_cast<uint16_t>(best), static_cast<uint16_t>(dist)});
            const size_t end = i + best;
            const size_t step = best > 32 ? 4 : 1;   // long runs: a few entries are enough
            for (; i < end; i += step) if (i + 4 <= n) insert(i);
            i = end;
        } else {
            syms.push_back({p[i], 0});
            if (i + 4 <= n) insert(i);
            ++i;
        }
        if (syms.size() >= 65000) { block(b, syms, false); syms.clear(); }
    }
    block(b, syms, true);
    b.flush();
    uint32_t s1 = 1, s2 = 0;                         // Adler-32
    for (size_t i = 0; i < n;) {
        const size_t e = std::min(n, i + 5552);
        for (; i < e; ++i) { s1 += p[i]; s2 += s1; }
        s1 %= 65521;
        s2 %= 65521;
    }
    const uint32_t a = s2 << 16 | s1;
    for (int k = 3; k >= 0; --k) b.out += static_cast<char>(a >> (8 * k) & 0xff);
    return std::move(b.out);
}

}  // namespace simlab
