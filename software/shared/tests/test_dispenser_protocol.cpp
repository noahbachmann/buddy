#include <gtest/gtest.h>

#include "buddy/dispenser_protocol.hpp"

#include <string>

using namespace buddy::dispenser;

namespace {

Request req(std::string_view line) {
    auto r = parse_request(line);
    EXPECT_TRUE(std::holds_alternative<Request>(r)) << line;
    return std::holds_alternative<Request>(r) ? std::get<Request>(r) : Request{};
}

Rejected rejected(std::string_view line) {
    auto r = parse_request(line);
    EXPECT_TRUE(std::holds_alternative<Rejected>(r)) << line;
    return std::holds_alternative<Rejected>(r) ? std::get<Rejected>(r) : Rejected{};
}

std::string str(std::string_view s) { return std::string(s); }

} // namespace

// constexpr: the firmware can't throw, the checks hold at compile time too.
static_assert(std::get<Request>(parse_request("7 MOVE Y -300 1200 8000\n")) ==
              Request{.id = 7, .op = Op::move, .axis = 1, .a = -300, .b = 1200, .c = 8000});

TEST(DispenserProtocol, ParsesRequests) {
    EXPECT_EQ(req("1 HELLO"), (Request{.id = 1, .op = Op::hello}));
    EXPECT_EQ(req("65535 PING\r\n"), (Request{.id = 65535, .op = Op::ping}));
    EXPECT_EQ(req("2 STATUS E"), (Request{.id = 2, .op = Op::status, .axis = 3}));
    EXPECT_EQ(req("3 DRIVER X 800 200 16 60 1"),
              (Request{.id = 3, .op = Op::driver, .axis = 0, .a = 800, .b = 200, .c = 16, .d = 60, .e = 1}));
    EXPECT_EQ(req("4 LIMIT Z -10 1600"), (Request{.id = 4, .op = Op::limit, .axis = 2, .a = -10, .b = 1600}));
    EXPECT_EQ(req("5 HOME Z -40000 800"), (Request{.id = 5, .op = Op::home, .axis = 2, .a = -40000, .b = 800}));
    EXPECT_EQ(req("6 STOP *"), (Request{.id = 6, .op = Op::stop, .axis = all_axes}));
    EXPECT_EQ(req("7 OFF Y"), (Request{.id = 7, .op = Op::off, .axis = 1}));
    EXPECT_EQ(req("  8   MOVE  X 10   1  1 "), (Request{.id = 8, .op = Op::move, .axis = 0, .a = 10, .b = 1, .c = 1}));
    EXPECT_EQ(req("9 SLIMIT 1 1000 2000"), (Request{.id = 9, .op = Op::servo_limit, .axis = 1, .a = 1000, .b = 2000}));
    EXPECT_EQ(req("10 SERVO 0 1500 3000"), (Request{.id = 10, .op = Op::servo, .axis = 0, .a = 1500, .b = 3000}));
    EXPECT_EQ(req("11 SERVO 0 0 0"), (Request{.id = 11, .op = Op::servo, .axis = 0}));  // relax
}

