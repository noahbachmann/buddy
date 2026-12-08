#pragma once
// BTT SKR Pico V1.0 (RP2040): the pin map from docs/03-hand-dispenser/wiring.html → "Pin map for the firmware", and
// what each role puts on the four stepper sockets. One firmware, built per role (-DROLE=hand|deck, D24).

#include <array>
#include <cstdint>

namespace pico_dispenser {

struct Socket {
    uint8_t step, dir, en;  // EN active low
    uint8_t uart_addr;      // TMC2209 address on the shared UART
};

// X Y Z E, as the protocol's axes 0–3
inline constexpr std::array<Socket, 4> sockets = {{
    {11, 10, 12, 0},  // X
    {6, 5, 7, 2},     // Y
    {19, 28, 2, 1},   // Z (Z1)
    {14, 13, 15, 3},  // E
}};

// One UART to all four drivers: TX and RX share the PDN_UART wire through a resistor, so every byte comes back.
inline constexpr uint8_t uart_tx = 8, uart_rx = 9;  // uart1
inline constexpr uint32_t uart_baud = 115'200;      // TMC2209 detects the baud rate itself

enum class Home : uint8_t {
    absent,  // no motor on this socket for the role: bad-axis
    none,    // never homes, no limits (the roller: a belt that runs either way)
    sw,      // a switch, NC to ground, pull-up: high = pressed. A broken wire reads pressed: the safe side
    sw_no,   // a switch, NO to ground, pull-up: low = pressed. A broken wire reads released ⚠️
    stall,   // StallGuard on the driver's DIAG pin (high = stall), with the socket's DIAG jumper fitted
};

struct Axis {
    Home home = Home::absent;
    uint8_t pin = 0;  // sw: the switch; stall: DIAG. The same pin also stops a move that runs into a stall.
};

// The protocol's servos 0 and 1: the SERVOS header (GPIO29) and the RGB header (GPIO24, also the board's own RGB
// LED: it shows garbage while a servo runs). Both reach their header unfiltered, no level shifter (schematic).
// RGB's pin order is GND · IO24 · 5V: a servo's lead needs re-pinning (wiring sheet → Servos).
inline constexpr std::array<uint8_t, 2> servo_gpio = {29, 24};

struct Role {
    const char* name;
    std::array<Axis, 4> axes;
    std::array<bool, 2> servos;  // which servo headers the role uses
};

// Hand dispenser (#93, parts/dispenser/README.md): pusher X homes against the right wall's skin by stall (X-DIAG →
// GPIO4), roller Y never homes, lift Z homes down onto the switch on Z-STOP (GPIO25). E: the spare (graveyard hold, later).
// Dev's endstop board (#100) closes S to − when pressed (bench 2026-12-04): NO.
// The hold (#115, #124): its stop on SERVOS, its tray on RGB.
inline constexpr Role hand{"hand", {{{Home::stall, 4}, {Home::none, 0}, {Home::sw_no, 25}, {Home::absent, 0}}},
                           {true, true}};

// Deck dispenser (#94, concept only): ⚠️ provisional, like the hand dispenser's roller and lift until it's designed.
// The comb's servo on SERVOS (D25).
inline constexpr Role deck{"deck", {{{Home::absent, 0}, {Home::none, 0}, {Home::sw, 25}, {Home::absent, 0}}},
                           {true, false}};

#if defined(BUDDY_ROLE_HAND)
inline constexpr const Role& role = hand;
#elif defined(BUDDY_ROLE_DECK)
inline constexpr const Role& role = deck;
#else
#error "build with -DROLE=hand or -DROLE=deck"
#endif

} // namespace pico_dispenser
