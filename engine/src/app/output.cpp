#include "app/output.hpp"

#include <bit>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>

#include "app/json.hpp"
#include "app/zlib.hpp"

namespace simlab {

namespace {
template <class T> std::string raw(const std::vector<T>& v) {                 // little endian
    std::string s(v.size() * sizeof(T), '\0');
    if (!v.empty()) std::memcpy(s.data(), v.data(), s.size());
    if constexpr (std::endian::native == std::endian::big)
        for (size_t i = 0; i < s.size(); i += sizeof(T)) for (size_t k = 0; k < sizeof(T) / 2; ++k) std::swap(s[i + k], s[i + sizeof(T) - 1 - k]);
    return s;
}
std::string names(const std::vector<std::string>& v) {
    std::string r = "[";
    for (size_t i = 0; i < v.size(); ++i) r += (i ? "," : "") + json::quote(v[i]);
    return r + "]";
}
std::string numbers(const std::vector<int32_t>& v) {
    std::string r = "[";
    for (size_t i = 0; i < v.size(); ++i) r += (i ? "," : "") + std::to_string(v[i]);
    return r + "]";
}
struct Columns {
    std::string data, index = "[";
    size_t n = 0;
    void add(const std::string& bytes, const char* type) {
        const std::string z = zlibCompress(bytes);
        const bool packed = z.size() < bytes.size();
        index += (n++ ? ",[" : "[") + std::to_string(data.size()) + "," + std::to_string(packed ? z.size() : bytes.size()) + ",\"" + type + (packed ? "z\"]" : "\"]");
        data += packed ? z : bytes;
    }
    std::string take() { std::string r = index + "]"; index = "["; n = 0; return r; }
};
// The autonomy of a province is a figure of the game, not a variable of the script. It is written under the name scripts call it by
constexpr const char* AUTONOMY_KEY = "local_autonomy";
constexpr Id AUTONOMY = NONE - 1;
std::filesystem::path pathOf(const std::string& s) { return std::filesystem::path(reinterpret_cast<const char8_t*>(s.c_str())); }
void put(const std::filesystem::path& p, const std::string& s) {
    std::ofstream f(p, std::ios::binary);
    f.write(s.data(), static_cast<std::streamsize>(s.size()));
    f.close();
    if (!f) throw Fatal("cannot write " + p.filename().string());
}
}  // namespace

void checkFolder(const std::string& folder) {
    const auto dir = pathOf(folder);
    std::error_code e;
    std::filesystem::create_directories(dir, e);
    if (!std::filesystem::is_directory(dir, e)) throw Fatal("the output folder does not exist and cannot be made: " + folder);
    const auto probe = dir / ".write-test";
    bool ok = false;
    {
        std::ofstream f(probe, std::ios::binary);
        f << "test";
        f.close();
        ok = static_cast<bool>(f);
    }
    std::filesystem::remove(probe, e);
    if (!ok) throw Fatal("cannot write into the output folder: " + folder);
    for (const char* name : {"data.bin", "state.json.z", "index.json"})
        if (std::filesystem::exists(dir / name, e) && !std::ofstream(dir / name, std::ios::binary | std::ios::app)) throw Fatal("cannot overwrite " + std::string(name) + " in the output folder: " + folder);
}

void Recorder::begin() {
    prov_ = s_.exportProvinces();
    ctry_ = s_.exportCountries();
    names_ = s_.program.series;
    autonomy_ = s_.ops->bind(AUTONOMY_KEY);
    std::vector<std::string> known;
    for (const auto& k : keys_) {
        const Id own = s_.sym.varOfKey(k), v = own == NONE && k == AUTONOMY_KEY && autonomy_ != NONE ? AUTONOMY : own;
        if (v == NONE) continue;
        known.push_back(k);
        vars_.push_back(v);
    }
    keys_ = std::move(known);
}

// what a script would read; provinces nobody owns have none
Fx Recorder::at(Ent e, Id v) const {
    if (v != AUTONOMY) return s_.machine->var(e, v);
    return s_.world.isProvince(e) && s_.world.p(e).owner != NONE ? s_.ops->value(autonomy_, e) : 0;
}

void Recorder::iteration(int32_t n) {
    worldIters_.push_back(n);
    for (size_t i = 0; i < names_.size(); ++i) world_.push_back(s_.machine->series[i] / 1000.0);
    if (every_ > 0 && !vars_.empty() && (n % every_ == 0 || n == s_.options().iters)) snapshot(n);
}

void Recorder::snapshot(int32_t n) {
    frames_.push_back(n);
    for (const Id v : vars_) {
        for (const Ent e : prov_) provSeries_.push_back(static_cast<float>(at(e, v)) / 1000.0f);
        for (const Ent e : ctry_) ctrySeries_.push_back(static_cast<float>(at(e, v)) / 1000.0f);
    }
}

void Recorder::write(const std::string& folder, const std::string& engine) {
    Columns c;
    const Machine& m = *s_.machine;
    std::string j = "{\"format\":1,\"engine\":" + json::quote(engine) + ",\"iters\":" + std::to_string(s_.iteration()) + ",\"ids\":{\"province\":" + numbers(prov_) + ",\"country\":";
    std::vector<std::string> tags;
    for (const Ent e : ctry_) tags.push_back(s_.world.c(e).tag);
    j += names(tags) + "},\"final\":{";
    for (const bool prov : {true, false}) {
        const auto& rows = prov ? prov_ : ctry_;
        std::vector<std::string> keys;
        std::vector<int32_t> col(rows.size());
        for (Id v = 0; v < s_.sym.vars.size(); ++v) {
            bool any = false;
            for (size_t i = 0; i < rows.size(); ++i) any = (col[i] = m.var(rows[i], v)) != 0 || any;
            if (!any) continue;
            keys.push_back(s_.sym.varName(v));
            c.add(raw(col), "i32");
        }
        if (prov && autonomy_ != NONE && s_.sym.varOfKey(AUTONOMY_KEY) == NONE) {
            for (size_t i = 0; i < rows.size(); ++i) col[i] = at(rows[i], AUTONOMY);
            keys.push_back(AUTONOMY_KEY);
            c.add(raw(col), "i32");
        }
        j += std::string(prov ? "" : ",") + (prov ? "\"province\"" : "\"country\"") + ":{\"keys\":" + names(keys) + ",\"cols\":" + c.take() + "}";
    }
    j += "},\"series\":{\"world\":{\"keys\":" + names(names_) + ",\"iters\":" + numbers(worldIters_) + ",\"cols\":";
    for (size_t k = 0; k < names_.size(); ++k) {
        std::vector<double> col;
        for (size_t f = 0; f < worldIters_.size(); ++f) col.push_back(world_[f * names_.size() + k]);
        c.add(raw(col), "f64");
    }
    j += c.take() + "}";
    for (const bool prov : {true, false}) {
        const auto& data = prov ? provSeries_ : ctrySeries_;
        const size_t rows = prov ? prov_.size() : ctry_.size();
        j += std::string(prov ? ",\"province\"" : ",\"country\"") + ":{\"keys\":" + names(keys_) + ",\"iters\":" + numbers(frames_) + ",\"cols\":";
        for (size_t k = 0; k < keys_.size(); ++k) {
            std::vector<float> col;
            for (size_t f = 0; f < frames_.size(); ++f) {
                const auto at = data.begin() + static_cast<std::ptrdiff_t>((f * keys_.size() + k) * rows);
                col.insert(col.end(), at, at + static_cast<std::ptrdiff_t>(rows));
            }
            c.add(raw(col), "f32");
        }
        j += c.take() + "}";
    }
    j += "},\"summary\":{";
    for (size_t k = 0; k < names_.size() && !worldIters_.empty(); ++k) {
        char b[40];
        std::snprintf(b, sizeof b, "%.15g", world_[(worldIters_.size() - 1) * names_.size() + k]);
        j += (k ? "," : "") + json::quote(names_[k]) + ":" + b;
    }
    j += "},\"warnings\":[";
    bool more = false;
    for (const auto& l : m.longLoops) {              // loops cut off after 100,000 passes, as the game does
        const Site at = s_.program.sites[static_cast<size_t>(l.pc)];
        j += std::string(more ? "," : "") + "{\"kind\":\"endless_loop\",\"def\":" + json::quote(s_.definitionAt(at)) + ",\"file\":" + json::quote(at.file >= 0 ? s_.program.files[static_cast<size_t>(at.file)] : "")
             + ",\"line\":" + std::to_string(at.line) + ",\"iter\":" + std::to_string(l.first) + ",\"count\":" + std::to_string(l.count) + "}";
        more = true;
    }
    for (const auto& [i, n] : m.skipped) {           // side events: statements the engine does not know
        const UnsupportedRec& u = s_.program.unsupported[static_cast<size_t>(i)];
        j += std::string(more ? "," : "") + "{\"kind\":\"skipped\",\"def\":" + json::quote(u.where) + ",\"file\":" + json::quote(u.site.file >= 0 ? s_.program.files[static_cast<size_t>(u.site.file)] : "")
             + ",\"line\":" + std::to_string(u.site.line) + ",\"iter\":0,\"count\":" + std::to_string(n) + ",\"what\":" + json::quote(u.what) + "}";
        more = true;
    }
    j += "]}\n";

    std::string st = "{";
    for (const bool prov : {true, false}) {
        st += prov ? "\"province\":{" : ",\"country\":{";
        bool first = true;
        for (const Ent e : prov ? prov_ : ctry_) {
            st += (first ? "" : ",") + json::quote(prov ? std::to_string(e) : s_.world.c(e).tag) + ":{\"flags\":[";
            first = false;
            bool f1 = true;
            for (Id f = 0; f < s_.program.flags.size(); ++f)
                if (m.flag(e, f)) { st += (f1 ? "" : ",") + json::quote(std::string_view(s_.program.flags.name(f)).substr(2)); f1 = false; }
            st += "],\"modifiers\":[";
            f1 = true;
            for (const EntMod& q : m.mods(e)) {
                const char* kind = prov ? (q.permanent ? (q.hidden ? "_ppmh" : "_ppm") : (q.hidden ? "_pmh" : "_pm")) : q.hidden ? "_cmh" : "_cm";
                st += std::string(f1 ? "[\"" : ",[\"") + kind + "\"," + json::quote(s_.sym.modifiers.name(q.mod)) + "]";
                f1 = false;
            }
            st += "]}";
        }
        st += "}";
    }
    st += "}";
    const auto dir = pathOf(folder);
    put(dir / "data.bin", c.data);
    put(dir / "state.json.z", zlibCompress(st));
    put(dir / "index.json", j);
}

}  // namespace simlab
