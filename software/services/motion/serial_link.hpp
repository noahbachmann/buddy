#pragma once
// The Pi end of protocol v1 on /dev/buddy-pico: the shared LineLink (port, reader thread, id-matched replies,
// `* …` events, lost after an I/O error or 3 timeouts) plus the handshake: HELLO (protocol version must match) →
// LIMIT per joint.

#include <chrono>
#include <cstdint>
#include <optional>
#include <span>
#include <string>

#include "buddy/line_link.hpp"
#include "buddy/motion_protocol.hpp"
#include "joints.hpp"

namespace buddy::motion {

using buddy::LinkError;

struct Reply {
    Kind kind = Kind::ok;  // ok or err
    Error error = Error::unknown;
    uint16_t us = 0;  // ok: clamped pulse (0 = not clamped)
    std::string line{};
};

class SerialLink {
public:
    static constexpr auto reply_timeout = std::chrono::milliseconds(500);
    static constexpr int max_timeouts = LineLink::max_timeouts;

    explicit SerialLink(bool debug = false) : link_("motion", max_line, debug) {}

    // Opens the port and shakes hands. Returns the firmware version. Throws LinkError (port missing or busy,
    // no or wrong HELLO, a LIMIT refused); the port is closed again then.
    std::string open(const std::string& path, std::span<const Joint> limits);
    void close() { link_.close(); }
    bool is_open() const { return link_.is_open(); }
    // Reader thread saw an error or the device vanished: close() and open() again.
    bool lost() const { return link_.lost(); }

    // Sends a request (the link sets its id) and waits for the reply. nullopt = no reply within reply_timeout.
    // Throws LinkError on a write error, a lost link or the max_timeouts-th timeout in a row.
    std::optional<Reply> request(Request r);
    // One hand-written protocol line with its own id (--raw): the reply line, nullopt on timeout.
    std::optional<std::string> raw(const std::string& line);

    // Unsolicited `* …` lines (DONE, RELAXED, BOOT), without the line end.
    BlockingQueue<std::string>& events() { return link_.events(); }

private:
    LineLink link_;
};

} // namespace buddy::motion
