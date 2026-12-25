// Read-only view of a source tree (MEIOU's src/) over the game's own files.
#pragma once
#include <cstdint>
#include <map>
#include <string>
#include <string_view>
#include <vector>

namespace simlab {

class Files {
public:
    // eu4 may be empty: then only the mod's files exist
    Files(std::string src, std::string eu4);

    // relative paths with '/'. The mod's file wins over the game's. Throws Fatal when neither exists.
    std::string read(const std::string& rel) const;
    bool exists(const std::string& rel) const;
    std::string path(const std::string& rel) const;                  // absolute path or ""

    // files of a database folder in load order: merged by file name (mod wins), byte order of the name.
    // A folder named in a replace_path of descriptor.mod is taken from the mod only.
    std::vector<std::string> folder(const std::string& rel, std::string_view ext = ".txt") const;     // relative paths

    // Overrides of single numbers, applied to the text by read(): every reader of the tree sees the new value.
    // pos/text refer to the original file; a text that is not there is an error at read().
    struct Patch { int32_t pos = 0; std::string text, value; };
    void patch(const std::string& rel, Patch p);
    bool patched() const { return !patches_.empty(); }

    const std::string& src() const { return src_; }
    const std::string& eu4() const { return eu4_; }

private:
    std::string src_, eu4_;
    std::vector<std::string> replace_;
    std::map<std::string, std::vector<Patch>> patches_;
};

}  // namespace simlab
