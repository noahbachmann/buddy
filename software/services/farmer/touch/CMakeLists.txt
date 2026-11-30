# Touch helper for the farmer phone (#103): runs on the phone, not the Pi. Static (Android has no glibc); built on
# the Pi (aarch64 = the phone's ABI) and installed to ~/buddy/share/farmer, the service pushes it over adb.
add_library(farmer_touch_core STATIC touch.cpp)
target_include_directories(farmer_touch_core PUBLIC .)

# ASan/UBSan can't link statically: the test build only needs the core.
if(NOT BUDDY_SANITIZE)
    add_executable(buddy-farmer-touch main.cpp)
    target_link_libraries(buddy-farmer-touch PRIVATE farmer_touch_core)
    target_link_options(buddy-farmer-touch PRIVATE -static)
    install(TARGETS buddy-farmer-touch RUNTIME DESTINATION share/farmer COMPONENT farmer)
endif()

buddy_add_tests(farmer-touch tests/test_touch.cpp LIBS farmer_touch_core)
