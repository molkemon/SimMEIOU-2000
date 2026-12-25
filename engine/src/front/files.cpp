#include "simlab/files.hpp"

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <map>

#include "simlab/diag.hpp"
#include "simlab/pdx.hpp"

namespace fs = std::filesystem;

namespace simlab {

namespace {
fs::path at(const std::string& base, const std::string& rel) { return fs::path(reinterpret_cast<const char8_t*>(base.c_str())) / fs::path(reinterpret_cast<const char8_t*>(rel.c_str())); }
std::string lower(std::string s) {
    for (char& c : s) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c + 32);
    return s;
}
bool isFile(const fs::path& p) { std::error_code e; return fs::is_regular_file(p, e); }
std::string slurp(const fs::path& p, const std::string& rel) {
    std::ifstream f(p, std::ios::binary);
    if (!f) throw Fatal("cannot read " + rel);
    f.seekg(0, std::ios::end);
    const auto n = f.tellg();
    if (n < 0 || n > std::streamoff{512} * 1024 * 1024) throw Fatal("file too large: " + rel);
    std::string s(static_cast<size_t>(n), '\0');
    f.seekg(0);
    f.read(s.data(), n);
    if (!f) throw Fatal("cannot read " + rel);
    return s;
}
}  // namespace

Files::Files(std::string src, std::string eu4) : src_(std::move(src)), eu4_(std::move(eu4)) {
    if (isFile(at(src_, "descriptor.mod"))) {
        Diags d;
        auto f = pdx::parse("descriptor.mod", slurp(at(src_, "descriptor.mod"), "descriptor.mod"), d);
        for (const auto& n : f->root)
            if (n.key == "replace_path") {
                std::string p = lower(std::string(n.text));
                while (!p.empty() && p.back() == '/') p.pop_back();
                replace_.push_back(p);
            }
    }
}

std::string Files::path(const std::string& rel) const {
    for (const std::string* base : {&src_, &eu4_}) {
        if (base->empty()) continue;
        const fs::path p = at(*base, rel);
        if (isFile(p)) { const auto u = p.u8string(); return std::string(u.begin(), u.end()); }
    }
    return {};
}
bool Files::exists(const std::string& rel) const { return !path(rel).empty(); }

std::string Files::read(const std::string& rel) const {
    const std::string p = path(rel);
    if (p.empty()) throw Fatal("missing file: " + rel);
    std::string s = slurp(fs::path(reinterpret_cast<const char8_t*>(p.c_str())), rel);
    if (auto it = patches_.find(rel); it != patches_.end())
        for (const Patch& q : it->second) {                                   // from the end of the file to its start
            if (q.pos < 0 || static_cast<size_t>(q.pos) + q.text.size() > s.size() || s.compare(static_cast<size_t>(q.pos), q.text.size(), q.text) != 0)
                throw Fatal("override does not fit: " + rel + " byte " + std::to_string(q.pos) + " is not \"" + q.text + "\"");
            s.replace(static_cast<size_t>(q.pos), q.text.size(), q.value);
        }
    return s;
}

void Files::patch(const std::string& rel, Patch p) {
    auto& v = patches_[rel];
    v.insert(std::upper_bound(v.begin(), v.end(), p, [](const Patch& a, const Patch& b) { return a.pos > b.pos; }), std::move(p));
}

std::vector<std::string> Files::folder(const std::string& rel, std::string_view ext) const {
    const bool replaced = std::find(replace_.begin(), replace_.end(), lower(rel)) != replace_.end();
    std::map<std::string, bool> names;                                        // byte order
    for (const std::string* base : {&eu4_, &src_}) {
        if (base->empty() || (replaced && base == &eu4_)) continue;
        std::error_code e;
        for (fs::directory_iterator it(at(*base, rel), e), end; !e && it != end; it.increment(e)) {
            if (!it->is_regular_file(e)) continue;
            const auto u = it->path().filename().u8string();
            const std::string n(u.begin(), u.end());
            if (n.size() >= ext.size() && lower(n.substr(n.size() - ext.size())) == ext) names[n] = true;
        }
    }
    std::vector<std::string> out;
    for (auto& [n, x] : names) out.push_back(rel + "/" + n);
    return out;
}

}  // namespace simlab
