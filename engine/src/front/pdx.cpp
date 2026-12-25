#include "simlab/pdx.hpp"

#include <algorithm>

#include "front/tokens.hpp"

namespace simlab::pdx {

const Node* Node::child(std::string_view k) const {
    const Node* r = nullptr;
    if (block)
        for (const Node& n : *block)
            if (n.key == k && n.op != '[') r = &n;
    return r;
}

std::string_view Node::get(std::string_view k, std::string_view otherwise) const {
    const Node* n = child(k);
    return n && !n->block ? n->text : otherwise;
}

int File::lineAt(int32_t pos) const {
    return static_cast<int>(std::upper_bound(lineStart.begin(), lineStart.end(), pos) - lineStart.begin());
}
int File::column(int32_t pos) const { return pos - lineStart[static_cast<size_t>(lineAt(pos)) - 1] + 1; }

void indexLines(File& f) {
    f.lineStart.assign(1, 0);
    for (size_t i = 0; (i = f.text.find('\n', i)) != std::string::npos;) f.lineStart.push_back(static_cast<int32_t>(++i));
}

void parseTokens(File& f, Tokens& tk, Block& root, bool single, Diags& diags) {
    struct Level { Block* b; };
    std::vector<Level> stack{{&root}};
    // the operator waits for its value
    bool pending = false;
    Node pend;
    Token t;
    while (tk.next(t)) {
        Block& cur = *stack.back().b;
        switch (t.type) {
            case Token::Op:
                if (pending) { diags.add(simlab::Level::Warn, "operator without a value", f.path, pend.line); pending = false; }
                if (cur.empty() || !cur.back().key.empty() || cur.back().block) {
                    diags.add(simlab::Level::Warn, "operator without a name before it", f.path, t.line);
                    pend = Node{};
                } else {
                    pend = cur.back();
                    pend.key = pend.text;
                    pend.keyPos = pend.textPos;
                    pend.text = {};
                    cur.pop_back();
                }
                pend.op = t.op;
                pend.quoted = false;
                if (pend.line == 0) pend.line = t.line;
                pending = true;
                break;
            case Token::Open: {
                Node n;
                if (pending) { n = pend; pending = false; }
                else n.line = t.line;
                n.block = f.newBlock();
                n.textPos = t.pos;
                cur.push_back(n);
                stack.push_back({n.block});
                break;
            }
            case Token::Param: {
                if (pending) { diags.add(simlab::Level::Warn, "operator without a value", f.path, pend.line); pending = false; }
                Node n;
                n.key = t.text;
                n.op = '[';
                n.line = t.line;
                n.keyPos = n.textPos = t.pos;
                n.block = f.newBlock();
                cur.push_back(n);
                stack.push_back({n.block});
                break;
            }
            case Token::Close:
                if (pending) { diags.add(simlab::Level::Warn, "operator without a value", f.path, pend.line); pending = false; }
                if (stack.size() == 1) diags.add(simlab::Level::Warn, "surplus closing bracket", f.path, t.line);
                else {
                    stack.pop_back();
                    if (single && stack.size() == 1) return;
                }
                break;
            case Token::Text: {
                Node n;
                if (pending) { n = pend; pending = false; }
                else n.line = t.line;
                n.text = t.text;
                n.quoted = t.quoted;
                n.textPos = t.pos;
                cur.push_back(n);
                if (single && stack.size() == 1 && !n.key.empty()) return;
                break;
            }
        }
    }
    if (pending) diags.add(simlab::Level::Warn, "operator without a value", f.path, pend.line);
    if (stack.size() > 1) diags.add(simlab::Level::Warn, "missing closing bracket at the end of the file", f.path, tk.line());
}

std::unique_ptr<File> parse(std::string path, std::string text, Diags& diags) {
    auto f = std::make_unique<File>();
    f->path = std::move(path);
    f->text = std::move(text);
    indexLines(*f);
    Tokens tk(f->text);
    parseTokens(*f, tk, f->root, false, diags);
    return f;
}

int32_t date(std::string_view s) {
    int32_t v[3] = {0, 0, 0};
    int n = 0;
    bool digit = false;
    for (char c : s) {
        if (c >= '0' && c <= '9') {
            if (v[n] > 99999) return 0;
            v[n] = v[n] * 10 + (c - '0');
            digit = true;
        } else if (c == '.' && digit && n < 2) { ++n; digit = false; }
        else return 0;
    }
    return n == 2 && digit ? v[0] * 10000 + v[1] * 100 + v[2] : 0;
}

}  // namespace simlab::pdx
