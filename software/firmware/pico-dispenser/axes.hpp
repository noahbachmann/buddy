#pragma once
// The four stepper axes: a 40 kHz timer interrupt runs each axis's ramp (shared/stepper_ramp.hpp), drives STEP and
// watches its stop pin (home switch or StallGuard DIAG). The main loop starts moves and collects what ended.
//
// Safety: an axis with a home refuses moves until homed and outside its soft limits; every axis starts and ends
// disabled (EN high), and disabling a homed axis forgets its home (the motor may have been moved by hand).

#include "board.hpp"

#include "buddy/stepper_ramp.hpp"

#include <cstdint>

namespace pico_dispenser {

enum class Ended : uint8_t {
    none,
    done,     // a move ran all its steps
    homed,    // a home move found its switch / stall: position 0 now
    stall,    // a move stopped on a stall
    timeout,  // a home move ran all its steps without finding home
};

class Axes {
public:
    static constexpr uint32_t stall_blank_ms = 150;  // ⚠️ StallGuard reads wrong while a move starts: ignored this long

    void init();  // pins, all disabled, the timer started

    static bool exists(int a) { return a >= 0 && a < 4 && role.axes[a].home != Home::absent; }
    static bool is_switch(int a) { return role.axes[a].home == Home::sw || role.axes[a].home == Home::sw_no; }
    static bool has_home(int a) { return is_switch(a) || role.axes[a].home == Home::stall; }

    bool configured(int a) const { return state_[a].configured; }
    // stall: StallGuard on (DRIVER's threshold > 0). Off, a stall axis never stops on DIAG: its HOME runs all its
    // steps (tuning: read SG while it moves). SGTHRS 0 alone isn't off: SG_RESULT reads 0 while a move starts.
    void set_configured(int a, bool ok, bool stall) { state_[a].configured = ok, state_[a].stall = ok && stall; }
    bool homed(int a) const { return state_[a].homed; }
    bool limited(int a) const { return state_[a].lim_min < state_[a].lim_max; }
    void limit(int a, int32_t lo, int32_t hi) { state_[a].lim_min = lo, state_[a].lim_max = hi; }
    bool in_limits(int a, int32_t target) const {
        return target >= state_[a].lim_min && target <= state_[a].lim_max;
    }
    bool moving(int a) const { return ramp_[a].active(); }
    bool any_enabled() const;
    bool any_moving() const;
    int32_t position(int a) const { return pos_[a]; }
    bool pin_high(int a) const;  // the stop pin active now (switch pressed, NO or NC / stall)

    void move(int a, int32_t steps, uint32_t speed, uint32_t accel, uint32_t now_ms);
    void home(int a, int32_t steps, uint32_t speed, uint32_t now_ms);
    void stop(int a);
    void off(int a);  // stop, disable, forget home

    // Main loop, often: arms stall detection after the blanking time, reports one ended move per call.
    // Returns the axis or -1.
    int poll(uint32_t now_ms, Ended& what);

    void tick();  // the timer interrupt

private:
    void enable(int a);
    void start(int a, int32_t steps, uint32_t speed, uint32_t accel, bool homing, uint32_t now_ms);

    struct State {
        bool configured = false, homed = false, enabled = false, stall = false;
        int32_t lim_min = 0, lim_max = 0;  // equal: no LIMIT yet
        bool homing = false;
        uint32_t started_ms = 0;
    };
    State state_[4];

    // shared with the interrupt
    buddy::stepper::Ramp ramp_[4];
    volatile int32_t pos_[4] = {};
    volatile int8_t dir_[4] = {};
    volatile bool watch_[4] = {};      // stop on the pin
    volatile bool triggered_[4] = {};  // stopped by the pin
    volatile bool finished_[4] = {};   // the ramp ran out (or the pin stopped it)
    volatile bool step_high_[4] = {};
};

} // namespace pico_dispenser
