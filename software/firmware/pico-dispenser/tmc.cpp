#include "tmc.hpp"

#include "board.hpp"

#include "buddy/tmc2209.hpp"

#include "hardware/gpio.h"
#include "hardware/uart.h"
#include "pico/time.h"

namespace tmc = buddy::tmc2209;

namespace pico_dispenser {

namespace {

constexpr uint32_t byte_timeout_us = 2000;  // a byte at 115200 takes 87 µs; the reply starts within ~8 bit times
// Quiet bus after every datagram, written or answered. Measured on the SKR Pico (2026-12-04): 100 µs lost 1–6 of
// DRIVER's 6 writes and every read straight after a read; 1 ms: 60/60 DRIVERs clean. Costs ~9 ms per DRIVER.
constexpr uint32_t datagram_gap_us = 1000;

uart_inst_t* port() { return uart1; }

bool get(uint8_t& b) {
    if (!uart_is_readable_within_us(port(), byte_timeout_us)) return false;
    b = static_cast<uint8_t>(uart_getc(port()));
    return true;
}

template <typename A>
void send(const A& bytes) {
    uart_write_blocking(port(), bytes.data(), bytes.size());
    uint8_t echo;
    for (std::size_t i = 0; i < bytes.size(); ++i)
        if (!get(echo)) return;  // the wire echoes every byte; no echo = no board power, the read fails anyway
}

} // namespace

void Tmc::init() {
    uart_init(port(), uart_baud);
    gpio_set_function(uart_tx, GPIO_FUNC_UART);
    gpio_set_function(uart_rx, GPIO_FUNC_UART);
}

void Tmc::drain() {
    while (uart_is_readable(port())) uart_getc(port());
}

void Tmc::write(uint8_t addr, uint8_t reg, uint32_t value) {
    drain();
    send(tmc::write(addr, reg, value));
    sleep_us(datagram_gap_us);
}

std::optional<uint32_t> Tmc::read(uint8_t addr, uint8_t reg) {
    drain();
    send(tmc::read_request(addr, reg));
    tmc::Reply reply{};
    for (auto& b : reply)
        if (!get(b)) return std::nullopt;
    sleep_us(datagram_gap_us);
    return tmc::parse_reply(reply, reg);
}

bool Tmc::configure(uint8_t addr, const DriverConfig& c) {
    const auto mres = tmc::mres(c.microsteps);
    if (!mres) return false;
    const auto before = read(addr, tmc::reg::ifcnt);
    if (!before) return false;
    const tmc::Current run = tmc::run_current(c.run_ma);
    write(addr, tmc::reg::gconf, tmc::gconf(c.invert));
    write(addr, tmc::reg::ihold_irun, tmc::ihold_irun(tmc::hold_cs(c.hold_ma, run.vsense), run.cs));
    write(addr, tmc::reg::tpowerdown, 20);  // ~0.4 s standstill → hold current
    write(addr, tmc::reg::chopconf, tmc::chopconf(*mres, run.vsense));
    write(addr, tmc::reg::tcoolthrs, 0xFFFFF);  // DIAG on stall at every speed; the firmware blanks the start
    write(addr, tmc::reg::sgthrs, c.stall);
    const auto after = read(addr, tmc::reg::ifcnt);
    return after && ((*after - *before) & 0xFF) == 6;  // IFCNT is 8 bits and wraps
}

} // namespace pico_dispenser
