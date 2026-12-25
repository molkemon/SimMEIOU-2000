// Names <-> dense ids. One table per kind of name; ids are given in order of first appearance and never change.
#pragma once
#include <cstdint>
#include <deque>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace simlab {

using Id = int32_t;
inline constexpr Id NONE = -1;

class Interner {
public:
    Id intern(std::string_view s) {
        if (auto it = map_.find(s); it != map_.end()) return it->second;
        const Id id = static_cast<Id>(names_.size());
        names_.emplace_back(s);
        map_.emplace(std::string_view(names_.back()), id);
        return id;
    }
    Id find(std::string_view s) const {
        auto it = map_.find(s);
        return it == map_.end() ? NONE : it->second;
    }
    const std::string& name(Id id) const { return names_[static_cast<size_t>(id)]; }
    Id size() const { return static_cast<Id>(names_.size()); }

    Interner() = default;
    Interner(const Interner&) = delete;              // the map points into names_
    Interner& operator=(const Interner&) = delete;

private:
    std::deque<std::string> names_;                  // a deque: addresses stay valid
    std::unordered_map<std::string_view, Id> map_;
};

// Names used by the script. Variables are the compiled names (keys.txt: `Class_Total : abc`), keys their readable names.
struct Symbols {
    Interner vars;                                   // variable name as the game sees it ("abc", "export")
    std::unordered_map<std::string, std::string> keyToVar, varToKey;
    Interner provinceFlags, countryFlags, globalFlags;
    Interner modifiers;                              // event modifiers, province and country alike
    Interner targets;                                // event target names

    Id varOfKey(const std::string& key) {            // NONE when keys.txt does not know the key
        auto it = keyToVar.find(key);
        return it == keyToVar.end() ? NONE : vars.intern(it->second);
    }
    const std::string& varName(Id v) const {         // readable name: the key, else the raw variable
        auto it = varToKey.find(vars.name(v));
        return it == varToKey.end() ? vars.name(v) : it->second;
    }
};

}  // namespace simlab
