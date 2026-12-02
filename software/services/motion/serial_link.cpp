#include "serial_link.hpp"

#include <iostream>

namespace buddy::motion {

std::string SerialLink::open(const std::string& path, std::span<const Joint> limits) {
    link_.open(path);
    try {
        const auto hello = request({.op = Op::hello});
        if (!hello) throw LinkError("no reply to HELLO");
        const auto h = parse_hello(hello->line);
        if (!h) throw LinkError("unexpected HELLO reply: " + hello->line);
        if (h->protocol != protocol_version)
            throw LinkError("protocol version " + std::to_string(h->protocol) + ", need " +
                            std::to_string(protocol_version) + ": deploy/deploy.sh --firmware");
        std::string firmware(h->firmware);
        for (const auto& j : limits) {
            const auto r = request({.op = Op::limit, .channel = j.channel, .a = j.min_us, .b = j.max_us});
            if (!r || r->kind != Kind::ok)
                throw LinkError("LIMIT " + std::string(j.name) + " refused: " + (r ? r->line : "no reply"));
        }
        // `* BOOT` arrives with the first connection after a reset, before the handshake's replies: not a reset
        // during this session. Drop it and whatever else was queued.
        while (auto e = events().pop(std::chrono::milliseconds(0)))
            if (e->starts_with("* BOOT") && e->ends_with("watchdog"))
                std::cout << "[motion] the Pico's hardware watchdog had reset it (firmware hung)" << std::endl;
        return firmware;
    } catch (...) {
        close();
        throw;
    }
}

std::optional<Reply> SerialLink::request(Request r) {
    r.id = link_.next_id();
    Line buf;
    const auto line = link_.exchange(r.id, format_request(r, buf), reply_timeout);
    if (!line) return std::nullopt;
    const auto m = parse_message(*line);
    Reply reply{.line = *line};
    if (m) {
        reply.kind = m->kind;
        reply.error = m->error;
        reply.us = m->us;
    } else {
        reply.kind = Kind::err;  // not a protocol line
    }
    return reply;
}

std::optional<std::string> SerialLink::raw(const std::string& line) {
    return link_.exchange(reply_id(line), line + "\n", reply_timeout);
}

} // namespace buddy::motion
