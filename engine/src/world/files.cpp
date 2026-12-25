#include "files.hpp"

#include <algorithm>
#include <atomic>
#include <exception>
#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>
#include <thread>
#include <utility>

namespace fs = std::filesystem;

namespace world {

static fs::path upath(const std::string& s) { return fs::path(std::u8string(s.begin(), s.end())); }
static std::string ustr(const fs::path& p) { auto u = p.u8string(); return std::string(u.begin(), u.end()); }
static std::string lower(std::string s) { for (char& c : s) if (c >= 'A' && c <= 'Z') c += 32; return s; }

std::string read_file(const std::string& path) {
    std::ifstream f(upath(path), std::ios::binary | std::ios::ate);
    if (!f) throw Error("cannot read " + path);
    std::streamoff n = f.tellg();
    std::string s((size_t)(n > 0 ? n : 0), '\0');
    f.seekg(0);
    if (n > 0 && !f.read(s.data(), n)) throw Error("cannot read " + path);
    return s;
}
bool file_exists(const std::string& path) { std::error_code ec; return fs::is_regular_file(upath(path), ec); }

std::vector<std::string> lua_files(const std::string& dir) {
    std::map<std::string, std::string> m;
    std::error_code ec;
    for (fs::directory_iterator it(upath(dir), ec), end; !ec && it != end; it.increment(ec)) {
        std::string n = ustr(it->path().filename());
        if (n.size() > 4 && lower(n.substr(n.size() - 4)) == ".lua") m[n] = dir + "/" + n;
    }
    std::vector<std::string> o;
    for (auto& [n, p] : m) o.push_back(p);
    return o;
}
unsigned worker_count() {
    unsigned n = std::thread::hardware_concurrency();
    return std::clamp(n ? n / 2 : 2u, 1u, 4u);
}
void parallel(size_t n, const std::function<void(size_t)>& f) {
    size_t w = std::min<size_t>(worker_count(), n);
    if (w <= 1) { for (size_t i = 0; i < n; ++i) f(i); return; }
    std::atomic<size_t> at{0};
    std::exception_ptr err; std::mutex mx;
    auto run = [&] {
        for (size_t i; (i = at.fetch_add(1)) < n;) {
            try { f(i); } catch (...) { std::lock_guard<std::mutex> l(mx); if (!err) err = std::current_exception(); at = n; }
        }
    };
    std::vector<std::thread> t;
    for (size_t k = 1; k < w; ++k) t.emplace_back(run);
    run();
    for (auto& x : t) x.join();
    if (err) std::rethrow_exception(err);
}

Files::Files(std::string src, std::string vanilla, std::function<std::string(const std::string&)> read)
    : src_(std::move(src)), vanilla_(std::move(vanilla)), read_(std::move(read)) {
    if (!file_exists(src_ + "/descriptor.mod")) return;      // then every folder is merged with the game's
    Doc d(read_file(src_ + "/descriptor.mod"));
    for (const Node& n : d.root()) if (n.has_key && n.key == "replace_path") {
        std::string p = lower(std::string(n.val));
        while (!p.empty() && p.back() == '/') p.pop_back();
        while (!p.empty() && p.front() == '/') p.erase(0, 1);
        replace_.insert(p);
    }
}
std::string Files::one(const std::string& rel) const {
    for (const std::string* b : {&src_, &vanilla_}) if (!b->empty() && file_exists(*b + "/" + rel)) return *b + "/" + rel;
    throw Error("missing file " + rel + " (neither in the mod nor in the EU4 folder)");
}
bool Files::has(const std::string& rel) const {
    return file_exists(src_ + "/" + rel) || (!vanilla_.empty() && file_exists(vanilla_ + "/" + rel));
}
std::vector<Files::Entry> Files::folder(const std::string& rel) const {
    std::set<std::string> m;                                    // std::string compares bytes as unsigned char
    for (int k = replace_.count(lower(rel)) ? 1 : 0; k < 2; ++k) {
        const std::string& b = k ? src_ : vanilla_;
        if (b.empty()) continue;
        std::error_code ec;
        for (fs::directory_iterator it(upath(b + "/" + rel), ec), end; !ec && it != end; it.increment(ec)) {
            std::string n = ustr(it->path().filename());
            if (n.size() > 4 && lower(n.substr(n.size() - 4)) == ".txt") m.insert(n);
        }
    }
    std::vector<Entry> o;
    for (auto& n : m) o.push_back({n, rel + "/" + n});       // text() takes the mod's file first
    return o;
}
std::vector<std::unique_ptr<Doc>> Files::docs(const std::vector<Entry>& e) const {
    std::vector<std::unique_ptr<Doc>> o(e.size());
    parallel(e.size(), [&](size_t i) { o[i] = std::make_unique<Doc>(text(e[i].rel)); });
    return o;
}

}  // namespace world
