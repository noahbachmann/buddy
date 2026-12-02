#pragma once
// The Pi end of a Pico's USB serial port, for the line protocols with request ids (motion_protocol.hpp,
// dispenser_protocol.hpp): owns the port, one request in flight at a time.
//
// A reader thread splits incoming lines: `<id> …` replies wake the waiting exchange(), `* …` lines go to events().
// The protocol's handshake is the owner's (open() only opens). The link counts as lost after a read/write error, a
// vanished device, or max_timeouts reply timeouts in a row; the owner then closes and opens again.

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>

#include "buddy/queue.hpp"

namespace buddy {

struct LinkError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

class LineLink {
public:
    static constexpr int max_timeouts = 3;

    // tag: log prefix ("motion"); max_line: longer garbage without a line end is dropped
    LineLink(std::string tag, std::size_t max_line, bool debug = false)
        : tag_(std::move(tag)), max_line_(max_line), debug_(debug) {}
    ~LineLink() { close(); }
    LineLink(const LineLink&) = delete;
    LineLink& operator=(const LineLink&) = delete;

    // Opens the port (raw, exclusive flock) and starts the reader. Throws LinkError (missing, busy).
    void open(const std::string& path);
    void close();
    bool is_open() const { return fd_ >= 0; }
    // Reader thread saw an error or the device vanished: close() and open() again.
    bool lost() const { return lost_.load(); }

    // The next request id, 1–65535.
    uint16_t next_id();
    // Sends `line` (with its '\n') and waits for the reply line with `id`. nullopt = none within `timeout`.
    // Throws LinkError on a write error, a lost link or the max_timeouts-th timeout in a row.
    std::optional<std::string> exchange(uint16_t id, std::string_view line, std::chrono::milliseconds timeout);

    // Unsolicited `* …` lines, without the line end.
    BlockingQueue<std::string>& events() { return events_; }

private:
    void read_loop();
    void on_line(const std::string& line);
    void write_line(std::string_view line);

    std::string tag_;
    std::size_t max_line_;
    bool debug_;
    int fd_ = -1;
    std::thread reader_;
    std::atomic<bool> stop_{false};
    std::atomic<bool> lost_{false};
    uint16_t next_id_ = 1;
    int timeouts_ = 0;

    std::mutex mutex_;  // guards the pending reply
    std::condition_variable cv_;
    uint16_t waiting_for_ = 0;
    std::optional<std::string> reply_;

    BlockingQueue<std::string> events_;
};

// "17 OK" → 17; 0 for lines without a numeric id
uint16_t reply_id(std::string_view line);

} // namespace buddy