TEST(DispenserProtocol, RejectsBadRequests) {
    EXPECT_EQ(rejected("HELLO"), (Rejected{0, Error::bad_args}));
    EXPECT_EQ(rejected("0 PING"), (Rejected{0, Error::bad_args}));
    EXPECT_EQ(rejected("9 FLY"), (Rejected{9, Error::unknown}));
    EXPECT_EQ(rejected("9 MOVE W 1 1 1"), (Rejected{9, Error::bad_axis}));
    EXPECT_EQ(rejected("9 MOVE x 1 1 1"), (Rejected{9, Error::bad_axis}));
    EXPECT_EQ(rejected("9 STOP"), (Rejected{9, Error::bad_axis}));
    EXPECT_EQ(rejected("9 MOVE X 1 0 1"), (Rejected{9, Error::bad_args}));            // speed 0
    EXPECT_EQ(rejected("9 MOVE X 1 20001 1"), (Rejected{9, Error::bad_args}));        // over max_speed
    EXPECT_EQ(rejected("9 MOVE X 10000001 1 1"), (Rejected{9, Error::bad_args}));     // over max_steps
    EXPECT_EQ(rejected("9 MOVE X 1 1"), (Rejected{9, Error::bad_args}));              // accel missing
    EXPECT_EQ(rejected("9 MOVE X 1 1 1 1"), (Rejected{9, Error::bad_args}));          // one too many
    EXPECT_EQ(rejected("9 MOVE X 1x 1 1"), (Rejected{9, Error::bad_args}));
    EXPECT_EQ(rejected("9 MOVE X - 1 1"), (Rejected{9, Error::bad_args}));
    EXPECT_EQ(rejected("9 HOME X 0 100"), (Rejected{9, Error::bad_args}));            // no direction
    EXPECT_EQ(rejected("9 LIMIT X 5 5"), (Rejected{9, Error::bad_args}));
    EXPECT_EQ(rejected("9 DRIVER X 800 900 16 0 0"), (Rejected{9, Error::bad_args}));  // hold > run
    EXPECT_EQ(rejected("9 DRIVER X 2001 0 16 0 0"), (Rejected{9, Error::bad_args}));
    EXPECT_EQ(rejected("9 DRIVER X 800 0 12 0 0"), (Rejected{9, Error::bad_args}));    // not a power of two
    EXPECT_EQ(rejected("9 DRIVER X 800 0 16 256 0"), (Rejected{9, Error::bad_args}));
    EXPECT_EQ(rejected("9 DRIVER X 800 0 16 0 2"), (Rejected{9, Error::bad_args}));
    EXPECT_EQ(rejected("9 SERVO 2 1500 0"), (Rejected{9, Error::bad_axis}));
    EXPECT_EQ(rejected("9 SERVO X 1500 0"), (Rejected{9, Error::bad_axis}));
    EXPECT_EQ(rejected("9 SERVO 0 499 0"), (Rejected{9, Error::bad_args}));     // under the servo range, not 0
    EXPECT_EQ(rejected("9 SERVO 0 2501 0"), (Rejected{9, Error::bad_args}));
    EXPECT_EQ(rejected("9 SERVO 0 1500 10001"), (Rejected{9, Error::bad_args}));  // over max_ramp_ms
    EXPECT_EQ(rejected("9 SERVO 0 1500"), (Rejected{9, Error::bad_args}));
    EXPECT_EQ(rejected("9 SLIMIT 0 1500 1500"), (Rejected{9, Error::bad_args}));
    EXPECT_EQ(rejected("9 SLIMIT 0 400 1500"), (Rejected{9, Error::bad_args}));
}

TEST(DispenserProtocol, RequestsRoundTrip) {
    const Request all[] = {
        {.id = 1, .op = Op::hello},
        {.id = 2, .op = Op::ping},
        {.id = 3, .op = Op::status, .axis = 2},
        {.id = 4, .op = Op::driver, .axis = 1, .a = 1200, .b = 300, .c = 256, .d = 255, .e = 0},
        {.id = 5, .op = Op::limit, .axis = 0, .a = -max_steps, .b = max_steps},
        {.id = 6, .op = Op::move, .axis = 3, .a = -max_steps, .b = static_cast<int32_t>(max_speed),
         .c = static_cast<int32_t>(max_accel)},
        {.id = 7, .op = Op::home, .axis = 0, .a = 22000, .b = 1},
        {.id = 8, .op = Op::stop, .axis = all_axes},
        {.id = 65535, .op = Op::off, .axis = 1},
        {.id = 9, .op = Op::servo_limit, .axis = 1, .a = min_pulse_us, .b = max_pulse_us},
        {.id = 10, .op = Op::servo, .axis = 0, .a = max_pulse_us, .b = max_ramp_ms},
    };
    for (const auto& r : all) {
        Line buf;
        const auto line = format_request(r, buf);
        ASSERT_EQ(line.back(), '\n');
        ASSERT_LE(line.size(), max_line);
        EXPECT_EQ(req(line), r) << line;
    }
}

