#pragma once
// Protocol v1 between the table service (Pi) and firmware/pico-dispenser (one SKR Pico per dispenser), over USB CDC.
// One ASCII line per message, '\n'-terminated ('\r' tolerated). Shared by both sides: plain C++20, no heap, no
// exceptions, no I/O. Same shape as motion_protocol.hpp (D17); decision D24.
//
// Primitives only: the sequences (feed = roller steps, stack = lift up, pusher out and back, …) live on the Pi.
// Axes are the board's stepper sockets X, Y, Z, E; which motor sits where is the role's (firmware board.hpp).
//
//   Pi → board  <id> HELLO | PING | STATUS <axis>
//               <id> DRIVER <axis> <run_ma> <hold_ma> <microsteps> <stall> <invert>   TMC2209 over UART
//                                                          stall = SGTHRS; 0 = StallGuard off (a HOME runs all its steps)
//               <id> LIMIT <axis> <min> <max>              soft limits, steps from home
//               <id> MOVE <axis> <steps> <speed> <accel>   relative (signed), steps/s, steps/s²
//               <id> HOME <axis> <steps> <speed>           towards the home (switch or stall), at most |steps|
//               <id> STOP <axis>|*                         at once, no ramp
//               <id> OFF <axis>|*                          driver off; a homed axis forgets its home; * also relaxes servos
//               <id> SLIMIT <servo> <min_us> <max_us>      a servo's pulse range (servo 0 = SERVOS header, 1 = RGB)
//               <id> SERVO <servo> <us> <ms>               ramp to us over ms (from relaxed: jumps); us 0 = relax
//   board → Pi  <id> OK | <id> OK buddy-dispenser <fw> <protocol> <role>
//               <id> OK status <pos> <homed> <moving> <pin> <sg> | <id> ERR <reason>   pin: switch or DIAG high
//               * DONE <axis> <pos> | * HOMED <axis> | * STALL <axis> <pos> | * FAULT <axis> <reason>
//               * SDONE <servo> <us> | * OFF <reason> | * BOOT <fw> <role> [watchdog]
//
// A MOVE or HOME is answered at once (accepted or not); it ends with DONE (MOVE), HOMED (HOME), STALL (a move hit
// something: stopped) or FAULT (HOME ran its steps without finding home, or the driver stopped answering).
// A SERVO with us > 0 ends with SDONE. Servos follow the drivers: relaxed (no pulse) by OFF * and the link timeout.
// SLIMIT/SERVO/SDONE came after v1's first firmware (0.1.0): an older board answers ERR unknown.

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string_view>
#include <variant>

