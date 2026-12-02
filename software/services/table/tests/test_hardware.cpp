// The dispensers' sequences and the hardware backend against a recording fake board: which primitives each op
// becomes, homing once per epoch, and a table command whose hardware stalls failing `hardware`.
#include <gtest/gtest.h>

#include <deque>
#include <functional>
#include <map>
#include <string>
#include <vector>

#include <nlohmann/json.hpp>

#include "hardware.hpp"
#include "table.hpp"

using namespace buddy::table;

namespace {

// Records every primitive as text ("move Y 4741"); `fail` throws on a matching op, like a stall.
class FakeBoard : public Board {
public:
    explicit FakeBoard(std::string name) : name_(std::move(name)) {}

    std::uint64_t e = 1;
    std::vector<std::string> ops;
    std::function<bool(const std::string&)> fail = [](const std::string&) { return false; };
    std::map<int, std::int32_t> pos;

    const std::string& name() const override { return name_; }
    std::uint64_t epoch() override { return e; }
    void driver(int axis, const DriverSettings& s) override {
        record("driver " + ax(axis) + " " + std::to_string(s.run_ma) + " " + std::to_string(s.microsteps));
    }
    void limit(int axis, std::int32_t min, std::int32_t max) override {
        record("limit " + ax(axis) + " " + std::to_string(min) + " " + std::to_string(max));
    }
    std::int32_t move(int axis, std::int32_t steps, std::uint32_t, std::uint32_t) override {
        record("move " + ax(axis) + " " + std::to_string(steps));
        return pos[axis] += steps;
    }
    void home(int axis, std::int32_t steps, std::uint32_t) override {
        record("home " + ax(axis) + " " + (steps < 0 ? "-" : "+"));
        pos[axis] = 0;
    }
    buddy::dispenser::AxisStatus status(int axis) override { return {.pos = pos[axis]}; }
    void off() override { record("off"); }
    void ping() override { ++pings; }

    int pings = 0;
    std::vector<std::string> take() { return std::exchange(ops, {}); }

private:
    static std::string ax(int a) { return std::string(1, buddy::dispenser::axis_name(a)); }
    void record(const std::string& op) {
        if (fail(op)) throw HardwareError(name_ + ": " + op + " stalled");
        ops.push_back(op);
    }
    std::string name_;
};

// Scans per camera from a queue; an empty queue reads Empty.
class CannedScanner : public Scanner {
public:
    std::map<Camera, std::deque<Scan>> queue;
    Scan read(Camera c) override {
        auto& q = queue[c];
        if (q.empty()) return {};
        Scan s = q.front();
        q.pop_front();
        return s;
    }
    void code(Camera c, const std::string& code, int times = 1) {
        for (int i = 0; i < times; ++i) queue[c].push_back({Scan::Kind::Code, code});
    }
};

const HandConfig hand_cfg{};
const int feed_steps = hand_cfg.roller.steps(hand_cfg.feed_mm);
const int push_up = hand_cfg.lift.steps(hand_cfg.lift_push_mm);
const int push_out = hand_cfg.pusher.steps(hand_cfg.push_mm);

std::vector<std::string> homing() {
    return {"driver Y 800 16", "driver Z 700 16", "driver X 500 16",
            "limit Z -400 28000", "limit X -400 29200",
            "home Z -", "move Z " + std::to_string(push_up), "home X -", "move Z " + std::to_string(-push_up)};
}

std::vector<std::string> stacking() {
    return {"move Z " + std::to_string(push_up), "move X " + std::to_string(push_out),
            "move X " + std::to_string(-push_out), "move Z " + std::to_string(-push_up)};
}

} // namespace

TEST(TableHardware, StepsFromMillimetres) {
    EXPECT_EQ(feed_steps, 4741);  // 80 mm at 0.27 mm per full step, 16 microsteps
    EXPECT_EQ(hand_cfg.roller.speed(), 18963u);  // 0.32 m/s
    EXPECT_EQ(push_up, 27100);  // 67.75 mm of TR8x8 at 16 microsteps
}

TEST(TableHardware, HandDispenserHomesOncePerEpoch) {
    FakeBoard board("hand");
    CannedScanner scanner;
    HandDispenser hand(board, scanner, hand_cfg);
    EXPECT_FALSE(hand.is_ready());
    hand.feed();
    auto want = homing();
    want.push_back("move Y " + std::to_string(feed_steps));
    EXPECT_EQ(board.take(), want);
    EXPECT_TRUE(hand.is_ready());

    hand.take();
    hand.stack();
    want = {"move Y " + std::to_string(-feed_steps)};
    for (const auto& s : stacking()) want.push_back(s);
    EXPECT_EQ(board.take(), want);

    board.e = 2;  // the board reset or its drivers timed out: settings and homes are gone
    hand.feed();
    want = homing();
    want.push_back("move Y " + std::to_string(feed_steps));
    EXPECT_EQ(board.take(), want);
}

