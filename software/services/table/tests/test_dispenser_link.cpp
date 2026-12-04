// DispenserLink against a fake dispenser firmware on a pseudo-terminal: the handshake, moves that wait for their
// end, the board's refusals and events, a lost link.
#include <gtest/gtest.h>

#include <map>
#include <string>
#include <thread>

#include "dispenser_link.hpp"
#include "pty_peer.hpp"

using namespace buddy::table;
namespace bd = buddy::dispenser;
using namespace std::chrono_literals;

namespace {

// Answers like firmware/pico-dispenser would: OK at once, then the move's end as an event.
class FakeFirmware : public PtyPeer {
public:
    std::string role = "hand";
    std::string stall_axis;  // a move on this axis ends with STALL
    bool silent_moves = false;

    FakeFirmware() : PtyPeer([this](const std::string& line) { return firmware(line); }) {}

    std::string firmware(const std::string& line) {
        bd::Line out, ev;
        const auto parsed = bd::parse_request(line);
        if (const auto* rej = std::get_if<bd::Rejected>(&parsed)) return std::string(bd::format_error(rej->id, rej->error, out));
        const auto& r = std::get<bd::Request>(parsed);
        switch (r.op) {
            case bd::Op::hello: return std::string(bd::format_hello(r.id, "test", role, out));
            case bd::Op::status: return std::string(bd::format_status(r.id, {.pos = pos[r.axis], .homed = true}, out));
            case bd::Op::move: {
                const std::string ok(bd::format_ok(r.id, out));
                if (silent_moves) return ok;
                if (stall_axis == std::string(1, bd::axis_name(r.axis))) return ok + std::string(bd::format_stall(r.axis, 7, ev));
                pos[r.axis] += r.a;
                return ok + std::string(bd::format_done(r.axis, pos[r.axis], ev));
            }
            case bd::Op::home:
                pos[r.axis] = 0;
                return std::string(bd::format_ok(r.id, out)) + std::string(bd::format_homed(r.axis, ev));
            default: return std::string(bd::format_ok(r.id, out));
        }
    }

    std::map<int, int> pos;
};

std::string without_id(const std::string& line) { return line.substr(line.find(' ') + 1); }

} // namespace

TEST(DispenserLink, HandshakeOnFirstUseAndMovesWaitForTheirEnd) {
    FakeFirmware fw;
    DispenserLink link("hand", fw.path());
    EXPECT_FALSE(link.connected());
    const auto e = link.epoch();
    EXPECT_TRUE(link.connected());
    EXPECT_EQ(link.firmware(), "test");
    link.driver(1, {.run_ma = 800, .hold_ma = 0, .microsteps = 16, .stall = 0, .invert = true});
    EXPECT_EQ(link.move(1, 4741, 18963, 237'000), 4741);
    EXPECT_EQ(link.move(1, -41, 18963, 237'000), 4700);
    link.home(2, -32000, 2000);
    EXPECT_EQ(link.status(2).pos, 0);
    EXPECT_EQ(link.epoch(), e);  // nothing happened in between
    const auto got = fw.received();
    ASSERT_EQ(got.size(), 6u);
    EXPECT_EQ(without_id(got[0]), "HELLO");
    EXPECT_EQ(without_id(got[1]), "DRIVER Y 800 0 16 0 1");
    EXPECT_EQ(without_id(got[2]), "MOVE Y 4741 18963 237000");
    EXPECT_EQ(without_id(got[4]), "HOME Z -32000 2000");
}

TEST(DispenserLink, TheWrongBoardIsRefused) {
    FakeFirmware fw;
    fw.role = "deck";
    DispenserLink link("hand", fw.path());
    try {
        link.epoch();
        FAIL() << "no throw";
    } catch (const HardwareError& e) {
        EXPECT_NE(std::string(e.what()).find("is the deck dispenser"), std::string::npos) << e.what();
    }
    EXPECT_FALSE(link.connected());
}

TEST(DispenserLink, MissingDevice) {
    DispenserLink link("hand", "/nonexistent/rift-hand-disp");
    EXPECT_THROW(link.epoch(), HardwareError);
}

TEST(DispenserLink, RefusalsStallsAndTimeoutsThrow) {
    FakeFirmware fw;
    DispenserLink link("hand", fw.path());
    fw.answer = [&](const std::string& line) {
        bd::Line out;
        if (line.ends_with("LIMIT Z 0 100")) return std::string(bd::format_error(static_cast<uint16_t>(std::stoi(line)), bd::Error::busy, out));
        return fw.firmware(line);
    };
    EXPECT_THROW(link.limit(2, 0, 100), HardwareError);
    fw.stall_axis = "X";
    try {
        link.move(0, 2000, 1000, 10'000);
        FAIL() << "no throw";
    } catch (const HardwareError& e) {
        EXPECT_NE(std::string(e.what()).find("stalled at step 7"), std::string::npos) << e.what();
    }
    fw.silent_moves = true;
    const auto t0 = std::chrono::steady_clock::now();
    EXPECT_THROW(link.move(1, 10, 1000, 10'000), HardwareError);  // ~1 s margin past the move's own time
    EXPECT_LT(std::chrono::steady_clock::now() - t0, 3s);
}

TEST(DispenserLink, TheBoardsOffOrResetBumpsTheEpoch) {
    FakeFirmware fw;
    DispenserLink link("hand", fw.path());
    const auto e = link.epoch();
    fw.send("* OFF link\n");  // the board's link timeout while nobody pinged
    std::this_thread::sleep_for(100ms);
    EXPECT_EQ(link.epoch(), e + 1);
    fw.send("* BOOT 0.1.0 hand watchdog\n");
    std::this_thread::sleep_for(100ms);
    EXPECT_EQ(link.epoch(), e + 2);
    fw.send("* DONE Y 5\n");  // a stray end: no reset
    std::this_thread::sleep_for(100ms);
    EXPECT_EQ(link.epoch(), e + 2);
}

TEST(DispenserLink, AnUnpluggedBoardFailsTheMove) {
    FakeFirmware fw;
    DispenserLink link("hand", fw.path());
    link.epoch();
    fw.silent_moves = true;
    std::thread unplug([&] {
        std::this_thread::sleep_for(200ms);
        fw.unplug();
    });
    try {
        link.move(1, 100'000, 1000, 10'000);
        FAIL() << "no throw";
    } catch (const HardwareError& e) {
        EXPECT_NE(std::string(e.what()).find("link lost"), std::string::npos) << e.what();
    }
    unplug.join();
    EXPECT_FALSE(link.connected());
}
