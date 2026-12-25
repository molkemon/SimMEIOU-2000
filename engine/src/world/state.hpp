// Glue between the start state and the engine's World
#pragma once
#include "simlab/world.hpp"
#include "start.hpp"

namespace world {

void fill_world(Start& s, const Inputs& in, simlab::World& w, simlab::Symbols& sym, simlab::Diags& diags);
void roll(const Start& s, uint32_t seed, Inputs& in);
void roll_rivals(const Start& s, uint32_t seed, Inputs& in);
void set_reforms(Start& s, simlab::World& w, simlab::Ent country, const std::vector<Sym>& stack);

}  // namespace world
