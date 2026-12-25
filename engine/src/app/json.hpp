// Just enough JSON: read a job file, write lines and the index.
#pragma once
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace simlab::json {

struct Value {
    enum Type : uint8_t { Null, Bool, Number, String, Array, Object } type = Null;
    bool b = false;
    std::string s;                                   // text of a string or number (UTF-8)
    std::vector<Value> items;                        // of an array, or the values of an object
    std::vector<std::string> names;                  // object: name of items[n]

    const Value* get(std::string_view k) const;
    std::string str(std::string_view k, const std::string& otherwise = {}) const;                   // strings and numbers
    int64_t num(std::string_view k, int64_t otherwise = 0) const;
    bool flag(std::string_view k, bool otherwise = false) const;
};

Value parse(std::string_view text);                  // throws Fatal
std::string quote(std::string_view s);               // bytes that are not UTF-8 are taken as Latin-1

}  // namespace simlab::json
