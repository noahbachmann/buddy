# Riftbound table (2.5): Buddy's physical cards. table_core = tracker (belief + pile procedures), the command layer,
# the sim backend and the hardware backend (dispensers over USB serial, #114); no MQTT, linked by the service, its
# tests and game's table-move tests.
add_library(table_core STATIC
    dispenser_link.cpp
    dispensers.cpp
    hardware.cpp
    sim.cpp
    soak.cpp
    table.cpp
    tracker.cpp
)
target_include_directories(table_core PUBLIC .)
target_link_libraries(table_core PUBLIC buddy_table_protocol buddy_line_link)

buddy_add_tests(table tests/test_dispenser_link.cpp tests/test_faults.cpp tests/test_hardware.cpp tests/test_tracker.cpp
    LIBS table_core util)

add_executable(buddy-table main.cpp)
target_link_libraries(buddy-table PRIVATE table_core buddy_shared)
install(TARGETS buddy-table RUNTIME DESTINATION bin COMPONENT table)
