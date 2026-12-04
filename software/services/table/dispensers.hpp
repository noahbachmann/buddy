#pragma once
// The dispensers' sequences: what feed, take, stack and deal are in primitives of their boards (Board). Calibration
// in mm and mA, converted to steps here; every value marked ⚠️ is a guess until the hardware runs (#114 → "Fill in
// later"). Mechanics: parts/dispenser/README.md.
//
// Positions: each homed axis counts from its home (0) away from it, positive. The lift's home is its lowest point
// (the switch), the pusher's the notch in the right wall. The roller has no position worth keeping.

#include <cstdint>
#include <string>

#include "board.hpp"
#include "scanner.hpp"

namespace buddy::table {

struct AxisConfig {
    int axis = 0;  // socket: 0 X, 1 Y, 2 Z, 3 E (firmware/pico-dispenser/board.hpp)
    DriverSettings driver;
    double full_steps_per_mm = 1;
    double speed_mm_s = 10, accel_mm_s2 = 100;

    double steps_per_mm() const { return full_steps_per_mm * driver.microsteps; }
    std::int32_t steps(double mm) const;
    std::uint32_t speed() const;
    std::uint32_t accel() const;
};

struct HandConfig {
    // Roller Y: 0.27 mm of belt per full step (20:16 gears on the 4023). Feed (+) through the slot onto B, take (−)
    // out of the open left side. ≳ 0.31 m/s at the belt or the card stops short (README "Feed stops short").
    AxisConfig roller{.axis = 1, .driver = {.run_ma = 800, .hold_ma = 0, .microsteps = 16},  // ⚠️ current
                      .full_steps_per_mm = 1 / 0.27, .speed_mm_s = 320, .accel_mm_s2 = 4000};  // ⚠️ accel
    double feed_mm = 80;  // ⚠️ H's bottom card fully past the divider (card 91 mm, slot at x 72)
    double take_mm = 80;  // ⚠️ fully out of the left side onto the take belts

    // Lift Z: TR8×8 lead screw, 8 mm per turn → 25 full steps per mm. Homes down onto its switch.
    AxisConfig lift{.axis = 2, .driver = {.run_ma = 700, .hold_ma = 300, .microsteps = 16},  // ⚠️ currents
                    .full_steps_per_mm = 25, .speed_mm_s = 20, .accel_mm_s2 = 200};          // ⚠️ speeds
    double lift_push_mm = 76.2;  // ⚠️ plate top z 29.29 at home → 105.49 (divider top + 1, raised for the hold #115): calibrate once
    double lift_max_mm = 78.5;
    double lift_home_speed_mm_s = 5, lift_home_max_mm = 80;

    // Pusher X: TR8×8 as well. Homes against the notch's skin by StallGuard, pushes B 73.5 mm over H's chute
    // (home 2.5 behind the wall's face since 2026-12-04, parts push_clear: the first 2.5 mm reach the pile).
    AxisConfig pusher{.axis = 0, .driver = {.run_ma = 500, .hold_ma = 200, .microsteps = 16, .stall = 60},  // ⚠️ PLA: moderate
                      .full_steps_per_mm = 25, .speed_mm_s = 30, .accel_mm_s2 = 300};                      // ⚠️
    double push_mm = 73.5;
    double pusher_max_mm = 75.5;
    double pusher_home_speed_mm_s = 10, pusher_home_max_mm = 80;  // ⚠️ StallGuard needs some speed to read
};

// The hand dispenser (#93): pile H on the roller over the camera, pile B on the lift, the pusher. Configures and homes
// itself whenever the board's epoch changed (a fresh connection, a reset, its drivers timed out).
class HandDispenser {
public:
    HandDispenser(Board& board, Scanner& scanner, HandConfig cfg) : board_(board), scanner_(scanner), cfg_(cfg) {}

    void ready();  // configured and homed (at most once per epoch): lift down, lift up, pusher home, lift down
    void feed();   // H's bottom card onto B
    void take();   // H's bottom card out onto the take belts
    void stack();  // all of B onto H: lift up to the push height, pusher out and back, lift down
    Scan scan_bottom() { return scanner_.read(Camera::Hand); }

    Board& board() { return board_; }
    bool is_ready() const { return ready_epoch_ != 0 && ready_epoch_ == seen_epoch_; }

private:
    void configure();
    void lift_to(double mm);

    Board& board_;
    Scanner& scanner_;
    HandConfig cfg_;
    std::uint64_t ready_epoch_ = 0, seen_epoch_ = 0;
    std::int32_t lift_pos_ = 0;  // steps from home
};

// ⚠️ #94 is a concept: a roller that deals the deck's top card onto the take belts, a lift that homes on a switch.
// Inserts at the top and bottom come with its design.
struct DeckConfig {
    AxisConfig roller{.axis = 1, .driver = {.run_ma = 800, .hold_ma = 0, .microsteps = 16},
                      .full_steps_per_mm = 1 / 0.27, .speed_mm_s = 320, .accel_mm_s2 = 4000};
    double deal_mm = 80;
    AxisConfig lift{.axis = 2, .driver = {.run_ma = 700, .hold_ma = 300, .microsteps = 16},
                    .full_steps_per_mm = 25, .speed_mm_s = 20, .accel_mm_s2 = 200};
    double lift_max_mm = 70;
    double lift_home_speed_mm_s = 5, lift_home_max_mm = 80;
};

class DeckDispenser {
public:
    DeckDispenser(Board& board, DeckConfig cfg) : board_(board), cfg_(cfg) {}

    void ready();
    void deal();  // the deck's top card onto the take belts

    Board& board() { return board_; }
    bool is_ready() const { return ready_epoch_ != 0 && ready_epoch_ == seen_epoch_; }

private:
    Board& board_;
    DeckConfig cfg_;
    std::uint64_t ready_epoch_ = 0, seen_epoch_ = 0;
};

} // namespace buddy::table
