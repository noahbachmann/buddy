// Touch helper for the farmer phone (#103): script lines on stdin → multi-touch protocol A frames on the
// touchscreen node. Pure part (parsing, frame building) here, tested on the host; main.cpp does the I/O.
//
// Lines (raw touchscreen coordinates; the service maps the game's landscape px):
//   d <id> <x> <y> <pressure> <major>   finger id down (or moved, if already down)
//   m <id> <x> <y> <pressure> <major>   same as d: the frame decides what changed
//   u <id>                              finger id up
//   c                                   commit: write one frame with every finger down
//   w <ms>                              sleep (0..10000)
//   s <token>                           sync: print "s <token>" once every line before it is done
// Anything else is ignored. EOF lifts every finger (no stuck touch if the service dies).
#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <string_view>
#include <vector>

namespace farmer_touch {

inline constexpr int kMaxContacts = 10;   // ABS_MT_TRACKING_ID 0..10 on the P20 Lite

struct Contact {
    bool down = false;
    int x = 0, y = 0, pressure = 0, major = 0;
};

// One input_event without the timestamp (the kernel fills it in on write).
struct Event {
    uint16_t type;
    uint16_t code;
    int32_t value;
    bool operator==(const Event&) const = default;
};

enum class Op { down, up, commit, wait, sync };

struct Line {
    Op op;
    int id = 0, x = 0, y = 0, pressure = 0, major = 0;
    int ms = 0;
    std::string_view token;
};

// nullopt: not a line we know (or out of range): skipped.
std::optional<Line> parse(std::string_view line);

class Touch {
public:
    // Applies d/m/u; returns false for other ops.
    bool apply(const Line& l);
    // The frame for the current contacts (protocol A): per finger TRACKING_ID, X, Y, PRESSURE, TOUCH_MAJOR,
    // SYN_MT_REPORT; none down = one empty SYN_MT_REPORT; BTN_TOUCH on change; SYN_REPORT.
    std::vector<Event> frame();
    // Every finger up (EOF): the frame to write, empty if none was down.
    std::vector<Event> release();
    bool any_down() const;

private:
    std::array<Contact, kMaxContacts> contacts_{};
    bool touching_ = false;
};

}  // namespace farmer_touch
