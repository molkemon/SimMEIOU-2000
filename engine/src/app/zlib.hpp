// A small zlib (deflate) compressor: enough for the output files, no dependency.
#pragma once
#include <cstdint>
#include <string>
#include <string_view>

namespace simlab {
std::string zlibCompress(std::string_view data);
}
