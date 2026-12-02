// The firmware's pure parts for the dispensers' steppers: the step ramp and the TMC2209 datagrams.
#include <gtest/gtest.h>

#include <cmath>

#include "buddy/stepper_ramp.hpp"
#include "buddy/tmc2209.hpp"

using namespace buddy;

namespace {

struct RampRun {
    uint32_t steps = 0, ticks = 0, peak = 0;
    bool double_step = false;  // two steps on consecutive ticks: no low phase for the STEP pin
};

RampRun run(uint32_t steps, uint32_t speed, uint32_t accel) {
    stepper::Ramp r;
    r.start(steps, speed, accel);
    RampRun out;
    bool last = false;
    while (r.active() && out.ticks < 100 * stepper::tick_hz) {
        const bool s = r.tick();
        out.double_step |= s && last;
        last = s;
        out.steps += s;
        ++out.ticks;
        out.peak = std::max(out.peak, r.speed());
    }
    return out;
}

// Trapezoid time in seconds (triangle when the speed isn't reached).
double ideal_s(double steps, double v, double a) {
    const double ramp = v * v / a;  // steps to speed up and slow down
    if (ramp >= steps) return 2 * std::sqrt(steps / a);
    return 2 * v / a + (steps - ramp) / v;
}

} // namespace

TEST(StepperRamp, MakesExactlyTheStepsAsked) {
    for (const uint32_t steps : {1u, 2u, 7u, 100u, 3'333u, 50'000u}) {
        for (const uint32_t speed : {50u, 1'000u, 20'000u}) {
            if (steps / speed > 60) continue;  // the loop's cap
            const RampRun r = run(steps, speed, 20'000);
            EXPECT_EQ(r.steps, steps) << steps << " at " << speed;
            EXPECT_LE(r.peak, speed);
            EXPECT_FALSE(r.double_step);
        }
    }
}

TEST(StepperRamp, TakesAboutTheTrapezoidsTime) {
    struct Case { uint32_t steps, speed, accel; };
    for (const Case c : {Case{20'000, 10'000, 40'000}, Case{2'000, 10'000, 40'000}, Case{5'000, 3'000, 5'000}}) {
        const RampRun r = run(c.steps, c.speed, c.accel);
        const double t = static_cast<double>(r.ticks) / stepper::tick_hz;
        const double ideal = ideal_s(c.steps, c.speed, c.accel);
        EXPECT_NEAR(t, ideal, 0.1 * ideal + 0.02) << c.steps << " steps";
    }
}

TEST(StepperRamp, ReachesTopSpeedAndSlowsDownAtTheEnd) {
    stepper::Ramp r;
    r.start(40'000, 8'000, 20'000);
    uint32_t peak = 0;
    while (r.remaining() > 3) {
        r.tick();
        peak = std::max(peak, r.speed());
    }
    EXPECT_EQ(peak, 8'000u);
    // the slow-down starts within a millisecond of the ideal point: the last steps run at a few % of the top speed
    EXPECT_LE(r.speed(), 8'000u / 10);
}

TEST(StepperRamp, StopEndsAtOnce) {
    stepper::Ramp r;
    r.start(1'000, 1'000, 1'000);
    for (int i = 0; i < 1'000; ++i) r.tick();
    r.stop();
    EXPECT_FALSE(r.active());
    EXPECT_FALSE(r.tick());
}

TEST(Tmc2209, CrcAndDatagrams) {
    // a read of GCONF from address 0: the datasheet's / every driver library's first datagram
    EXPECT_EQ(tmc2209::read_request(0, tmc2209::reg::gconf), (tmc2209::ReadRequest{0x05, 0x00, 0x00, 0x48}));
    const auto w = tmc2209::write(2, tmc2209::reg::ihold_irun, 0x00081F10);
    EXPECT_EQ(w[0], 0x05);
    EXPECT_EQ(w[1], 2);
    EXPECT_EQ(w[2], 0x90);  // write bit
    EXPECT_EQ(w[3], 0x00);
    EXPECT_EQ(w[4], 0x08);
    EXPECT_EQ(w[5], 0x1F);
    EXPECT_EQ(w[6], 0x10);
    EXPECT_EQ(w[7], tmc2209::crc(w.data(), 7));

    tmc2209::Reply reply{0x05, 0xFF, tmc2209::reg::ifcnt, 0, 0, 0, 7, 0};
    reply[7] = tmc2209::crc(reply.data(), 7);
    EXPECT_EQ(tmc2209::parse_reply(reply, tmc2209::reg::ifcnt), 7u);
    EXPECT_EQ(tmc2209::parse_reply(reply, tmc2209::reg::gconf), std::nullopt);  // another register
    reply[6] = 8;
    EXPECT_EQ(tmc2209::parse_reply(reply, tmc2209::reg::ifcnt), std::nullopt);  // CRC off
}

TEST(Tmc2209, CurrentScale) {
    // small currents take the fine range (vsense)
    EXPECT_EQ(tmc2209::run_current(800), (tmc2209::Current{25, true}));
    EXPECT_EQ(tmc2209::run_current(1500).vsense, false);
    EXPECT_EQ(tmc2209::run_current(2000).cs, 31);  // clamped: CS 31 with 0.11 Ω is ~1.74 A rms
    for (const uint16_t ma : {200, 500, 800, 1000, 1200, 1500, 1700}) {
        const auto c = tmc2209::run_current(ma);
        const double got = tmc2209::current_ma(c);
        EXPECT_NEAR(got, ma, 0.5 * got / (c.cs + 1) + 1) << ma;  // within half a CS step
    }
    EXPECT_EQ(tmc2209::hold_cs(0, true), 0);
    EXPECT_LT(tmc2209::hold_cs(300, true), tmc2209::run_current(800).cs);
}

TEST(Tmc2209, RegisterValues) {
    EXPECT_EQ(tmc2209::gconf(false), 0x1C0u);
    EXPECT_EQ(tmc2209::gconf(true), 0x1C8u);
    EXPECT_EQ(tmc2209::ihold_irun(5, 20), 0x00081405u);
    EXPECT_EQ(tmc2209::mres(256), 0u);
    EXPECT_EQ(tmc2209::mres(16), 4u);
    EXPECT_EQ(tmc2209::mres(1), 8u);
    EXPECT_EQ(tmc2209::mres(12), std::nullopt);
    EXPECT_EQ(tmc2209::chopconf(0, false), 0x10000053u);
    EXPECT_EQ(tmc2209::chopconf(4, true), 0x14020053u);
}
