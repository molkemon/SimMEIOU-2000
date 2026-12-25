// Scripted effects, scripted triggers and events of a source tree: found in one pass, parsed when first used.
#pragma once
#include <memory>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

#include "simlab/files.hpp"
#include "simlab/pdx.hpp"
#include "simlab/symbols.hpp"

namespace simlab {

struct Def {
    std::string_view name;
    pdx::File* file = nullptr;
    int32_t pos = 0, line = 0;
    bool trigger = false, core = false;              // core: a generated key wrapper (set_key and what it calls)
    bool parsed = false;
    pdx::Block body;                                 // the statements of the definition
    int32_t uses = 0;                                // distinct (arguments) compiled
};

struct Event {
    std::string_view id;
    bool province = false;                           // province_event
    pdx::File* file = nullptr;
    int32_t pos = 0, line = 0;
    bool parsed = false;
    const pdx::Node* node = nullptr;
};

// One argument of a call. Names and values are ids of Library::strings. The order is the order of the call.
struct Arg {
    Id name, value;
    bool operator==(const Arg&) const = default;
};
using Env = std::vector<Arg>;

class Library {
public:
    Library(const Files& files, Diags& diags);

    Def* def(std::string_view name) {
        auto it = defs_.find(name);
        return it == defs_.end() ? nullptr : it->second;
    }
    Def& body(Def& d);                               // parses it if needed
    Event* event(std::string_view id);
    const std::vector<std::unique_ptr<Def>>& defs() const { return store_; }

    // text with $parameters$ replaced, one after another in the order of the call
    std::string_view subst(std::string_view text, const Env& env);
    // arguments of a call `f = { a = x b = $y$ }` made from a body with the arguments `env`; `f = yes` has none
    Env args(const pdx::Node& call, const Env& env);
    // a block that arrived as the text of an argument
    const pdx::Block& textBlock(std::string_view text);
    static bool has(const Env& env, std::string_view name, const Interner& strings);

    Interner strings;
    std::unordered_map<std::string, std::string> keys() const;                 // keys.txt: key -> variable

private:
    void scan(const std::string& rel, bool trigger, bool events);
    std::string blockText(const pdx::Block& b, const Env& env);
    void blockText(const pdx::Block& b, const Env& env, std::string& out);

    const Files& files_;
    Diags& diags_;
    std::vector<std::unique_ptr<pdx::File>> sources_;
    std::vector<std::unique_ptr<Def>> store_;
    std::unordered_map<std::string_view, Def*> defs_;
    std::unordered_map<std::string_view, std::unique_ptr<Event>> events_;
    std::unordered_map<std::string_view, std::unique_ptr<pdx::File>> textBlocks_;
};

}  // namespace simlab
