#include "touch.hpp"

#include <charconv>
#include <linux/input.h>

namespace farmer_touch {
namespace {

// Whitespace-separated fields; false if a number doesn't parse.
struct Fields {
    std::string_view rest;
    std::string_view word() {
        size_t b = rest.find_first_not_of(" \t\r\n");
        if (b == std::string_view::npos) return rest = {}, std::string_view{};
        size_t e = rest.find_first_of(" \t\r\n", b);
        std::string_view w = rest.substr(b, e == std::string_view::npos ? std::string_view::npos : e - b);
        rest = e == std::string_view::npos ? std::string_view{} : rest.substr(e);
        return w;
    }
    bool number(int& out) {
        std::string_view w = word();
        if (w.empty()) return false;
        auto [p, ec] = std::from_chars(w.data(), w.data() + w.size(), out);
        return ec == std::errc{} && p == w.data() + w.size();
    }
    bool done() { return word().empty(); }
};

bool in(int v, int lo, int hi) { return v >= lo && v <= hi; }

}  // namespace

std::optional<Line> parse(std::string_view text) {
    Fields f{text};
    std::string_view op = f.word();
    if (op.size() != 1) return std::nullopt;
    Line l{};
    switch (op[0]) {
    case 'd':
    case 'm':
        l.op = Op::down;
        if (!f.number(l.id) || !f.number(l.x) || !f.number(l.y) || !f.number(l.pressure) || !f.number(l.major))
            return std::nullopt;
        if (!in(l.id, 0, kMaxContacts - 1) || !in(l.x, 0, 65535) || !in(l.y, 0, 65535) || !in(l.pressure, 1, 255) ||
            !in(l.major, 1, 255))
            return std::nullopt;
        break;
    case 'u':
        l.op = Op::up;
        if (!f.number(l.id) || !in(l.id, 0, kMaxContacts - 1)) return std::nullopt;
        break;
    case 'c':
        l.op = Op::commit;
        break;
    case 'w':
        l.op = Op::wait;
        if (!f.number(l.ms) || !in(l.ms, 0, 10000)) return std::nullopt;
        break;
    case 's':
        l.op = Op::sync;
        l.token = f.word();
        if (l.token.empty() || l.token.size() > 32) return std::nullopt;
        break;
    default:
        return std::nullopt;
    }
    if (!f.done()) return std::nullopt;
    return l;
}

bool Touch::apply(const Line& l) {
    if (l.op == Op::down) {
        contacts_[l.id] = {true, l.x, l.y, l.pressure, l.major};
        return true;
    }
    if (l.op == Op::up) {
        contacts_[l.id].down = false;
        return true;
    }
    return false;
}

bool Touch::any_down() const {
    for (const auto& c : contacts_)
        if (c.down) return true;
    return false;
}

std::vector<Event> Touch::frame() {
    std::vector<Event> ev;
    bool any = false;
    for (int i = 0; i < kMaxContacts; ++i) {
        const Contact& c = contacts_[i];
        if (!c.down) continue;
        any = true;
        ev.push_back({EV_ABS, ABS_MT_TRACKING_ID, i});
        ev.push_back({EV_ABS, ABS_MT_POSITION_X, c.x});
        ev.push_back({EV_ABS, ABS_MT_POSITION_Y, c.y});
        ev.push_back({EV_ABS, ABS_MT_PRESSURE, c.pressure});
        ev.push_back({EV_ABS, ABS_MT_TOUCH_MAJOR, c.major});
        ev.push_back({EV_SYN, SYN_MT_REPORT, 0});
    }
    if (!any) ev.push_back({EV_SYN, SYN_MT_REPORT, 0});
    if (any != touching_) {
        ev.push_back({EV_KEY, BTN_TOUCH, any ? 1 : 0});
        touching_ = any;
    }
    ev.push_back({EV_SYN, SYN_REPORT, 0});
    return ev;
}

std::vector<Event> Touch::release() {
    if (!any_down() && !touching_) return {};
    for (auto& c : contacts_) c.down = false;
    return frame();
}

}  // namespace farmer_touch
