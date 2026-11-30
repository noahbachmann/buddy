// buddy-farmer-touch: runs ON the phone (static aarch64, pushed to /data/local/tmp by the farmer, #103).
// Usage: buddy-farmer-touch <event node>   (the adb shell user is in group input: it may write the node)
// Protocol: touch.hpp. Writes whole frames with one write(): the game reads them as the real touchscreen.
#include "touch.hpp"

#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <linux/input.h>
#include <string_view>
#include <unistd.h>
#include <vector>

#include <ctime>

namespace {

bool write_frame(int fd, const std::vector<farmer_touch::Event>& evs) {
    if (evs.empty()) return true;
    std::vector<input_event> buf(evs.size());
    for (size_t i = 0; i < evs.size(); ++i) {
        std::memset(&buf[i], 0, sizeof buf[i]);
        buf[i].type = evs[i].type;
        buf[i].code = evs[i].code;
        buf[i].value = evs[i].value;
    }
    const auto bytes = static_cast<ssize_t>(buf.size() * sizeof buf[0]);
    return write(fd, buf.data(), static_cast<size_t>(bytes)) == bytes;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::fprintf(stderr, "usage: %s /dev/input/eventN\n", argv[0]);
        return 2;
    }
    int fd = open(argv[1], O_WRONLY | O_CLOEXEC);
    if (fd < 0) {
        std::perror("open");
        return 1;
    }
    std::printf("ready\n");
    std::fflush(stdout);
    farmer_touch::Touch touch;
    char line[256];
    int rc = 0;
    while (std::fgets(line, sizeof line, stdin)) {
        auto l = farmer_touch::parse(line);
        if (!l) continue;
        if (touch.apply(*l)) continue;
        switch (l->op) {
        case farmer_touch::Op::commit:
            if (!write_frame(fd, touch.frame())) {
                std::perror("write");
                rc = 1;
            }
            break;
        case farmer_touch::Op::wait: {
            timespec ts{l->ms / 1000, static_cast<long>(l->ms % 1000) * 1000000L};
            while (nanosleep(&ts, &ts) != 0) {
            }
            break;
        }
        case farmer_touch::Op::sync:
            std::printf("s %.*s\n", static_cast<int>(l->token.size()), l->token.data());
            std::fflush(stdout);
            break;
        default:
            break;
        }
        if (rc) break;
    }
    write_frame(fd, touch.release());   // EOF or error: never leave a finger down
    close(fd);
    return rc;
}
