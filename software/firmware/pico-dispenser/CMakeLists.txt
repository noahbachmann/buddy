# Firmware for the dispensers' BTT SKR Pico boards (RP2040, 4 × TMC2209): one source, built per role (D24).
#   cmake -S firmware/pico-dispenser -B build-dispenser-hand -DROLE=hand   → buddy-dispenser-hand.uf2
# Own CMake project like firmware/pico-motion (the Pico SDK picks the ARM toolchain before project()).
# Built and flashed on the Pi: deploy/deploy.sh --firmware=hand|deck.
cmake_minimum_required(VERSION 3.28)

set(ROLE "" CACHE STRING "hand or deck: which dispenser this board drives")
if(NOT ROLE MATCHES "^(hand|deck)$")
    message(FATAL_ERROR "-DROLE=hand or -DROLE=deck")
endif()

set(PICO_BOARD pico)  # the SKR Pico: RP2040, 12 MHz crystal, 2 MB flash like a Pico
set(PICO_PLATFORM rp2040)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# Same pinned SDK + TinyUSB as firmware/pico-motion (keep both = PICO_SDK_VERSION in deploy/pi/setup.sh).
include(FetchContent)
FetchContent_Declare(pico_sdk
    URL https://github.com/raspberrypi/pico-sdk/archive/refs/tags/2.3.1.tar.gz
    URL_HASH SHA256=38d315b7091985134721cd3bb6a9656f0ef8462ec8dc7b62d5886bc7a9d275a2
    SOURCE_SUBDIR none
)
FetchContent_Declare(tinyusb
    URL https://github.com/hathach/tinyusb/archive/86ad6e56c1700e85f1c5678607a762cfe3aa2f47.tar.gz
    URL_HASH SHA256=9f43fd2a745e2543a42ac79b99774c24155e6ef1e0d2ae3cb16ed4ffacf5c517
    SOURCE_SUBDIR none
)
FetchContent_MakeAvailable(pico_sdk tinyusb)
set(PICO_SDK_PATH ${pico_sdk_SOURCE_DIR})
set(PICO_TINYUSB_PATH ${tinyusb_SOURCE_DIR})

set(picotool_DIR /opt/picotool/lib/cmake/picotool CACHE PATH "picotool from deploy/pi/setup.sh pico")
if(NOT EXISTS ${picotool_DIR}/picotoolConfig.cmake)
    message(FATAL_ERROR "picotool not found in ${picotool_DIR}: run deploy/pi/setup.sh pico")
endif()

include(${PICO_SDK_PATH}/pico_sdk_init.cmake)
project(buddy_dispenser VERSION 0.1.0 LANGUAGES C CXX ASM)
pico_sdk_init()

set(target buddy-dispenser-${ROLE})
set(sources main.cpp axes.cpp tmc.cpp)
add_executable(${target} ${sources})
target_include_directories(${target} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../../shared/include)
# Our files only: the SDK's sources compile inside this target and aren't -Wpedantic clean.
set_source_files_properties(${sources} PROPERTIES COMPILE_OPTIONS "-Wall;-Wextra;-Wpedantic")
string(TOUPPER ${ROLE} role_upper)
target_compile_definitions(${target} PRIVATE
    BUDDY_DISPENSER_VERSION="${PROJECT_VERSION}"
    BUDDY_ROLE_${role_upper}
    USBD_PRODUCT="Buddy ${ROLE} dispenser"   # udev rule → /dev/buddy-${ROLE}
    USBD_DESC_STR_MAX=32                      # SDK default 20 cuts strings at 19 chars ("…dispense": no udev match)
    PICO_STDIO_USB_STDOUT_TIMEOUT_US=20000   # port open but nobody reading: drop output, don't starve the watchdog
)
target_link_libraries(${target} PRIVATE pico_stdlib hardware_uart hardware_gpio hardware_sync hardware_watchdog)
pico_enable_stdio_usb(${target} 1)
pico_enable_stdio_uart(${target} 0)
pico_add_extra_outputs(${target})  # buddy-dispenser-<role>.uf2
