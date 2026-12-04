#pragma once
// The Pi end of the dispenser protocol on /dev/rift-hand-disp or /dev/rift-deck-disp: a Board over the shared LineLink.
// Opens on first use and after a lost link (HELLO: protocol version and role must match); a reconnect, `* BOOT` or
// `* OFF` bumps epoch(). One request in flight; a move waits for its DONE/STALL/FAULT with a timeout from its length.

#include <chrono>
#include <optional>
#include <string>

#include "board.hpp"
#include "buddy/line_link.hpp"

namespace buddy::table {

class DispenserLink : public Board {
public:
    static constexpr auto reply_timeout = std::chrono::milliseconds(500);

    // role: what the board must say in its HELLO ("hand"); path: its device
    DispenserLink(std::string role, std::string path, bool debug = false);

    const std::string& name() const override { return role_; }
    std::uint64_t epoch() override;
    void driver(int axis, const DriverSettings& s) override;
    void limit(int axis, std::int32_t min, std::int32_t max) override;
    std::int32_t move(int axis, std::int32_t steps, std::uint32_t speed, std::uint32_t accel) override;
    void home(int axis, std::int32_t steps, std::uint32_t speed) override;
    dispenser::AxisStatus status(int axis) override;
    void off() override;
    void ping() override;

    bool connected() const { return link_.is_open() && !link_.lost(); }
    const std::string& firmware() const { return firmware_; }
    void close() { link_.close(); }
    // One hand-written protocol line with its own id (--hw raw): the reply line, nullopt on timeout.
    std::optional<std::string> raw(const std::string& line);

private:
    void ensure();          // open + HELLO if needed; throws HardwareError
    void drain_events();    // events that came while idle (OFF, BOOT) → epoch
    dispenser::Message request(dispenser::Request r);  // OK/status reply; ERR or no reply → HardwareError
    // Waits for the end of the move on `axis`: DONE / HOMED → its message; STALL, FAULT, OFF, BOOT → HardwareError.
    dispenser::Message await_end(int axis, std::chrono::milliseconds timeout);

    std::string role_, path_, firmware_;
    LineLink link_;
    std::uint64_t epoch_ = 0;
};

} // namespace buddy::table
