// Buddy dispenser board (SKR Pico): protocol v1 lines from the Pi (USB CDC, shared/dispenser_protocol.hpp) → the
// four steppers and the role's servos. Primitives only: the sequences live in the table service (D24). One source,
// built per role.
//
// Safety: drivers start off and need DRIVER (current) first; an axis with a home moves only once homed and inside
// its LIMIT; a servo moves only inside its SLIMIT; no line for 2 s after the last move turns every driver off and
// relaxes the servos (Pi or service gone; homes forgotten); a main loop stuck for 500 ms resets the board (hardware
// watchdog) → drivers off, no servo pulses.

#include "axes.hpp"
#include "board.hpp"
#include "servos.hpp"
#include "tmc.hpp"

#include "buddy/dispenser_protocol.hpp"
#include "buddy/tmc2209.hpp"

#include "hardware/watchdog.h"
#include "pico/stdio_usb.h"
#include "pico/stdlib.h"

#include <cstddef>
#include <string_view>

namespace bd = buddy::dispenser;
using namespace pico_dispenser;

namespace {

constexpr uint32_t watchdog_ms = 500;
constexpr int max_chars_per_loop = 256;  // bounded drain: a flood of input can't starve the watchdog

Axes axes;
Servos servos;
Tmc tmc;

uint32_t now_ms() { return to_ms_since_boot(get_absolute_time()); }

void send(std::string_view line) {
    stdio_put_string(line.data(), static_cast<int>(line.size()), false, true);  // \n → \r\n for terminals
}

std::string_view handle(std::string_view text, bd::Line& out) {
    auto parsed = bd::parse_request(text);
    if (auto* rej = std::get_if<bd::Rejected>(&parsed)) return bd::format_error(rej->id, rej->error, out);
    const auto& r = std::get<bd::Request>(parsed);
    const auto err = [&](bd::Error e) { return bd::format_error(r.id, e, out); };

    const bool all = r.axis == bd::all_axes;
    const bool servo_op = r.op == bd::Op::servo_limit || r.op == bd::Op::servo;
    if (servo_op && !Servos::exists(r.axis)) return err(bd::Error::bad_axis);
    if (r.op != bd::Op::hello && r.op != bd::Op::ping && !servo_op && !all && !Axes::exists(r.axis))
        return err(bd::Error::bad_axis);
    const int a = r.axis;

    switch (r.op) {
        case bd::Op::hello:
            return bd::format_hello(r.id, BUDDY_DISPENSER_VERSION, role.name, out);
        case bd::Op::ping:
            break;
        case bd::Op::status: {
            bd::AxisStatus s{.pos = axes.position(a), .homed = axes.homed(a), .moving = axes.moving(a),
                             .sw = Axes::has_home(a) && axes.pin_high(a)};
            if (axes.configured(a)) {
                if (const auto sg = tmc.read(sockets[a].uart_addr, buddy::tmc2209::reg::sg_result)) s.sg = static_cast<int>(*sg & 0x3FF);
            }
            return bd::format_status(r.id, s, out);
        }
        case bd::Op::driver: {
            if (axes.moving(a)) return err(bd::Error::busy);
            const DriverConfig c{.run_ma = static_cast<uint16_t>(r.a), .hold_ma = static_cast<uint16_t>(r.b),
                                 .microsteps = static_cast<uint16_t>(r.c), .stall = static_cast<uint8_t>(r.d),
                                 .invert = r.e != 0};
            // a failed write can leave the driver half set (direction, current): no moves until a DRIVER succeeds
            const bool ok = tmc.configure(sockets[a].uart_addr, c);
            axes.set_configured(a, ok, c.stall > 0);
            if (!ok) return err(bd::Error::driver);
            break;
        }
        case bd::Op::limit:
            if (!Axes::has_home(a)) return err(bd::Error::bad_args);  // the roller has no ends
            axes.limit(a, r.a, r.b);
            break;
        case bd::Op::move: {
            if (!axes.configured(a)) return err(bd::Error::no_driver);
            if (axes.moving(a)) return err(bd::Error::busy);
            if (Axes::has_home(a)) {
                if (!axes.homed(a)) return err(bd::Error::not_homed);
                if (!axes.limited(a)) return err(bd::Error::no_limit);
                if (!axes.in_limits(a, axes.position(a) + r.a)) return err(bd::Error::out_of_range);
            }
            if (r.a == 0) {  // nothing to move: OK, then DONE at once
                send(bd::format_ok(r.id, out));
                return bd::format_done(a, axes.position(a), out);
            }
            axes.move(a, r.a, static_cast<uint32_t>(r.b), static_cast<uint32_t>(r.c), now_ms());
            break;
        }
        case bd::Op::home:
            if (!Axes::has_home(a)) return err(bd::Error::bad_args);
            if (!axes.configured(a)) return err(bd::Error::no_driver);
            if (axes.moving(a)) return err(bd::Error::busy);
            axes.home(a, r.a, static_cast<uint32_t>(r.b), now_ms());
            break;
        case bd::Op::stop:
            for (int i = 0; i < 4; ++i)
                if (all ? Axes::exists(i) : i == a) axes.stop(i);
            break;
        case bd::Op::off:
            for (int i = 0; i < 4; ++i)
                if (all ? Axes::exists(i) : i == a) axes.off(i);
            if (all) servos.relax_all();
            break;
        case bd::Op::servo_limit:
            servos.limit(a, static_cast<uint16_t>(r.a), static_cast<uint16_t>(r.b));
            break;
        case bd::Op::servo:
            if (r.a == 0) {
                servos.relax(a);
                break;
            }
            if (!servos.limited(a)) return err(bd::Error::no_limit);
            if (!servos.in_limits(a, static_cast<uint16_t>(r.a))) return err(bd::Error::out_of_range);
            servos.move(a, static_cast<uint16_t>(r.a), static_cast<uint32_t>(r.b), now_ms());
            break;
    }
    return bd::format_ok(r.id, out);
}

void report(uint32_t now, bd::Line& out) {
    Ended what;
    for (int a = axes.poll(now, what); a >= 0; a = axes.poll(now, what)) {
        switch (what) {
            case Ended::done: send(bd::format_done(a, axes.position(a), out)); break;
            case Ended::homed: send(bd::format_homed(a, out)); break;
            case Ended::stall: send(bd::format_stall(a, axes.position(a), out)); break;
            case Ended::timeout: send(bd::format_fault(a, "home-timeout", out)); break;
            case Ended::none: return;
        }
    }
    uint16_t us = 0;
    for (int s = servos.poll(now, us); s >= 0; s = servos.poll(now, us)) send(bd::format_servo_done(s, us, out));
}

} // namespace

