#pragma once
// The four TMC2209s on the SKR Pico's single-wire UART. Datagrams and register values: shared/tmc2209.hpp.

#include <cstdint>
#include <optional>

namespace pico_dispenser {

struct DriverConfig {
    uint16_t run_ma = 0, hold_ma = 0, microsteps = 16;
    uint8_t stall = 0;  // SGTHRS
    bool invert = false;
};

class Tmc {
public:
    void init();
    // Writes GCONF, IHOLD_IRUN, TPOWERDOWN, CHOPCONF, TCOOLTHRS, SGTHRS; true if IFCNT counted every write.
    bool configure(uint8_t addr, const DriverConfig& c);
    std::optional<uint32_t> read(uint8_t addr, uint8_t reg);

private:
    void write(uint8_t addr, uint8_t reg, uint32_t value);
    void drain();
};

} // namespace pico_dispenser
