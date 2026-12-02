#pragma once
// A trapezoidal step ramp for one stepper axis, run from a fixed-rate timer interrupt (firmware/pico-dispenser).
// Integer only (the RP2040 has no FPU), no heap: tick() costs an add and a compare, the velocity changes once per
// millisecond. Host-tested in shared/tests (the firmware has no unit tests, D17's rule).
//
// Phase accumulator: each tick adds v · 2³² / tick_hz; a wrap is one step. v ≤ tick_hz / 2, so at most one wrap per
// tick and the STEP pin gets a full tick low between pulses.

#include <cstdint>

namespace buddy::stepper {

inline constexpr uint32_t tick_hz = 40'000;      // step timer
inline constexpr uint32_t update_ticks = 40;     // velocity update every 1 ms
inline constexpr uint32_t min_speed = 100;       // steps/s: start and end of a ramp (below it a step takes > 10 ms)
inline constexpr uint32_t top_speed = tick_hz / 2;

class Ramp {
public:
    // A move of `steps` (> 0) up to `speed` steps/s (clamped to [1, top_speed]) with `accel` steps/s² (> 0).
    constexpr void start(uint32_t steps, uint32_t speed, uint32_t accel) {
        speed_ = speed < 1 ? 1 : speed > top_speed ? top_speed : speed;
        accel_ = accel < 1 ? 1 : accel;
        remaining_ = steps;
        v_ = speed_ < min_speed ? speed_ : min_speed;
        dv_rest_ = 0;
        sub_ = 0;
        phase_ = 0x8000'0000u;  // the first step half a period in
        set_inc();
    }
    constexpr void stop() {
        remaining_ = 0;
        v_ = 0;
    }
    constexpr bool active() const { return remaining_ > 0; }
    constexpr uint32_t remaining() const { return remaining_; }
    constexpr uint32_t speed() const { return v_; }  // steps/s now

    // One timer tick: true = make one step now.
    constexpr bool tick() {
        if (remaining_ == 0) return false;
        if (++sub_ >= update_ticks) {
            sub_ = 0;
            update();
        }
        const uint32_t old = phase_;
        phase_ += inc_;
        if (phase_ >= old) return false;
        --remaining_;
        return true;
    }

private:
    constexpr void update() {
        // per update: dv = accel / 1000, the remainder carried so low accelerations still ramp
        dv_rest_ += accel_;
        const uint32_t dv = dv_rest_ / 1000;
        dv_rest_ %= 1000;
        const uint32_t floor = speed_ < min_speed ? speed_ : min_speed;
        const uint64_t stopping = static_cast<uint64_t>(v_) * v_ / (2ull * accel_);  // steps to stop from v
        if (stopping >= remaining_) {
            v_ = v_ > floor + dv ? v_ - dv : floor;
        } else if (v_ < speed_) {
            v_ = v_ + dv < speed_ ? v_ + dv : speed_;
        }
        set_inc();
    }
    constexpr void set_inc() { inc_ = static_cast<uint32_t>((static_cast<uint64_t>(v_) << 32) / tick_hz); }

    uint32_t speed_ = 0, accel_ = 1, remaining_ = 0, v_ = 0;
    uint32_t dv_rest_ = 0, sub_ = 0;
    uint32_t phase_ = 0, inc_ = 0;
};

} // namespace buddy::stepper
