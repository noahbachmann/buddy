#pragma once
// One dispenser board as the table's sequences use it: the protocol's primitives (shared/dispenser_protocol.hpp),
// each blocking until the board says it ended. DispenserLink is the real one (USB serial); tests use a fake.

#include <cstdint>
#include <stdexcept>
#include <string>

#include "buddy/dispenser_protocol.hpp"

namespace buddy::table {

// Anything the hardware refused or didn't do: the table answers `failed hardware`.
struct HardwareError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

// The TMC2209 settings of one axis (DRIVER).
struct DriverSettings {
    int run_ma = 0, hold_ma = 0, microsteps = 16, stall = 0;
    bool invert = false;
    bool operator==(const DriverSettings&) const = default;
};

class Board {
public:
    virtual ~Board() = default;

    virtual const std::string& name() const = 0;  // the role: "hand", "deck"
    // Bumps whenever the board may have lost its settings or homes: a (re)connect, a reset, its link timeout turning
    // the drivers off. Sequences configure and home again when it changed.
    virtual std::uint64_t epoch() = 0;

    virtual void driver(int axis, const DriverSettings& s) = 0;
    virtual void limit(int axis, std::int32_t min, std::int32_t max) = 0;
    // Relative; returns the position after it. Throws HardwareError (refused, stalled: the board stopped there, lost).
    virtual std::int32_t move(int axis, std::int32_t steps, std::uint32_t speed, std::uint32_t accel) = 0;
    // Towards the home at most |steps| (sign = direction); the position is 0 after it.
    virtual void home(int axis, std::int32_t steps, std::uint32_t speed) = 0;
    virtual dispenser::AxisStatus status(int axis) = 0;
    virtual void off() = 0;   // every driver off (homes forgotten)
    virtual void ping() = 0;  // keeps the drivers on (the board's link timeout)
};

} // namespace buddy::table
