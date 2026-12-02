#include "dispensers.hpp"

#include <algorithm>
#include <cmath>

namespace buddy::table {

namespace {

std::uint32_t per_s(double mm, const AxisConfig& a, std::uint32_t max) {
    const double v = std::lround(mm * a.steps_per_mm());
    return static_cast<std::uint32_t>(std::clamp(v, 1.0, static_cast<double>(max)));
}

} // namespace

std::int32_t AxisConfig::steps(double mm) const { return static_cast<std::int32_t>(std::lround(mm * steps_per_mm())); }
std::uint32_t AxisConfig::speed() const { return per_s(speed_mm_s, *this, dispenser::max_speed); }
std::uint32_t AxisConfig::accel() const { return per_s(accel_mm_s2, *this, dispenser::max_accel); }

Scan NoScanner::read(Camera c) {
    throw HardwareError(c == Camera::Hand ? "no card reader yet (#113): nothing reads the hand camera"
                                          : "no camera over the take belts (#94/#95)");
}

void HandDispenser::configure() {
    board_.driver(cfg_.roller.axis, cfg_.roller.driver);
    board_.driver(cfg_.lift.axis, cfg_.lift.driver);
    board_.driver(cfg_.pusher.axis, cfg_.pusher.driver);
    board_.limit(cfg_.lift.axis, -cfg_.lift.steps(1), cfg_.lift.steps(cfg_.lift_max_mm));
    board_.limit(cfg_.pusher.axis, -cfg_.pusher.steps(1), cfg_.pusher.steps(cfg_.pusher_max_mm));
}

void HandDispenser::ready() {
    const std::uint64_t e = board_.epoch();
    seen_epoch_ = e;
    if (e == ready_epoch_) return;
    configure();
    // The pusher can only come home over the lift's edge with the lift up (README "Push"): lift home, up, pusher
    // home, lift down. ⚠️ A pusher left out over the divider rests on it while the lift homes underneath.
    board_.home(cfg_.lift.axis, -cfg_.lift.steps(cfg_.lift_home_max_mm),
                per_s(cfg_.lift_home_speed_mm_s, cfg_.lift, dispenser::max_speed));
    lift_pos_ = 0;
    lift_to(cfg_.lift_push_mm);
    board_.home(cfg_.pusher.axis, -cfg_.pusher.steps(cfg_.pusher_home_max_mm),
                per_s(cfg_.pusher_home_speed_mm_s, cfg_.pusher, dispenser::max_speed));
    lift_to(0);
    ready_epoch_ = e;
}

void HandDispenser::lift_to(double mm) {
    const std::int32_t delta = cfg_.lift.steps(mm) - lift_pos_;
    if (delta != 0) lift_pos_ = board_.move(cfg_.lift.axis, delta, cfg_.lift.speed(), cfg_.lift.accel());
}

void HandDispenser::feed() {
    ready();
    board_.move(cfg_.roller.axis, cfg_.roller.steps(cfg_.feed_mm), cfg_.roller.speed(), cfg_.roller.accel());
}

void HandDispenser::take() {
    ready();
    board_.move(cfg_.roller.axis, -cfg_.roller.steps(cfg_.take_mm), cfg_.roller.speed(), cfg_.roller.accel());
}

void HandDispenser::stack() {
    ready();
    lift_to(cfg_.lift_push_mm);
    const auto& p = cfg_.pusher;
    const std::int32_t out = board_.move(p.axis, p.steps(cfg_.push_mm), p.speed(), p.accel());
    board_.move(p.axis, -out, p.speed(), p.accel());  // back home over the lift's edge, lift still up
    lift_to(0);
}

void DeckDispenser::ready() {
    const std::uint64_t e = board_.epoch();
    seen_epoch_ = e;
    if (e == ready_epoch_) return;
    board_.driver(cfg_.roller.axis, cfg_.roller.driver);
    board_.driver(cfg_.lift.axis, cfg_.lift.driver);
    board_.limit(cfg_.lift.axis, -cfg_.lift.steps(1), cfg_.lift.steps(cfg_.lift_max_mm));
    board_.home(cfg_.lift.axis, -cfg_.lift.steps(cfg_.lift_home_max_mm),
                per_s(cfg_.lift_home_speed_mm_s, cfg_.lift, dispenser::max_speed));
    ready_epoch_ = e;
}

void DeckDispenser::deal() {
    ready();
    board_.move(cfg_.roller.axis, cfg_.roller.steps(cfg_.deal_mm), cfg_.roller.speed(), cfg_.roller.accel());
}

} // namespace buddy::table
