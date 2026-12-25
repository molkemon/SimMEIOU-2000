// Small reader for Paradox data files (common/, map/, history/): one arena per file, no copies of the text.
// The compiler for events and scripted effects has its own parser; this one only serves the start state.
#pragma once
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace world {

struct Date {
    int y = 0, m = 0, d = 0;
    friend bool operator==(const Date& a, const Date& b) { return a.y == b.y && a.m == b.m && a.d == b.d; }
    friend bool operator<(const Date& a, const Date& b) {
        return a.y != b.y ? a.y < b.y : a.m != b.m ? a.m < b.m : a.d < b.d;
    }
    friend bool operator<=(const Date& a, const Date& b) { return !(b < a); }
};

struct Node {
    std::string_view key;   // empty and has_key = false for a bare value
    std::string_view val;   // scalar value, quotes removed
    uint32_t first = 0;     // first child (blocks)
    uint32_t next = 0;      // next sibling, 0 = last
    bool has_key = false;
    bool block = false;
};

// The entries of a block. Valid as long as the Doc lives.
class Block {
public:
    Block() = default;
    Block(const Node* base, uint32_t first) : base_(base), first_(first) {}
    struct It {
        const Node* base; uint32_t i;
        const Node& operator*() const { return base[i]; }
        const Node* operator->() const { return base + i; }
        It& operator++() { i = base[i].next; return *this; }
        bool operator!=(const It& o) const { return i != o.i; }
    };
    It begin() const { return {base_, first_}; }
    It end() const { return {base_, 0}; }
    bool empty() const { return first_ == 0; }
    explicit operator bool() const { return base_ != nullptr; }      // false: the block does not exist
    Block of(const Node& n) const { return n.block ? Block(base_, n.first) : Block(); }

    const Node* find(std::string_view key) const;                    // first entry with that key
    std::string_view get(std::string_view key, std::string_view def = {}) const;   // scalar value
    Block sub(std::string_view key) const;                           // block value
    std::vector<std::string_view> items() const;                     // bare values
    std::vector<int> ints() const;                                   // bare values that are whole numbers

private:
    const Node* base_ = nullptr;
    uint32_t first_ = 0;
};

class Doc {
public:
    Doc() = default;
    explicit Doc(std::string text) : text_(std::move(text)) { parse(); }
    Doc(const Doc&) = delete;
    Doc& operator=(const Doc&) = delete;
    Block root() const { return Block(nodes_.data(), nodes_.empty() ? 0 : nodes_[0].first); }
    const std::string& text() const { return text_; }
private:
    void parse();
    std::string text_;
    std::vector<Node> nodes_;
};

// "-12.3456" -> -12345; digits after the third are cut. ok = false when something is left over
// (the number before it still counts).
int32_t fixed(std::string_view s, bool* ok = nullptr);
bool whole(std::string_view s, int& out);           // [-]digits
bool digits(std::string_view s);                    // digits only, at least one
bool parse_date(std::string_view s, Date& out);     // Y.M.D
bool is_zero_number(std::string_view s);            // "0", "0.0", "-0"
std::string node_json(const Block& parent, const Node& n);   // for reports: scalar or nested [[key, value], ...]
std::string to_utf8(std::string_view cp1252);
std::string json_string(std::string_view cp1252);

}  // namespace world
