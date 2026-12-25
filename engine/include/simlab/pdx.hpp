// Paradox script: tokens and a compact syntax tree. Text is treated as single bytes (Latin-1 / cp1252).
// Tolerant like the game: a missing or surplus brace is reported, not fatal.
#pragma once
#include <cstdint>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

#include "simlab/diag.hpp"

namespace simlab::pdx {

struct Node;
using Block = std::vector<Node>;

// `key op value`, a bare token (key empty, text set) or a nameless block (key empty, block set).
struct Node {
    std::string_view key, text;                      // point into File::text, without quotes
    Block* block = nullptr;                          // owned by the File
    char op = '=';                                   // '=', '<', '>', 'l' (<=), 'g' (>=), 'n' (!=), 'e' (==), '[' for [[key] ... ]
    bool quoted = false;                             // the value was written in quotes
    int32_t line = 0;                                // line of the key (of the value for a bare token), from 1
    int32_t keyPos = 0, textPos = 0;                 // byte offsets of key and value in the file

    bool isBlock() const { return block != nullptr; }
    const Node* child(std::string_view k) const;     // the last one named k; nullptr when missing
    std::string_view get(std::string_view k, std::string_view otherwise = {}) const;    // text of child k
};

class File {
public:
    std::string path;                                // relative path, for messages
    std::string text;                                // the original bytes; positions refer to it
    Block root;
    std::vector<int32_t> lineStart;                  // byte offset of every line

    int column(int32_t pos) const;                   // from 1
    int lineAt(int32_t pos) const;                   // from 1

    Block* newBlock() { blocks_.push_back(std::make_unique<Block>()); return blocks_.back().get(); }

private:
    std::vector<std::unique_ptr<Block>> blocks_;
};

std::unique_ptr<File> parse(std::string path, std::string text, Diags& diags);

// date "1356.12.31" -> y*10000 + m*100 + d; 0 when it is none
int32_t date(std::string_view s);

}  // namespace simlab::pdx
