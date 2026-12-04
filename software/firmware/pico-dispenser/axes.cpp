#include "axes.hpp"

#include "hardware/gpio.h"
#include "hardware/sync.h"
#include "pico/time.h"

namespace pico_dispenser {

namespace {

Axes* instance = nullptr;
repeating_timer_t timer;

bool on_timer(repeating_timer_t*) {
    instance->tick();
    return true;
}

} // namespace

void Axes::init() {
    for (int a = 0; a < 4; ++a) {
        const Socket& s = sockets[a];
        for (const uint8_t pin : {s.step, s.dir, s.en}) {
            gpio_init(pin);
            gpio_set_dir(pin, GPIO_OUT);
        }
        gpio_put(s.en, 1);  // disabled
        gpio_put(s.step, 0);
        if (has_home(a)) {
            const uint8_t pin = role.axes[a].pin;
            gpio_init(pin);
            gpio_set_dir(pin, GPIO_IN);
            // switch: NC to ground, the pull-up reads high once pressed (or a broken wire: also "home", safe side);
            // DIAG: the driver drives it, a pull-down keeps a missing jumper from reading "stall"
            if (role.axes[a].home == Home::sw) gpio_pull_up(pin);
            else gpio_pull_down(pin);
        }
    }
    instance = this;
    // negative: the period counts from the previous start, not its end (no drift)
    add_repeating_timer_us(-static_cast<int64_t>(1'000'000 / buddy::stepper::tick_hz), on_timer, nullptr, &timer);
}

bool Axes::pin_high(int a) const { return has_home(a) && gpio_get(role.axes[a].pin); }

bool Axes::any_enabled() const {
    for (const auto& s : state_)
        if (s.enabled) return true;
    return false;
}

bool Axes::any_moving() const {
    for (const auto& r : ramp_)
        if (r.active()) return true;
    return false;
}

void Axes::enable(int a) {
    gpio_put(sockets[a].en, 0);
    state_[a].enabled = true;
}

void Axes::start(int a, int32_t steps, uint32_t speed, uint32_t accel, bool homing, uint32_t now_ms) {
    enable(a);
    const int8_t d = steps < 0 ? -1 : 1;
    gpio_put(sockets[a].dir, d > 0);  // which way is "+" is the driver's shaft bit (DRIVER invert)
    const uint32_t irq = save_and_disable_interrupts();
    dir_[a] = d;
    triggered_[a] = false;
    finished_[a] = false;
    // a switch is watched from the first step; a stall only after the blanking time (poll() arms it)
    watch_[a] = role.axes[a].home == Home::sw && homing;
    ramp_[a].start(static_cast<uint32_t>(steps < 0 ? -steps : steps), speed, accel);
    restore_interrupts(irq);
    state_[a].homing = homing;
    state_[a].started_ms = now_ms;
}

void Axes::move(int a, int32_t steps, uint32_t speed, uint32_t accel, uint32_t now_ms) {
    start(a, steps, speed, accel, false, now_ms);
}

void Axes::home(int a, int32_t steps, uint32_t speed, uint32_t now_ms) {
    state_[a].homed = false;
    start(a, steps, speed, speed * 4, true, now_ms);  // homing: gentle, short ramps
}

void Axes::stop(int a) {
    const uint32_t irq = save_and_disable_interrupts();
    ramp_[a].stop();
    watch_[a] = false;
    finished_[a] = false;  // stopped on request: no event
    restore_interrupts(irq);
    state_[a].homing = false;
}

void Axes::off(int a) {
    stop(a);
    gpio_put(sockets[a].en, 1);
    state_[a].enabled = false;
    state_[a].homed = false;
}

int Axes::poll(uint32_t now_ms, Ended& what) {
    for (int a = 0; a < 4; ++a) {
        State& s = state_[a];
        if (ramp_[a].active() && !watch_[a] && role.axes[a].home == Home::stall && s.stall &&
            now_ms - s.started_ms >= stall_blank_ms) {
            watch_[a] = true;  // homing or not: a pusher that stalls mid-move stops (jam alarm)
        }
        if (!finished_[a]) continue;
        const uint32_t irq = save_and_disable_interrupts();
        finished_[a] = false;
        const bool hit = triggered_[a];
        watch_[a] = false;
        restore_interrupts(irq);
        if (s.homing) {
            s.homing = false;
            if (hit) {
                pos_[a] = 0;
                s.homed = true;
                what = Ended::homed;
            } else {
                what = Ended::timeout;
            }
        } else {
            what = hit ? Ended::stall : Ended::done;
        }
        return a;
    }
    what = Ended::none;
    return -1;
}

void Axes::tick() {
    for (int a = 0; a < 4; ++a) {
        const Socket& s = sockets[a];
        if (step_high_[a]) {  // one tick high (25 µs ≫ the TMC2209's 100 ns)
            gpio_put(s.step, 0);
            step_high_[a] = false;
        }
        if (!ramp_[a].active()) continue;
        if (watch_[a] && gpio_get(role.axes[a].pin)) {
            ramp_[a].stop();
            triggered_[a] = true;
            finished_[a] = true;
            continue;
        }
        if (ramp_[a].tick()) {
            gpio_put(s.step, 1);
            step_high_[a] = true;
            pos_[a] = pos_[a] + dir_[a];
        }
        if (!ramp_[a].active()) finished_[a] = true;
    }
}

} // namespace pico_dispenser
