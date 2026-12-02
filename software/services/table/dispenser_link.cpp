#include "dispenser_link.hpp"

#include <iostream>

namespace buddy::table {

namespace bd = buddy::dispenser;
using namespace std::chrono;

namespace {

std::string axis_text(int axis) { return std::string(1, bd::axis_name(axis)); }

} // namespace

DispenserLink::DispenserLink(std::string role, std::string path, bool debug)
    : role_(std::move(role)), path_(std::move(path)), link_(role_ + " dispenser", bd::max_line, debug) {}

void DispenserLink::ensure() {
    if (link_.is_open() && !link_.lost()) return;
    try {
        link_.open(path_);
        ++epoch_;  // a fresh connection: settings and homes are unknown
        bd::Line buf;
        const uint16_t id = link_.next_id();
        const auto reply = link_.exchange(id, bd::format_request({.id = id, .op = bd::Op::hello}, buf), reply_timeout);
        if (!reply) throw HardwareError(role_ + " dispenser: no reply to HELLO on " + path_);
        const auto h = bd::parse_hello(*reply);
        if (!h) throw HardwareError(role_ + " dispenser: unexpected HELLO reply: " + *reply);
        if (h->protocol != bd::protocol_version)
            throw HardwareError(role_ + " dispenser: protocol version " + std::to_string(h->protocol) + ", need " +
                                std::to_string(bd::protocol_version) + ": deploy/deploy.sh --firmware=" + role_);
        if (h->role != role_)
            throw HardwareError(path_ + " is the " + std::string(h->role) + " dispenser, not the " + role_ + " one");
        firmware_ = h->firmware;
        // `* BOOT` comes with the first connection after a reset: this connection, already counted
        while (link_.events().pop(milliseconds(0))) {
        }
        std::cout << "[table] " << role_ << " dispenser connected, firmware " << firmware_ << std::endl;
    } catch (const LinkError& e) {
        link_.close();
        throw HardwareError(role_ + " dispenser: " + e.what());
    } catch (...) {
        link_.close();
        throw;
    }
}

void DispenserLink::drain_events() {
    while (const auto e = link_.events().pop(milliseconds(0))) {
        const auto m = bd::parse_message(*e);
        if (m && (m->kind == bd::Kind::off || m->kind == bd::Kind::boot)) {
            ++epoch_;
            std::cout << "[table] " << role_ << " dispenser: " << *e << std::endl;
        }
    }
}

std::uint64_t DispenserLink::epoch() {
    ensure();
    drain_events();
    return epoch_;
}

bd::Message DispenserLink::request(bd::Request r) {
    ensure();
    drain_events();
    r.id = link_.next_id();
    bd::Line buf;
    std::optional<std::string> line;
    try {
        line = link_.exchange(r.id, bd::format_request(r, buf), reply_timeout);
    } catch (const LinkError& e) {
        throw HardwareError(role_ + " dispenser: " + e.what());
    }
    if (!line) throw HardwareError(role_ + " dispenser: no reply to " + std::string(bd::format_request(r, buf)));
    const auto m = bd::parse_message(*line);
    if (!m || m->kind == bd::Kind::err)
        throw HardwareError(role_ + " dispenser refused " + std::string(bd::format_request(r, buf).substr(0, 40)) +
                            ": " + *line);
    return *m;
}

bd::Message DispenserLink::await_end(int axis, milliseconds timeout) {
    const auto deadline = steady_clock::now() + timeout;
    while (true) {
        const auto left = duration_cast<milliseconds>(deadline - steady_clock::now());
        if (left <= milliseconds(0) || link_.lost()) break;
        const auto e = link_.events().pop(std::min(left, milliseconds(100)));
        if (!e) continue;
        const auto m = bd::parse_message(*e);
        if (!m) continue;
        switch (m->kind) {
            case bd::Kind::done:
            case bd::Kind::homed:
                if (m->axis == axis) return *m;
                break;
            case bd::Kind::stall:
                throw HardwareError(role_ + " dispenser: axis " + axis_text(m->axis) + " stalled at step " +
                                    std::to_string(m->pos));
            case bd::Kind::fault:
                throw HardwareError(role_ + " dispenser: axis " + axis_text(m->axis) + " " + std::string(m->text));
            case bd::Kind::off:
            case bd::Kind::boot:
                ++epoch_;
                throw HardwareError(role_ + " dispenser: " + *e + " during a move");
            default:
                break;
        }
    }
    throw HardwareError(role_ + " dispenser: axis " + axis_text(axis) + " didn't finish in " +
                        std::to_string(timeout.count()) + " ms" + (link_.lost() ? " (link lost)" : ""));
}

void DispenserLink::driver(int axis, const DriverSettings& s) {
    request({.op = bd::Op::driver, .axis = axis, .a = s.run_ma, .b = s.hold_ma, .c = s.microsteps, .d = s.stall,
             .e = s.invert ? 1 : 0});
}

void DispenserLink::limit(int axis, std::int32_t min, std::int32_t max) {
    request({.op = bd::Op::limit, .axis = axis, .a = min, .b = max});
}

std::int32_t DispenserLink::move(int axis, std::int32_t steps, std::uint32_t speed, std::uint32_t accel) {
    request({.op = bd::Op::move, .axis = axis, .a = steps, .b = static_cast<std::int32_t>(speed),
             .c = static_cast<std::int32_t>(accel)});
    const double n = std::abs(static_cast<double>(steps));
    const auto ms = milliseconds(static_cast<long>(1000 * (n / speed + 2.0 * speed / accel)) + 1000);
    return await_end(axis, ms).pos;
}

void DispenserLink::home(int axis, std::int32_t steps, std::uint32_t speed) {
    request({.op = bd::Op::home, .axis = axis, .a = steps, .b = static_cast<std::int32_t>(speed)});
    const double n = std::abs(static_cast<double>(steps));
    await_end(axis, milliseconds(static_cast<long>(1000 * n / speed) + 2000));
}

bd::AxisStatus DispenserLink::status(int axis) { return request({.op = bd::Op::status, .axis = axis}).status; }

void DispenserLink::off() { request({.op = bd::Op::off, .axis = bd::all_axes}); }

void DispenserLink::ping() { request({.op = bd::Op::ping}); }

std::optional<std::string> DispenserLink::raw(const std::string& line) {
    ensure();
    try {
        return link_.exchange(reply_id(line), line + "\n", reply_timeout);
    } catch (const LinkError& e) {
        throw HardwareError(role_ + " dispenser: " + e.what());
    }
}

} // namespace buddy::table