namespace buddy::dispenser {

inline constexpr int protocol_version = 1;
inline constexpr std::size_t max_line = 80;    // incl. '\n'; longer lines are rejected whole
inline constexpr int axis_count = 4;           // X Y Z E: the SKR Pico's four TMC2209 sockets
inline constexpr int all_axes = -1;            // STOP * / OFF *
inline constexpr int32_t max_steps = 10'000'000;    // |MOVE|, |HOME|, |LIMIT|
inline constexpr uint32_t max_speed = 20'000;       // steps/s: one step per tick of the 40 kHz step timer, at most
inline constexpr uint32_t max_accel = 1'000'000;    // steps/s²
inline constexpr uint16_t max_current_ma = 2000;    // TMC2209 on the SKR Pico: 2 A rms
inline constexpr int link_timeout_ms = 2000;  // every driver off this long after the last line or move (homes lost)
inline constexpr int servo_count = 2;         // SERVOS header (0), RGB header (1); which exist is the role's
inline constexpr int32_t min_pulse_us = 500, max_pulse_us = 2500;  // hobby servo range; SLIMIT narrows it
inline constexpr int32_t max_ramp_ms = 10'000;

enum class Op : uint8_t { hello, ping, status, driver, limit, move, home, stop, off, servo_limit, servo };
enum class Error : uint8_t {
    bad_axis,      // no motor on this socket (no servo on this header) for the board's role
    no_driver,     // DRIVER not sent yet: no current set, the motor stays off
    not_homed,     // the axis has a home and isn't homed
    no_limit,      // the axis has a home and no LIMIT; the servo has no SLIMIT
    out_of_range,  // the move would leave the soft limits; the pulse is outside the servo's SLIMIT
    busy,          // the axis is still moving
    driver,        // the TMC2209 didn't answer on the UART
    bad_args,
    unknown,
};

constexpr std::string_view error_name(Error e) {
    switch (e) {
        case Error::bad_axis: return "bad-axis";
        case Error::no_driver: return "no-driver";
        case Error::not_homed: return "not-homed";
        case Error::no_limit: return "no-limit";
        case Error::out_of_range: return "out-of-range";
        case Error::busy: return "busy";
        case Error::driver: return "driver";
        case Error::bad_args: return "bad-args";
        case Error::unknown: return "unknown";
    }
    return "unknown";
}

constexpr char axis_name(int axis) { return axis >= 0 && axis < axis_count ? "XYZE"[axis] : '?'; }

struct Request {
    uint16_t id = 0;  // 1–65535, echoed by the reply
    Op op = Op::ping;
    int axis = 0;     // all but hello/ping; all_axes for STOP * / OFF *; servo_limit, servo: the servo
    int32_t a = 0;    // driver: run_ma; limit, servo_limit: min; move: steps; home: steps; servo: us
    int32_t b = 0;    // driver: hold_ma; limit, servo_limit: max; move: speed; home: speed; servo: ms
    int32_t c = 0;    // driver: microsteps; move: accel
    int32_t d = 0;    // driver: stall threshold (TMC2209 SGTHRS, 0–255)
    int32_t e = 0;    // driver: invert direction (0/1)
    bool operator==(const Request&) const = default;
};

// A line the board can't execute; it replies `<id> ERR <reason>` (id 0 if the id itself was unreadable).
struct Rejected {
    uint16_t id = 0;
    Error error = Error::bad_args;
    bool operator==(const Rejected&) const = default;
};

struct AxisStatus {
    int32_t pos = 0;
    bool homed = false, moving = false, sw = false;  // sw: the home switch is pressed (axes without one: false)
    int sg = 0;  // StallGuard result (0–510; low = loaded); 0 if not read
    bool operator==(const AxisStatus&) const = default;
};

enum class Kind : uint8_t { ok, status, err, done, homed, stall, fault, off, boot, servo_done };

// One line from the board. `text` points into the parsed line (or the caller's string when formatting).
struct Message {
    Kind kind = Kind::ok;
    uint16_t id = 0;        // ok, status, err
    Error error = Error::unknown;
    int axis = 0;           // done, homed, stall, fault; servo_done: the servo
    int32_t pos = 0;        // done, stall; servo_done: the pulse in us
    AxisStatus status{};    // status
    std::string_view text{};  // ok to HELLO: fw version; fault, off: reason; boot: fw version
    std::string_view role{};  // ok to HELLO, boot
    bool watchdog = false;  // boot: the hardware watchdog reset the board (firmware hung)
    bool operator==(const Message&) const = default;
};

struct Hello {
    std::string_view firmware;
    int protocol = 0;
    std::string_view role{};  // "hand" / "deck"
};

using Line = std::array<char, max_line>;

namespace detail {

// Splits on spaces; strips a trailing "\r" / "\n".
struct Tokens {
    std::string_view rest;

    explicit constexpr Tokens(std::string_view line) : rest(line) {
        while (!rest.empty() && (rest.back() == '\n' || rest.back() == '\r')) rest.remove_suffix(1);
    }
    constexpr std::string_view next() {
        while (!rest.empty() && rest.front() == ' ') rest.remove_prefix(1);
        std::size_t n = 0;
        while (n < rest.size() && rest[n] != ' ') ++n;
        auto t = rest.substr(0, n);
        rest.remove_prefix(n);
        return t;
    }
    constexpr bool done() {
        while (!rest.empty() && rest.front() == ' ') rest.remove_prefix(1);
        return rest.empty();
    }
};

// Decimal in [lo, hi], an optional leading '-'. Not std::from_chars: that's constexpr only from C++23.
constexpr std::optional<int32_t> number(std::string_view s, int32_t lo, int32_t hi) {
    bool neg = false;
    if (!s.empty() && s.front() == '-') {
        neg = true;
        s.remove_prefix(1);
    }
    if (s.empty() || s.size() > 10) return std::nullopt;
    int64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return std::nullopt;
        v = v * 10 + (c - '0');
    }
    if (neg) v = -v;
    if (v < lo || v > hi) return std::nullopt;
    return static_cast<int32_t>(v);
}

constexpr std::optional<int> axis(std::string_view s) {
    if (s.size() != 1) return std::nullopt;
    for (int i = 0; i < axis_count; ++i)
        if (s[0] == axis_name(i)) return i;
    return std::nullopt;
}

// Appends to a Line; overflow truncates, so formatting can't write out of bounds.
struct Writer {
    Line& buf;
    std::size_t n = 0;

