#pragma once
// TMC2209 single-wire UART datagrams and register values (Trinamic TMC2209 datasheet rev. 1.09, sections 4 and 5),
// for firmware/pico-dispenser. Pure constexpr, no I/O: the firmware sends and receives the bytes, the host tests check
// them. On the SKR Pico one UART reaches all four drivers (addresses 0–3); TX and RX share the wire, so every byte
// sent comes back as an echo before the reply.

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace buddy::tmc2209 {

namespace reg {
inline constexpr uint8_t gconf = 0x00;
inline constexpr uint8_t ifcnt = 0x02;       // counts successful writes: read it to check a write arrived
inline constexpr uint8_t ihold_irun = 0x10;
inline constexpr uint8_t tpowerdown = 0x11;  // standstill → hold current after this × 2^18 clocks (~21 ms each)
inline constexpr uint8_t tcoolthrs = 0x14;   // StallGuard (DIAG) active while TSTEP ≤ this
inline constexpr uint8_t sgthrs = 0x40;      // DIAG fires when SG_RESULT ≤ 2 × SGTHRS
inline constexpr uint8_t sg_result = 0x41;
inline constexpr uint8_t chopconf = 0x6C;
inline constexpr uint8_t drv_status = 0x6F;
} // namespace reg

inline constexpr uint8_t sync = 0x05;
inline constexpr uint8_t master = 0xFF;  // the address a reply comes from
inline constexpr uint16_t rsense_mohm = 110;  // SKR Pico: 0.11 Ω (Klipper's default for it)

// CRC8 (polynomial x⁸ + x² + x + 1), bits LSB first: the datasheet's algorithm.
constexpr uint8_t crc(const uint8_t* data, std::size_t n) {
    uint8_t c = 0;
    for (std::size_t i = 0; i < n; ++i) {
        uint8_t b = data[i];
        for (int j = 0; j < 8; ++j) {
            c = ((c >> 7) ^ (b & 0x01)) != 0 ? static_cast<uint8_t>((c << 1) ^ 0x07) : static_cast<uint8_t>(c << 1);
            b = static_cast<uint8_t>(b >> 1);
        }
    }
    return c;
}

using Write = std::array<uint8_t, 8>;
using ReadRequest = std::array<uint8_t, 4>;
using Reply = std::array<uint8_t, 8>;

constexpr Write write(uint8_t addr, uint8_t r, uint32_t value) {
    Write d{sync, addr, static_cast<uint8_t>(r | 0x80), static_cast<uint8_t>(value >> 24),
            static_cast<uint8_t>(value >> 16), static_cast<uint8_t>(value >> 8), static_cast<uint8_t>(value), 0};
    d[7] = crc(d.data(), 7);
    return d;
}

constexpr ReadRequest read_request(uint8_t addr, uint8_t r) {
    ReadRequest d{sync, addr, r, 0};
    d[3] = crc(d.data(), 3);
    return d;
}

// The 8-byte reply to read_request(r): the value, or nullopt if sync, address, register or CRC are off.
constexpr std::optional<uint32_t> parse_reply(const Reply& d, uint8_t r) {
    if (d[0] != sync || d[1] != master || d[2] != r || d[7] != crc(d.data(), 7)) return std::nullopt;
    return (uint32_t{d[3]} << 24) | (uint32_t{d[4]} << 16) | (uint32_t{d[5]} << 8) | d[6];
}

// Current scale for an rms current: CS 0–31 and the sense voltage range (vsense = the 0.18 V range, finer steps for
// small currents). Klipper's formula: CS = 32 · √2 · I · (Rsense + 20 mΩ) / Vfs − 1, rounded.
struct Current {
    uint8_t cs = 0;
    bool vsense = false;
    bool operator==(const Current&) const = default;
};

constexpr uint32_t cs_for(uint16_t ma, uint16_t vfs_mv, uint16_t r_mohm) {
    const uint64_t num = 32ull * ma * 1414 * (r_mohm + 20u);  // √2 ≈ 1.414
    const uint64_t den = uint64_t{vfs_mv} * 1'000'000ull;
    const uint64_t v = (num + den / 2) / den;
    return v == 0 ? 0 : static_cast<uint32_t>(v - 1);
}

constexpr Current run_current(uint16_t ma, uint16_t r_mohm = rsense_mohm) {
    const uint32_t fine = cs_for(ma, 180, r_mohm);
    if (fine <= 31) return {static_cast<uint8_t>(fine), true};
    const uint32_t coarse = cs_for(ma, 320, r_mohm);
    return {static_cast<uint8_t>(coarse > 31 ? 31 : coarse), false};
}

// The hold current in the range the run current chose (one vsense bit for both).
constexpr uint8_t hold_cs(uint16_t ma, bool vsense, uint16_t r_mohm = rsense_mohm) {
    if (ma == 0) return 0;
    const uint32_t cs = cs_for(ma, vsense ? 180 : 320, r_mohm);
    return static_cast<uint8_t>(cs > 31 ? 31 : cs);
}

// rms mA a CS gives (for logs and tests).
constexpr uint32_t current_ma(Current c, uint16_t r_mohm = rsense_mohm) {
    const uint64_t vfs = c.vsense ? 180 : 320;
    return static_cast<uint32_t>(((c.cs + 1ull) * vfs * 1'000'000ull) / (32ull * 1414 * (r_mohm + 20u)));
}

// pdn_disable (UART owns the PDN pin), mstep_reg_select (microsteps from CHOPCONF, not MS1/MS2), multistep_filt;
// stealthChop (en_SpreadCycle 0): StallGuard4 works only there. shaft = direction inverted.
constexpr uint32_t gconf(bool invert) { return (1u << 6) | (1u << 7) | (1u << 8) | (invert ? 1u << 3 : 0u); }

constexpr uint32_t ihold_irun(uint8_t ihold, uint8_t irun, uint8_t delay = 8) {
    return (uint32_t{ihold} & 31) | ((uint32_t{irun} & 31) << 8) | ((uint32_t{delay} & 15) << 16);
}

// MRES from microsteps (256 → 0 … 1 → 8); nullopt if not a power of two ≤ 256.
constexpr std::optional<uint32_t> mres(uint16_t microsteps) {
    for (uint32_t m = 0; m <= 8; ++m)
        if (microsteps == (256u >> m)) return m;
    return std::nullopt;
}

// The reset default 0x10000053 (TOFF 3, HSTRT 5, intpol) with MRES and vsense.
constexpr uint32_t chopconf(uint32_t mres_bits, bool vsense) {
    return (0x10000053u & ~(0xFu << 24)) | ((mres_bits & 0xF) << 24) | (vsense ? 1u << 17 : 0u);
}

} // namespace buddy::tmc2209
