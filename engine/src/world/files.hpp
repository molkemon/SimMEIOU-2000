// Where the data files come from: the mod's source folder over the vanilla folder, with descriptor.mod's replace_path.
#pragma once
#include <functional>
#include <map>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

#include "pdx.hpp"

namespace world {

struct Error : std::runtime_error { using std::runtime_error::runtime_error; };

std::string read_file(const std::string& path);                 // throws Error
bool file_exists(const std::string& path);
std::vector<std::string> lua_files(const std::string& dir);         // *.lua paths in byte order of the name
unsigned worker_count();                                        // threads for loading, 1..4
void parallel(size_t n, const std::function<void(size_t)>& f);  // f(0..n-1) on several threads; rethrows the first error

class Files {
public:
    // read: reads a file by relative path instead of from disk (number overrides); empty = straight from disk
    Files(std::string src, std::string vanilla, std::function<std::string(const std::string&)> read = {});
    struct Entry { std::string name, rel; };                    // name = file name only, rel = path below the tree
    std::string one(const std::string& rel) const;              // path: the mod's file, else vanilla's; throws if neither
    bool has(const std::string& rel) const;
    std::vector<Entry> folder(const std::string& rel) const;    // *.txt in load order (byte order of the name)
    std::vector<std::unique_ptr<Doc>> docs(const std::vector<Entry>& e) const;   // parsed, same order
    std::vector<std::unique_ptr<Doc>> docs(const std::string& rel) const { return docs(folder(rel)); }
    std::string text(const std::string& rel) const { return read_ ? read_(rel) : read_file(one(rel)); }
    std::unique_ptr<Doc> doc(const std::string& rel) const { return std::make_unique<Doc>(text(rel)); }
    // the parsed file, or an empty one and an entry in `problems` when neither the mod nor the game has it
    std::unique_ptr<Doc> maybe(const std::string& rel, std::map<std::string, int>& problems) const {
        if (has(rel)) return doc(rel);
        problems["missing file " + rel]++;
        return std::make_unique<Doc>();
    }
    const std::string& src() const { return src_; }
    const std::string& vanilla() const { return vanilla_; }
private:
    std::string src_, vanilla_;
    std::set<std::string> replace_;
    std::function<std::string(const std::string&)> read_;
};

}  // namespace world