    constexpr Writer& put(std::string_view s) {
        for (char c : s)
            if (n < buf.size()) buf[n++] = c;
        return *this;
    }
    constexpr Writer& put(char c) { return put(std::string_view(&c, 1)); }
    constexpr Writer& num(int64_t v) {
        if (v < 0) {
            put('-');
            v = -v;
        }
        char tmp[20];
        int i = 0;
        do tmp[i++] = static_cast<char>('0' + v % 10); while ((v /= 10) != 0);
        while (i > 0) put(tmp[--i]);
        return *this;
    }
    constexpr Writer& sp() { return put(' '); }
    constexpr std::string_view end() {
        if (n >= buf.size()) n = buf.size() - 1;  // the line end always fits
        buf[n++] = '\n';
        return {buf.data(), n};
    }
};

} // namespace detail

// Pi → board. Checks syntax and ranges that don't depend on the role or the axis state.
constexpr std::variant<Request, Rejected> parse_request(std::string_view line) {
    detail::Tokens t(line);
    const auto id = detail::number(t.next(), 1, 65535);
    if (!id) return Rejected{0, Error::bad_args};
    Request r{.id = static_cast<uint16_t>(*id)};
    const auto bad = [&](Error e) { return Rejected{r.id, e}; };
    const auto num = [&](int32_t lo, int32_t hi) { return detail::number(t.next(), lo, hi); };

    const auto cmd = t.next();
    if (cmd == "HELLO") {
        r.op = Op::hello;
    } else if (cmd == "PING") {
        r.op = Op::ping;
    } else if (cmd == "STOP" || cmd == "OFF") {
        r.op = cmd == "STOP" ? Op::stop : Op::off;
        const auto arg = t.next();
        if (arg == "*") {
            r.axis = all_axes;
        } else {
            const auto ax = detail::axis(arg);
            if (!ax) return bad(Error::bad_axis);
            r.axis = *ax;
        }
    } else if (cmd == "SLIMIT" || cmd == "SERVO") {
        r.op = cmd == "SLIMIT" ? Op::servo_limit : Op::servo;
        const auto n = num(0, servo_count - 1);
        if (!n) return bad(Error::bad_axis);
        r.axis = *n;
        if (r.op == Op::servo_limit) {
            const auto lo = num(min_pulse_us, max_pulse_us), hi = num(min_pulse_us, max_pulse_us);
            if (!lo || !hi || *lo >= *hi) return bad(Error::bad_args);
            r.a = *lo, r.b = *hi;
        } else {
            const auto us = num(0, max_pulse_us), ms = num(0, max_ramp_ms);
            if (!us || !ms || (*us != 0 && *us < min_pulse_us)) return bad(Error::bad_args);
            r.a = *us, r.b = *ms;
        }
    } else {
        if (cmd == "STATUS") r.op = Op::status;
        else if (cmd == "DRIVER") r.op = Op::driver;
        else if (cmd == "LIMIT") r.op = Op::limit;
        else if (cmd == "MOVE") r.op = Op::move;
        else if (cmd == "HOME") r.op = Op::home;
        else return bad(Error::unknown);
        const auto ax = detail::axis(t.next());
        if (!ax) return bad(Error::bad_axis);
        r.axis = *ax;
        switch (r.op) {
            case Op::driver: {
                const auto run = num(1, max_current_ma), hold = num(0, max_current_ma), micro = num(1, 256),
                           stall = num(0, 255), inv = num(0, 1);
                if (!run || !hold || !micro || !stall || !inv || *hold > *run) return bad(Error::bad_args);
                if ((*micro & (*micro - 1)) != 0) return bad(Error::bad_args);  // 1, 2, 4 … 256
                r.a = *run, r.b = *hold, r.c = *micro, r.d = *stall, r.e = *inv;
                break;
            }
            case Op::limit: {
                const auto lo = num(-max_steps, max_steps), hi = num(-max_steps, max_steps);
                if (!lo || !hi || *lo >= *hi) return bad(Error::bad_args);
                r.a = *lo, r.b = *hi;
                break;
            }
            case Op::move: {
                const auto steps = num(-max_steps, max_steps), speed = num(1, max_speed), accel = num(1, max_accel);
                if (!steps || !speed || !accel) return bad(Error::bad_args);
                r.a = *steps, r.b = *speed, r.c = *accel;
                break;
            }
            case Op::home: {
                const auto steps = num(-max_steps, max_steps), speed = num(1, max_speed);
                if (!steps || *steps == 0 || !speed) return bad(Error::bad_args);
                r.a = *steps, r.b = *speed;
                break;
            }
            default:
                break;
        }
    }
    if (!t.done()) return bad(Error::bad_args);
    return r;
}

