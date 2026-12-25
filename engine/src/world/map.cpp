// map/: provinces, adjacency, ports, groups, terrain (B-start-state.md section 3)
#include <algorithm>
#include <cstring>
#include <future>

#include "start.hpp"

namespace world {

const char* kind_name(Kind k) {
    static const char* n[] = {"land", "wasteland", "sea", "lake", "rnw"};
    return n[(int)k];
}

namespace {

struct Bmp {
    std::string raw; const unsigned char* px = nullptr;
    int w = 0, h = 0, bytes = 0; ptrdiff_t stride = 0;             // px = row 0 = bottom row of the picture
    const unsigned char* row(int y) const { return px + stride * y; }
};
uint32_t le(const std::string& s, size_t at, int n) {
    uint32_t v = 0;
    for (int i = n; i--;) v = v << 8 | (unsigned char)s[at + (size_t)i];
    return v;
}
void read_bmp(const std::string& path, int bits, Bmp& b) {
    b.raw = read_file(path);
    if (b.raw.size() < 54 || b.raw[0] != 'B' || b.raw[1] != 'M') throw Error("not a BMP file: " + path);
    size_t off = le(b.raw, 10, 4);
    b.w = (int32_t)le(b.raw, 18, 4); b.h = (int32_t)le(b.raw, 22, 4);
    if ((int)le(b.raw, 28, 2) != bits || le(b.raw, 30, 4) != 0) throw Error("unsupported BMP format: " + path);
    bool flip = b.h < 0;
    if (flip) b.h = -b.h;
    if (b.w <= 0 || b.h <= 0 || b.w > 1 << 16 || b.h > 1 << 16) throw Error("bad BMP size: " + path);
    b.bytes = bits / 8;
    size_t row = ((size_t)b.w * (size_t)b.bytes + 3) & ~(size_t)3;
    if (off > b.raw.size() || row * (size_t)b.h > b.raw.size() - off) throw Error("BMP file too short: " + path);
    b.px = (const unsigned char*)b.raw.data() + off;
    b.stride = (ptrdiff_t)row;
    if (flip) { b.px += row * (size_t)(b.h - 1); b.stride = -b.stride; }
}

std::vector<std::string_view> lines(std::string_view t) {
    std::vector<std::string_view> o;
    for (size_t p = 0; p < t.size();) {
        size_t e = t.find_first_of("\r\n", p);
        if (e == std::string_view::npos) e = t.size();
        o.push_back(t.substr(p, e - p));
        p = e + (e + 1 < t.size() && t[e] == '\r' && t[e + 1] == '\n' ? 2 : 1);
    }
    return o;
}
std::string_view strip(std::string_view s) {
    auto sp = [](unsigned char c) { return (c >= 9 && c <= 13) || (c >= 28 && c <= 32) || c == 0xA0; };
    while (!s.empty() && sp((unsigned char)s.front())) s.remove_prefix(1);
    while (!s.empty() && sp((unsigned char)s.back())) s.remove_suffix(1);
    return s;
}
std::vector<std::string_view> cells(std::string_view s) {
    std::vector<std::string_view> o;
    for (size_t p = 0;;) {
        size_t e = s.find(';', p);
        o.push_back(strip(s.substr(p, e == std::string_view::npos ? e : e - p)));
        if (e == std::string_view::npos) return o;
        p = e + 1;
    }
}

// name -> whole numbers in file order; numbers = false keeps the words
void group_file(const Files& f, const char* rel, Start& s, Table<std::vector<int>>& out) {
    auto d = f.maybe(rel, s.problems);
    Block r = d->root();
    for (const Node& n : r) if (n.block && n.has_key) {
        std::vector<int> v; int x;
        for (auto w : r.of(n).items()) if (digits(w) && whole(w, x)) v.push_back(x);
        out.put(s.sym(n.key)) = std::move(v);
    }
}
bool contains(const std::vector<int>& v, int x) { return std::find(v.begin(), v.end(), x) != v.end(); }

}  // namespace

void load_map(const Files& f, Start& s) {
    MapData& M = s.map;
    auto dm = f.doc("map/default.map");
    if (!whole(dm->root().get("max_provinces"), M.max_provinces) || M.max_provinces < 2 || M.max_provinces > 32768)
        throw Error("map/default.map: bad max_provinces");
    const int N = M.max_provinces;
    M.sea_starts = dm->root().sub("sea_starts").ints();
    M.lakes = dm->root().sub("lakes").ints();
    std::vector<char> sea(N), lake(N), rnw(N), impass(N);
    auto mark = [&](std::vector<char>& m, const std::vector<int>& v) { for (int i : v) if (i > 0 && i < N) m[(size_t)i] = 1; };
    mark(sea, M.sea_starts); mark(lake, M.lakes); mark(rnw, dm->root().sub("only_used_for_random").ints());
    M.provinces.resize((size_t)N);
    auto P = [&](int i) -> MapProvince& { return M.provinces[(size_t)i]; };
    auto valid = [&](int i) { return i > 0 && i < N; };

    // definition.csv: colour -> id, the first line with a colour counts
    std::unordered_map<uint32_t, int> color;
    color.reserve((size_t)N * 2);
    {
        std::string t = f.text("map/definition.csv");
        bool head = true;
        for (auto l : lines(t)) {
            if (head) { head = false; continue; }
            auto c = cells(l); int id, r, g, b;
            if (c.size() < 5 || !digits(c[0]) || !whole(c[0], id)) continue;
            if (!whole(c[1], r) || !whole(c[2], g) || !whole(c[3], b)) { s.problems["map/definition.csv: line without a colour"]++; continue; }
            if (!valid(id)) { if (id) s.problems["map/definition.csv: id outside max_provinces"]++; continue; }
            P(id).name = std::string(c[4]);
            color.try_emplace((uint32_t)(r << 16 | g << 8 | b), id);
        }
    }

    Bmp pb, tb;
    auto terr = std::async(std::launch::async, [&] { read_bmp(f.one("map/terrain.bmp"), 8, tb); });
    read_bmp(f.one("map/provinces.bmp"), 24, pb);
    terr.get();
    if (pb.w != tb.w || pb.h != tb.h) throw Error("map/provinces.bmp and terrain.bmp differ in size");
    const int w = pb.w, h = pb.h;
    M.width = w; M.height = h;

    std::vector<uint16_t> pid((size_t)w * (size_t)h);
    {   // colour -> id, most pixels repeat the one before
        const size_t bands = 8;
        std::vector<int64_t> unknown(bands);
        parallel(bands, [&](size_t k) {
            int y0 = (int)(h * k / bands), y1 = (int)(h * (k + 1) / bands);
            uint32_t last = 0xffffffff; uint16_t id = 0;
            for (int y = y0; y < y1; ++y) {
                const unsigned char* q = pb.row(y);
                uint16_t* o = &pid[(size_t)y * (size_t)w];
                for (int x = 0; x < w; ++x, q += 3) {
                    uint32_t c = (uint32_t)q[2] << 16 | (uint32_t)q[1] << 8 | q[0];
                    if (c != last) { last = c; auto it = color.find(c); id = it == color.end() ? 0 : (uint16_t)it->second; }
                    unknown[k] += !id;
                    o[x] = id;
                }
            }
        });
        int64_t u = 0;
        for (auto x : unknown) u += x;
        if (u) s.problems["map/provinces.bmp: pixels with an undefined colour"] = (int)u;
    }
    // pixel sums, borders (east and north neighbour, the map wraps around in x)
    std::vector<uint32_t> pairs;
    {
        std::vector<uint64_t> seen((size_t)N * (size_t)N / 64 + 1);
        auto edge = [&](int a, int b) {
            if (a == b || !a || !b) return;
            if (a > b) std::swap(a, b);
            size_t k = (size_t)a * (size_t)N + (size_t)b;
            uint64_t bit = 1ull << (k & 63);
            if (seen[k >> 6] & bit) return;
            seen[k >> 6] |= bit;
            pairs.push_back((uint32_t)a << 16 | (uint32_t)b);
        };
        for (int y = 0; y < h; ++y) {
            const uint16_t* r = &pid[(size_t)y * (size_t)w];
            const uint16_t* up = y + 1 < h ? r + w : nullptr;
            for (int x = 0; x < w;) {                             // runs of one province
                int e = x + 1;
                while (e < w && r[e] == r[x]) ++e;
                MapProvince& p = P(r[x]);
                int64_t n = e - x;
                p.pixels += n; p.sum_y += n * y; p.sum_x += n * (x + e - 1) / 2;
                if (e < w) edge(r[x], r[e]);
                if (up) for (int i = x; i < e; ++i) if (up[i] != r[x]) edge(r[x], up[i]);
                x = e;
            }
            edge(r[w - 1], r[0]);
        }
    }
    for (uint32_t k : pairs) { int a = (int)(k >> 16), b = (int)(k & 0xffff); P(a).neighbors.push_back(b); P(b).neighbors.push_back(a); }
    for (auto& p : M.provinces) std::sort(p.neighbors.begin(), p.neighbors.end());

    {
        std::string t = f.has("map/adjacencies.csv") ? f.text("map/adjacencies.csv") : std::string();
        bool head = true;
        for (auto l : lines(t)) {
            if (head) { head = false; continue; }
            auto c = cells(l); Strait r;
            if (c.size() < 8 || !digits(c[0]) || !digits(c[1]) || !whole(c[0], r.a) || !whole(c[1], r.b)) continue;
            r.type = std::string(c[2]);
            if (!whole(c[3], r.through)) r.through = 0;
            if (!valid(r.a) || !valid(r.b)) { s.problems["map/adjacencies.csv: unknown province"]++; continue; }
            (r.type == "canal" ? M.canals : M.straits).push_back(r);
        }
        for (auto& r : M.straits) for (auto [a, b] : {std::pair{r.a, r.b}, std::pair{r.b, r.a}})
            if (!contains(P(a).neighbors, b) && !contains(P(a).straits, b)) P(a).straits.push_back(b);
        for (auto& p : M.provinces) std::sort(p.straits.begin(), p.straits.end());
    }

    // groupings, all in file order
    group_file(f, "map/area.txt", s, M.areas);
    {
        auto d = f.maybe("map/region.txt", s.problems); Block r = d->root();
        for (const Node& n : r) if (n.block && n.has_key) {
            std::vector<Sym> v;
            for (auto x : r.of(n).sub("areas").items()) v.push_back(s.sym(x));
            M.regions.put(s.sym(n.key)) = std::move(v);
        }
        auto e = f.maybe("map/superregion.txt", s.problems); r = e->root();
        for (const Node& n : r) if (n.block && n.has_key) {
            std::vector<Sym> v;
            for (auto x : r.of(n).items()) if (x != "restrict_charter") v.push_back(s.sym(x));
            M.superregions.put(s.sym(n.key)) = std::move(v);
        }
    }
    group_file(f, "map/continent.txt", s, M.continents);
    group_file(f, "map/provincegroup.txt", s, M.provincegroups);
    group_file(f, "map/climate.txt", s, M.climate);
    for (size_t k = 0; k < M.areas.size(); ++k) for (int i : M.areas.data[k]) if (valid(i)) P(i).area = M.areas.names[k];
    std::unordered_map<Sym, Sym> region_of, super_of;
    for (size_t k = 0; k < M.regions.size(); ++k) for (Sym a : M.regions.data[k]) region_of[a] = M.regions.names[k];
    for (size_t k = 0; k < M.superregions.size(); ++k) for (Sym a : M.superregions.data[k]) super_of[a] = M.superregions.names[k];
    const Sym island_check = s.sym("island_check_provinces"), impassable = s.sym("impassable");
    for (size_t k = 0; k < M.continents.size(); ++k) if (M.continents.names[k] != island_check)
        for (int i : M.continents.data[k]) if (valid(i) && !P(i).continent) P(i).continent = M.continents.names[k];
    for (size_t k = 0; k < M.provincegroups.size(); ++k) for (int i : M.provincegroups.data[k]) if (valid(i)) P(i).groups.push_back(M.provincegroups.names[k]);
    for (size_t k = 0; k < M.climate.size(); ++k) for (int i : M.climate.data[k]) if (valid(i)) P(i).climate.push_back(M.climate.names[k]);
    if (auto* v = M.climate.get(impassable)) mark(impass, *v);

    // terrain: the first terrain_override list naming the id, else the most frequent type of terrain.bmp's palette
    {
        auto d = f.maybe("map/terrain.txt", s.problems); Block r = d->root(), cat = r.sub("categories"), tr = r.sub("terrain");
        for (const Node& n : cat) if (n.block) {
            Sym k = s.sym(n.key); M.terrain_categories.put(k) = 1;
            for (int i : cat.of(n).sub("terrain_override").ints()) if (valid(i)) {
                if (P(i).terrain) s.problems["map/terrain.txt: province in two terrain_override lists"]++;
                else P(i).terrain = k;
            }
        }
        std::array<Sym, 256> pal{};
        for (const Node& n : tr) if (n.block) for (int c : tr.of(n).sub("color").ints()) if (c >= 0 && c < 256) pal[(size_t)c] = s.sym(tr.of(n).get("type"));
        // A tree on trees.bmp replaces the ground below it, except for `forest` and `woods`; the tree map lies one step off. Found by
        // trying every terrain in the 46 provinces of two versions against the Land_* keys of POP_Init: right for 44 (recon B, section 3).
        std::array<Sym, 256> tree{};
        Block td = r.sub("tree");
        if (td) for (const Node& n : td) if (n.block && n.key != "forest" && n.key != "woods")
            for (int c : td.of(n).sub("color").ints()) if (c >= 0 && c < 256) tree[(size_t)c] = s.sym(td.of(n).get("terrain"));
        Bmp trees;
        if (f.has("map/trees.bmp")) read_bmp(f.one("map/trees.bmp"), 8, trees); else s.problems["map/trees.bmp is missing"]++;
        const int stepX = trees.px ? std::max(1, (w + trees.w / 2) / trees.w) : 1, stepY = trees.px ? std::max(1, (h + trees.h / 2) / trees.h) : 1;     // 6
        std::vector<int> cnt((size_t)N * 512);                              // [province][ground 0-255, tree 256-511]
        for (int y = 0; y < h; ++y) {
            const unsigned char* t = tb.row(y); const uint16_t* q = &pid[(size_t)y * (size_t)w];
            const unsigned char* over = trees.px ? trees.row(std::min(trees.h - 1, (y + 5) / stepY)) : nullptr;
            for (int x = 0; x < w; ++x) if (q[x] && !P(q[x]).terrain) {
                const int c = over ? over[std::min(trees.w - 1, (x + 1) / stepX)] : 0;
                ++cnt[(size_t)q[x] * 512 + (tree[(size_t)c] ? 256 + (size_t)c : t[x])];
            }
        }
        for (int i = 1; i < N; ++i) if (!P(i).terrain && P(i).pixels) {
            std::vector<std::pair<Sym, int>> n;                   // first seen (lowest palette index) wins a tie
            for (int c = 0; c < 512; ++c) if (int k = cnt[(size_t)i * 512 + (size_t)c]) {
                Sym t = c > 255 ? tree[(size_t)c - 256] : pal[(size_t)c] ? pal[(size_t)c] : s.sym("pal_" + std::to_string(c));
                auto it = std::find_if(n.begin(), n.end(), [&](auto& e) { return e.first == t; });
                if (it == n.end()) n.push_back({t, k}); else it->second += k;
            }
            auto best = n.begin();
            for (auto it = n.begin(); it != n.end(); ++it) if (it->second > best->second) best = it;
            P(i).terrain = best->first; P(i).terrain_from_bitmap = true;
        }
    }

    for (int i = 1; i < N; ++i) {
        size_t k = (size_t)i;
        P(i).kind = sea[k] ? Kind::sea : lake[k] ? Kind::lake : rnw[k] ? Kind::rnw : impass[k] ? Kind::wasteland : Kind::land;
        if (auto it = region_of.find(P(i).area); P(i).area && it != region_of.end()) P(i).region = it->second;
        if (auto it = super_of.find(P(i).region); P(i).region && it != super_of.end()) P(i).superregion = it->second;
    }
    for (int i = 1; i < N; ++i) {
        MapProvince& p = P(i);
        bool land = false;
        for (int x : p.neighbors) {
            if (sea[(size_t)x]) p.sea_neighbors.push_back(x);
            else if (!lake[(size_t)x]) land = true;                  // wasteland is land too: 15 coasts beside it have no Natural_Island in POP_Init
        }
        p.has_port = p.kind == Kind::land && !p.sea_neighbors.empty();
        p.is_island = !land && (p.kind == Kind::land || p.kind == Kind::wasteland);
    }

    // sea zone of a port: sea under the port position (4th entry of positions.txt), else right, above, left, below, further out
    {
        auto d = f.maybe("map/positions.txt", s.problems); Block r = d->root();
        for (int i = 1; i < N; ++i) if (P(i).has_port) P(i).sea_zone = P(i).sea_neighbors[0];
        for (const Node& n : r) {
            int id;
            if (!n.block || !whole(n.key, id) || !valid(id) || !P(id).has_port) continue;
            auto v = r.of(n).sub("position").items();
            if (v.size() < 8) continue;
            int px = fixed(v[6]) / 1000, py = fixed(v[7]) / 1000, z = 0;
            static const int dir[9][2] = {{0, 0}, {1, 0}, {0, 1}, {-1, 0}, {0, -1}, {1, 1}, {1, -1}, {-1, 1}, {-1, -1}};
            for (int q = 1; q < 40 && !z; ++q)
                for (auto& dd : dir) {
                    int yy = std::clamp(py + q * dd[1], 0, h - 1), xx = ((px + q * dd[0]) % w + w) % w;
                    int c = pid[(size_t)yy * (size_t)w + (size_t)xx];
                    if (sea[(size_t)c]) { z = c; break; }
                }
            P(id).sea_zone = z ? z : P(id).sea_neighbors[0];
        }
    }
}

}  // namespace world
