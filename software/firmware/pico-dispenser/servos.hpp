#pragma once
// The role's hobby servos on the RP2040's hardware PWM: 50 Hz, 1 µs per tick, so a compare level *is* the pulse
// width in µs (0 = no pulse: the servo goes limp). Same scheme as pico-motion's Servos; here the firmware rejects
// a pulse outside the SLIMIT instead of clamping it, like the steppers' soft limits.

#include "board.hpp"

#include <cstdint>

namespace pico_dispenser {

class Servos {
public:
    static constexpr int count = static_cast<int>(servo_gpio.size());

    void init();  // the role's pins as PWM, no pulses

    static bool exists(int s) { return s >= 0 && s < count && role.servos[s]; }
    bool limited(int s) const { return ch_[s].max_us != 0; }
    bool in_limits(int s, uint16_t us) const { return us >= ch_[s].min_us && us <= ch_[s].max_us; }
    bool any_active() const;
    bool ramping(int s) const { return ch_[s].ramping; }

    // A pulse outside the new range relaxes the servo (no jump into it).
    void limit(int s, uint16_t min_us, uint16_t max_us);
    // Ramp to us over ms; from relaxed it jumps (the position is unknown). poll() reports the end.
    void move(int s, uint16_t us, uint32_t ms, uint32_t now_ms);
    void relax(int s);
    void relax_all();

    // Advances the ramps; returns a servo whose ramp ended (its pulse in us), -1 when none is left.
    int poll(uint32_t now_ms, uint16_t& us);

private:
    struct Channel {
        uint16_t min_us = 0, max_us = 0;  // max 0 = no SLIMIT yet
        uint16_t pulse_us = 0;            // what the pin outputs; 0 = relaxed
        uint16_t start_us = 0, target_us = 0;
        uint32_t start_ms = 0, ramp_ms = 0;
        bool ramping = false;
    };

    void set(int s, uint16_t us);

    Channel ch_[count];
};

} // namespace pico_dispenser