constexpr std::string_view format_request(const Request& r, Line& buf) {
    detail::Writer w{buf};
    w.num(r.id).sp();
    const auto axis = [&] {
        if (r.axis == all_axes) w.put('*');
        else w.put(axis_name(r.axis));
    };
    switch (r.op) {
        case Op::hello: w.put("HELLO"); break;
        case Op::ping: w.put("PING"); break;
        case Op::status: w.put("STATUS "), axis(); break;
        case Op::driver:
            w.put("DRIVER "), axis();
            w.sp().num(r.a).sp().num(r.b).sp().num(r.c).sp().num(r.d).sp().num(r.e);
            break;
        case Op::limit: w.put("LIMIT "), axis(), w.sp().num(r.a).sp().num(r.b); break;
        case Op::move: w.put("MOVE "), axis(), w.sp().num(r.a).sp().num(r.b).sp().num(r.c); break;
        case Op::home: w.put("HOME "), axis(), w.sp().num(r.a).sp().num(r.b); break;
        case Op::stop: w.put("STOP "), axis(); break;
        case Op::off: w.put("OFF "), axis(); break;
        case Op::servo_limit: w.put("SLIMIT ").num(r.axis).sp().num(r.a).sp().num(r.b); break;
        case Op::servo: w.put("SERVO ").num(r.axis).sp().num(r.a).sp().num(r.b); break;
    }
    return w.end();
}

// Board → Pi. nullopt = not a protocol line (the Pi logs and ignores it).
constexpr std::optional<Message> parse_message(std::string_view line) {
    detail::Tokens t(line);
    const auto head = t.next();
    Message m;
    const auto axis_arg = [&]() -> bool {
        const auto ax = detail::axis(t.next());
        if (!ax) return false;
        m.axis = *ax;
        return true;
    };
    const auto pos_arg = [&]() -> bool {
        const auto p = detail::number(t.next(), INT32_MIN + 1, INT32_MAX);
        if (!p) return false;
        m.pos = *p;
        return true;
    };
    if (head == "*") {
        const auto ev = t.next();
        if (ev == "DONE" || ev == "STALL") {
            m.kind = ev == "DONE" ? Kind::done : Kind::stall;
            if (!axis_arg() || !pos_arg()) return std::nullopt;
        } else if (ev == "SDONE") {
            m.kind = Kind::servo_done;
            const auto n = detail::number(t.next(), 0, servo_count - 1);
            if (!n || !pos_arg()) return std::nullopt;
            m.axis = *n;
        } else if (ev == "HOMED") {
            m.kind = Kind::homed;
            if (!axis_arg()) return std::nullopt;
        } else if (ev == "FAULT") {
            m.kind = Kind::fault;
            if (!axis_arg()) return std::nullopt;
            m.text = t.next();
        } else if (ev == "OFF") {
            m.kind = Kind::off;
            m.text = t.next();
        } else if (ev == "BOOT") {
            m.kind = Kind::boot;
            m.text = t.next();
            m.role = t.next();
            if (m.text.empty() || m.role.empty()) return std::nullopt;
            const auto reason = t.next();
            if (reason == "watchdog") m.watchdog = true;
            else if (!reason.empty()) return std::nullopt;
        } else {
            return std::nullopt;
        }
        return t.done() ? std::optional(m) : std::nullopt;
    }

    const auto id = detail::number(head, 0, 65535);
    if (!id) return std::nullopt;
    m.id = static_cast<uint16_t>(*id);
    const auto status = t.next();
    if (status == "OK") {
        m.kind = Kind::ok;
        const auto extra = t.next();
        if (extra == "status") {
            m.kind = Kind::status;
            const auto pos = detail::number(t.next(), INT32_MIN + 1, INT32_MAX);
            const auto homed = detail::number(t.next(), 0, 1), moving = detail::number(t.next(), 0, 1),
                       sw = detail::number(t.next(), 0, 1), sg = detail::number(t.next(), 0, 1023);
            if (!pos || !homed || !moving || !sw || !sg) return std::nullopt;
            m.status = {*pos, *homed == 1, *moving == 1, *sw == 1, *sg};
        } else if (extra == "buddy-dispenser") {
            m.text = t.next();  // fw version; protocol version and role follow, read by parse_hello()
            t.next();
            m.role = t.next();
        } else if (!extra.empty()) {
            return std::nullopt;
        }
    } else if (status == "ERR") {
        m.kind = Kind::err;
        const auto reason = t.next();
        m.error = Error::unknown;  // also covers reasons from a newer firmware
        for (int e = 0; e <= static_cast<int>(Error::unknown); ++e)
            if (reason == error_name(static_cast<Error>(e))) m.error = static_cast<Error>(e);
    } else {
        return std::nullopt;
    }
    return t.done() ? std::optional(m) : std::nullopt;
}

