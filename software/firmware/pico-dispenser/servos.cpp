#include "servos.hpp"

#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "hardware/pwm.h"

namespace pico_dispenser {

void Servos::init() {
    for (int s = 0; s < count; ++s) {
        const uint pin = servo_gpio[s];
        if (!exists(s) || pin >= NUM_BANK0_GPIOS) continue;  // bound: else GCC sees RP2350's slice 8+ in the SDK macro
        pwm_config cfg = pwm_get_default_config();
        pwm_config_set_clkdiv(&cfg, static_cast<float>(clock_get_hz(clk_sys)) / 1'000'000.0f);  // 1 MHz tick
        pwm_config_set_wrap(&cfg, 19'999);                                                       // 20 ms period
        pwm_init(pwm_gpio_to_slice_num(pin), &cfg, false);
        pwm_set_gpio_level(pin, 0);
        pwm_set_enabled(pwm_gpio_to_slice_num(pin), true);
        gpio_set_function(pin, GPIO_FUNC_PWM);
    }
}

bool Servos::any_active() const {
    for (const auto& c : ch_)
        if (c.pulse_us != 0) return true;
    return false;
}

void Servos::limit(int s, uint16_t min_us, uint16_t max_us) {
    auto& c = ch_[s];
    c.min_us = min_us;
    c.max_us = max_us;
    if ((c.pulse_us != 0 && !in_limits(s, c.pulse_us)) || (c.ramping && !in_limits(s, c.target_us))) relax(s);
}

void Servos::move(int s, uint16_t us, uint32_t ms, uint32_t now_ms) {
    auto& c = ch_[s];
    if (c.pulse_us == 0) {
        set(s, us);
        ms = 0;
    }
    c.start_us = c.pulse_us;
    c.target_us = us;
    c.start_ms = now_ms;
    c.ramp_ms = ms;
    c.ramping = true;
}

void Servos::relax(int s) {
    ch_[s].ramping = false;
    set(s, 0);
}

void Servos::relax_all() {
    for (int s = 0; s < count; ++s)
        if (exists(s)) relax(s);
}

int Servos::poll(uint32_t now_ms, uint16_t& us) {
    for (int s = 0; s < count; ++s) {
        auto& c = ch_[s];
        if (!c.ramping) continue;
        const uint32_t elapsed = now_ms - c.start_ms;
        if (elapsed >= c.ramp_ms) {
            c.ramping = false;
            set(s, c.target_us);
            us = c.target_us;
            return s;
        }
        const int delta = static_cast<int>(c.target_us) - c.start_us;
        set(s, static_cast<uint16_t>(c.start_us + delta * static_cast<int>(elapsed) / static_cast<int>(c.ramp_ms)));
    }
    return -1;
}

void Servos::set(int s, uint16_t us) {
    ch_[s].pulse_us = us;
    pwm_set_gpio_level(servo_gpio[s], us);
}

} // namespace pico_dispenser
