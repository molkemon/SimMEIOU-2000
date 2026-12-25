// The three files of a finished run (server/ENGINE-PROTOCOL.md): index.json, data.bin, state.json.z
#pragma once
#include <string>
#include <vector>

#include "app/sim.hpp"

namespace simlab {

// creates the folder when it is missing and writes and deletes a small file in it: a run of minutes must not fail at its last step
void checkFolder(const std::string& folder);

class Recorder {
public:
    Recorder(Sim& s, std::vector<std::string> keys, int32_t every) : s_(s), keys_(std::move(keys)), every_(every) {}
    void begin();                                    // after prepare()
    void iteration(int32_t n);                       // keeps the values in memory
    void write(const std::string& folder, const std::string& engine);
    const std::vector<std::string>& worldNames() const { return names_; }

private:
    void snapshot(int32_t n);
    Fx at(Ent e, Id v) const;                        // a variable of the script, or AUTONOMY
    Sim& s_;
    std::vector<std::string> keys_, names_;
    std::vector<Id> vars_;
    int autonomy_ = NONE;                            // the figure local_autonomy, NONE when the engine does not know it
    int32_t every_;
    std::vector<Ent> prov_, ctry_;
    std::vector<int32_t> worldIters_, frames_;
    std::vector<double> world_;                      // [frame][name]
    std::vector<float> provSeries_, ctrySeries_;     // [frame][key][row]
};

}  // namespace simlab