// The OK reply to HELLO: "<id> OK buddy-dispenser <fw> <protocol> <role>".
constexpr std::optional<Hello> parse_hello(std::string_view line) {
    detail::Tokens t(line);
    t.next();
    if (t.next() != "OK" || t.next() != "buddy-dispenser") return std::nullopt;
    Hello h{.firmware = t.next()};
    const auto p = detail::number(t.next(), 1, 65535);
    h.role = t.next();
    if (h.firmware.empty() || !p || h.role.empty() || !t.done()) return std::nullopt;
    h.protocol = *p;
    return h;
}

constexpr std::string_view format_ok(uint16_t id, Line& buf) { return detail::Writer{buf}.num(id).put(" OK").end(); }

constexpr std::string_view format_hello(uint16_t id, std::string_view firmware, std::string_view role, Line& buf) {
    return detail::Writer{buf}.num(id).put(" OK buddy-dispenser ").put(firmware).sp().num(protocol_version).sp()
        .put(role).end();
}

constexpr std::string_view format_status(uint16_t id, const AxisStatus& s, Line& buf) {
    return detail::Writer{buf}.num(id).put(" OK status ").num(s.pos).sp().num(s.homed).sp().num(s.moving).sp()
        .num(s.sw).sp().num(s.sg).end();
}

constexpr std::string_view format_error(uint16_t id, Error e, Line& buf) {
    return detail::Writer{buf}.num(id).put(" ERR ").put(error_name(e)).end();
}

constexpr std::string_view format_done(int axis, int32_t pos, Line& buf) {
    return detail::Writer{buf}.put("* DONE ").put(axis_name(axis)).sp().num(pos).end();
}

constexpr std::string_view format_stall(int axis, int32_t pos, Line& buf) {
    return detail::Writer{buf}.put("* STALL ").put(axis_name(axis)).sp().num(pos).end();
}

constexpr std::string_view format_servo_done(int servo, int32_t us, Line& buf) {
    return detail::Writer{buf}.put("* SDONE ").num(servo).sp().num(us).end();
}

constexpr std::string_view format_homed(int axis, Line& buf) {
    return detail::Writer{buf}.put("* HOMED ").put(axis_name(axis)).end();
}

constexpr std::string_view format_fault(int axis, std::string_view reason, Line& buf) {
    return detail::Writer{buf}.put("* FAULT ").put(axis_name(axis)).sp().put(reason).end();
}

constexpr std::string_view format_off(std::string_view reason, Line& buf) {
    return detail::Writer{buf}.put("* OFF ").put(reason).end();
}

constexpr std::string_view format_boot(std::string_view firmware, std::string_view role, bool watchdog, Line& buf) {
    detail::Writer w{buf};
    w.put("* BOOT ").put(firmware).sp().put(role);
    if (watchdog) w.put(" watchdog");
    return w.end();
}

} // namespace buddy::dispenser