TEST(DispenserProtocol, MessagesRoundTrip) {
    Line buf;
    EXPECT_EQ(parse_message(format_ok(12, buf)), (Message{.kind = Kind::ok, .id = 12}));
    const AxisStatus st{.pos = -1234, .homed = true, .moving = false, .sw = true, .sg = 510};
    EXPECT_EQ(parse_message(format_status(13, st, buf)), (Message{.kind = Kind::status, .id = 13, .status = st}));
    EXPECT_EQ(parse_message(format_error(14, Error::not_homed, buf)),
              (Message{.kind = Kind::err, .id = 14, .error = Error::not_homed}));
    for (int e = 0; e <= static_cast<int>(Error::unknown); ++e) {
        const auto m = parse_message(format_error(1, static_cast<Error>(e), buf));
        ASSERT_TRUE(m);
        EXPECT_EQ(m->error, static_cast<Error>(e));
    }
    EXPECT_EQ(parse_message(format_done(1, -42, buf)), (Message{.kind = Kind::done, .axis = 1, .pos = -42}));
    EXPECT_EQ(parse_message(format_stall(0, 9000, buf)), (Message{.kind = Kind::stall, .axis = 0, .pos = 9000}));
    EXPECT_EQ(parse_message(format_homed(2, buf)), (Message{.kind = Kind::homed, .axis = 2}));
    EXPECT_EQ(parse_message(format_fault(2, "home-timeout", buf)),
              (Message{.kind = Kind::fault, .axis = 2, .text = "home-timeout"}));
    EXPECT_EQ(parse_message(format_off("link", buf)), (Message{.kind = Kind::off, .text = "link"}));
    EXPECT_EQ(parse_message(format_servo_done(1, 1850, buf)), (Message{.kind = Kind::servo_done, .axis = 1, .pos = 1850}));
    EXPECT_EQ(parse_message(format_boot("0.1.0", "hand", true, buf)),
              (Message{.kind = Kind::boot, .text = "0.1.0", .role = "hand", .watchdog = true}));
    EXPECT_EQ(parse_message(format_boot("0.1.0", "deck", false, buf)),
              (Message{.kind = Kind::boot, .text = "0.1.0", .role = "deck"}));
}

TEST(DispenserProtocol, Hello) {
    Line buf;
    const auto line = format_hello(3, "0.1.0", "hand", buf);
    EXPECT_EQ(str(line), "3 OK buddy-dispenser 0.1.0 1 hand\n");
    const auto h = parse_hello(line);
    ASSERT_TRUE(h);
    EXPECT_EQ(h->firmware, "0.1.0");
    EXPECT_EQ(h->protocol, protocol_version);
    EXPECT_EQ(h->role, "hand");
    EXPECT_EQ(parse_message(line), (Message{.kind = Kind::ok, .id = 3, .text = "0.1.0", .role = "hand"}));
    EXPECT_FALSE(parse_hello("3 OK buddy-dispenser 0.1.0 1"));   // no role
    EXPECT_FALSE(parse_hello("3 OK buddy-motion 0.1.0 1"));      // the other Pico
}

TEST(DispenserProtocol, IgnoresNonProtocolLines) {
    EXPECT_FALSE(parse_message(""));
    EXPECT_FALSE(parse_message("hello from printf"));
    EXPECT_FALSE(parse_message("* DONE Q 1"));
    EXPECT_FALSE(parse_message("* DONE X"));
    EXPECT_FALSE(parse_message("* SDONE 2 1500"));
    EXPECT_FALSE(parse_message("* SDONE 0"));
    EXPECT_FALSE(parse_message("* BOOT 0.1.0"));
    EXPECT_FALSE(parse_message("* BOOT 0.1.0 hand reset"));
    EXPECT_FALSE(parse_message("4 OK status 1 1 0"));
    EXPECT_FALSE(parse_message("4 MAYBE"));
    EXPECT_EQ(parse_message("4 ERR something-new")->error, Error::unknown);
}

TEST(DispenserProtocol, FormattingNeverOverflows) {
    Line buf;
    const std::string long_text(200, 'x');
    const auto line = format_fault(0, long_text, buf);
    EXPECT_EQ(line.size(), max_line);
    EXPECT_EQ(line.back(), '\n');
}