TEST(TableHardware, AFailedHomingIsTriedAgain) {
    FakeBoard board("hand");
    CannedScanner scanner;
    HandDispenser hand(board, scanner, hand_cfg);
    board.fail = [](const std::string& op) { return op == "home X -"; };
    EXPECT_THROW(hand.feed(), HardwareError);
    EXPECT_FALSE(hand.is_ready());
    board.fail = [](const std::string&) { return false; };
    board.take();
    hand.feed();
    EXPECT_EQ(board.take().front(), homing().front());  // from the start
}

TEST(TableHardware, BackendRefusesWhatTheMechanismCantDo) {
    FakeBoard board("hand");
    CannedScanner scanner;
    HandDispenser hand(board, scanner, hand_cfg);
    std::vector<std::string> log;
    HardwareBackend backend(hand, nullptr, scanner, [&](const std::string& s) { log.push_back(s); });
    EXPECT_THROW(backend.stack(Pile::H, Pile::B), HardwareError);
    EXPECT_THROW(backend.feed(Pile::B, Pile::H), HardwareError);
    EXPECT_THROW(backend.take(Pile::B), HardwareError);
    EXPECT_THROW(backend.scan(Pile::B), HardwareError);
    EXPECT_THROW(backend.deal(Pile::Deck), HardwareError);  // no deck dispenser
    EXPECT_TRUE(board.ops.empty());
    // virtual ops: logged once per kind
    backend.place(Place::Base, 3);
    backend.place(Place::Bf0, 4);
    backend.turn(3, true);
    backend.deal(Pile::Runes);
    EXPECT_EQ(log.size(), 3u);
}

TEST(TableHardware, TableDrivesTheDispensers) {
    FakeBoard hand_board("hand"), deck_board("deck");
    CannedScanner scanner;
    HandDispenser hand(hand_board, scanner, hand_cfg);
    DeckDispenser deck(deck_board, DeckConfig{});
    HardwareBackend backend(hand, &deck, scanner, [](const std::string&) {});
    Table table(backend, {.confirm_reads = 1, .post_check = false});

    const auto setup = table.execute({.kind = CommandKind::Setup, .seq = 1, .legend = "LEG", .champion = "CHAMP",
                                      .deck = 10, .runes = 4});
    ASSERT_EQ(setup.back().kind, EventKind::Done);
    EXPECT_EQ(hand_board.take(), homing());  // ready before the first deal
    EXPECT_FALSE(deck_board.take().empty());

    scanner.code(Camera::Spot, "A");
    scanner.code(Camera::Spot, "B");
    scanner.code(Camera::Spot, "C");
    const auto dealt = table.execute({.kind = CommandKind::Deal, .seq = 2, .from = Source::Deck, .to = Place::Hand, .n = 3});
    ASSERT_EQ(dealt.back().kind, EventKind::Done) << dealt.back().message;
    EXPECT_EQ(deck_board.take().size(), 3u);  // one roller move per card
    EXPECT_TRUE(hand_board.take().empty());   // onto H by hand until #95

    scanner.code(Camera::Hand, "B");  // after one feed, B is at the bottom
    const auto played = table.execute({.kind = CommandKind::Play, .seq = 3, .to = Place::Base,
                                       .id = dealt.back().cards[1].id});
    ASSERT_EQ(played.back().kind, EventKind::Done) << played.back().message;
    std::vector<std::string> want = {"move Y " + std::to_string(feed_steps), "move Y " + std::to_string(-feed_steps)};
    for (const auto& s : stacking()) want.push_back(s);
    EXPECT_EQ(hand_board.take(), want);
    // the rotated hand: C (H's rest), then A (fed onto B)
    EXPECT_EQ(played.back().hand, (std::vector<CardRef>{dealt.back().cards[2], dealt.back().cards[0]}));

    // the pusher jams: the play fails `hardware`
    hand_board.fail = [](const std::string& op) { return op.starts_with("move X"); };
    scanner.code(Camera::Hand, "A");
    const auto jammed = table.execute({.kind = CommandKind::Play, .seq = 4, .to = Place::Base,
                                       .id = dealt.back().cards[0].id});
    EXPECT_EQ(jammed.back().kind, EventKind::Failed);
    EXPECT_EQ(jammed.back().reason, FailReason::Hardware);
    EXPECT_NE(jammed.back().message.find("stalled"), std::string::npos);
    EXPECT_EQ(backend.status()["hand"]["error"], "hand: move X " + std::to_string(push_out) + " stalled");
}