int main() {
    const bool watchdog_reset = watchdog_enable_caused_reboot();
    stdio_init_all();
    axes.init();
    servos.init();
    tmc.init();
    watchdog_enable(watchdog_ms, true);  // true: paused while a debugger halts the core

    bd::Line in{};
    std::size_t len = 0;
    bool overflow = false;  // drop the rest of a line longer than max_line
    bool boot_sent = false;
    uint32_t last_line_ms = now_ms();
    bd::Line out;

    while (true) {
        watchdog_update();
        const uint32_t now = now_ms();

        // Sent on the first connection after a reset: the host was gone while it happened, nobody would read it earlier.
        if (!boot_sent && stdio_usb_connected()) {
            send(bd::format_boot(BUDDY_DISPENSER_VERSION, role.name, watchdog_reset, out));
            boot_sent = true;
        }

        for (int i = 0; i < max_chars_per_loop; ++i) {
            const int c = stdio_getchar_timeout_us(0);
            if (c == PICO_ERROR_TIMEOUT) break;
            if (c == '\n' || c == '\r') {  // picocom sends \r or \r\n; empty lines are ignored
                if (overflow) send(bd::format_error(0, bd::Error::bad_args, out));
                else if (len > 0) {
                    const auto reply = handle({in.data(), len}, out);
                    if (!reply.empty()) send(reply);
                }
                if (overflow || len > 0) last_line_ms = now;
                len = 0;
                overflow = false;
            } else if (len < in.size() - 1) {
                in[len++] = static_cast<char>(c);
            } else {
                overflow = true;
            }
        }

        report(now, out);
        bool ramping = false;
        for (int s = 0; s < Servos::count; ++s) ramping = ramping || servos.ramping(s);
        if (axes.any_moving() || ramping) last_line_ms = now;  // the link timeout counts from the end of the last move

        if (now - last_line_ms >= bd::link_timeout_ms && (axes.any_enabled() || servos.any_active())) {
            for (int a = 0; a < 4; ++a)
                if (Axes::exists(a)) axes.off(a);
            servos.relax_all();
            send(bd::format_off("link", out));
        }

        sleep_ms(1);
    }
}
