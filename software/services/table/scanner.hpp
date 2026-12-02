#pragma once
// Reading a card's printed code off a camera image: the hardware backend's `scan`. The real reader comes with the
// test shots and the lighting (#113): a Python `vision` service (picamera2 + OpenCV/OCR, D5) that table asks over
// MQTT (D24). Until then only the stub exists; tests use canned results.

#include <stdexcept>
#include <string>

#include "backend.hpp"

namespace buddy::table {

enum class Camera : std::uint8_t {
    Hand,  // under pile H (hand dispenser, Camera Module 3 Wide on CAM0)
    Spot,  // over the take belts, where dealt and taken cards land: none yet (#94 / #95)
};

class Scanner {
public:
    virtual ~Scanner() = default;
    // The bottom card under that camera: a code, unreadable, or nothing there (reliable). Throws HardwareError.
    virtual Scan read(Camera c) = 0;
};

// No reader yet: every read fails, so a command needing one fails `hardware` with the reason.
class NoScanner : public Scanner {
public:
    Scan read(Camera c) override;
};

} // namespace buddy::table
