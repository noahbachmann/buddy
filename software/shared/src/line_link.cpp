#include "buddy/line_link.hpp"

#include <cerrno>
#include <cstring>
#include <iostream>
#include <utility>

#include <fcntl.h>
#include <poll.h>
#include <sys/file.h>
#include <termios.h>
#include <unistd.h>

namespace buddy {

namespace {

std::string errno_text(const std::string& what) { return what + ": " + std::strerror(errno); }

} // namespace

uint16_t reply_id(std::string_view line) {
    const auto token = line.substr(0, line.find(' '));
    if (token.empty() || token.size() > 5) return 0;
    unsigned v = 0;
    for (char c : token) {
        if (c < '0' || c > '9') return 0;
        v = v * 10 + static_cast<unsigned>(c - '0');
    }
    return v <= 65535 ? static_cast<uint16_t>(v) : 0;
}

void LineLink::open(const std::string& path) {
    close();
    fd_ = ::open(path.c_str(), O_RDWR | O_NOCTTY | O_CLOEXEC | O_NONBLOCK);
    if (fd_ < 0) throw LinkError(errno_text(path));
    // picocom and a second service lock the port too: fail instead of sharing it
    if (flock(fd_, LOCK_EX | LOCK_NB) != 0) {
        const auto e = errno_text(path);
        const bool busy = errno == EWOULDBLOCK;
        ::close(fd_);
        fd_ = -1;
        throw LinkError(busy ? path + ": busy (picocom or another buddy-" + tag_ + "?)" : e);
    }
    termios tio{};
    if (tcgetattr(fd_, &tio) == 0) {  // CDC ignores the baud rate; raw mode matters (no echo, no line editing)
        cfmakeraw(&tio);
        cfsetspeed(&tio, B115200);
        tio.c_cflag |= CLOCAL | CREAD;
        tcsetattr(fd_, TCSANOW, &tio);
    }
    tcflush(fd_, TCIOFLUSH);  // stale replies from an earlier session

    stop_ = false;
    lost_ = false;
    timeouts_ = 0;
    reader_ = std::thread(&LineLink::read_loop, this);
}

void LineLink::close() {
    stop_ = true;
    if (reader_.joinable()) reader_.join();
    if (fd_ >= 0) ::close(fd_);  // releases the flock
    fd_ = -1;
    while (events_.pop(std::chrono::milliseconds(0))) {
    }
}

uint16_t LineLink::next_id() {
    const uint16_t id = next_id_;
    next_id_ = next_id_ == 65535 ? 1 : next_id_ + 1;
    return id;
}

std::optional<std::string> LineLink::exchange(uint16_t id, std::string_view line, std::chrono::milliseconds timeout) {
    if (fd_ < 0 || lost_) throw LinkError("link lost");
    std::unique_lock lock(mutex_);
    waiting_for_ = id;
    reply_.reset();
    lock.unlock();
    write_line(line);
    lock.lock();
    cv_.wait_for(lock, timeout, [&] { return reply_.has_value() || lost_; });
    waiting_for_ = 0;
    if (lost_ && !reply_) throw LinkError("link lost");
    auto reply = std::exchange(reply_, std::nullopt);
    lock.unlock();
    if (!reply) {
        if (++timeouts_ >= max_timeouts) {
            lost_ = true;
            throw LinkError("no reply " + std::to_string(max_timeouts) + " times in a row");
        }
        return std::nullopt;
    }
    timeouts_ = 0;
    return reply;
}

void LineLink::write_line(std::string_view line) {
    if (debug_) std::cout << "[" << tag_ << "] → " << line.substr(0, line.size() - 1) << std::endl;
    while (!line.empty()) {
        const ssize_t n = ::write(fd_, line.data(), line.size());
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && errno == EAGAIN) {  // USB busy: lines are tiny, wait briefly
            pollfd p{.fd = fd_, .events = POLLOUT, .revents = 0};
            if (poll(&p, 1, 100) > 0) continue;
        }
        if (n <= 0) {
            lost_ = true;
            throw LinkError(errno_text("write"));
        }
        line.remove_prefix(static_cast<std::size_t>(n));
    }
}

void LineLink::read_loop() {
    std::string pending;
    char buf[256];
    while (!stop_) {
        pollfd p{.fd = fd_, .events = POLLIN, .revents = 0};
        const int r = poll(&p, 1, 100);
        if (r == 0 || (r < 0 && errno == EINTR)) continue;
        ssize_t n = -1;
        errno = 0;
        if (r > 0 && (p.revents & POLLIN)) n = ::read(fd_, buf, sizeof buf);  // else HUP/ERR: device gone
        if (n < 0 && (errno == EAGAIN || errno == EINTR)) continue;
        if (n <= 0) {  // unplugged (EIO/HUP) or closed
            lost_ = true;
            std::lock_guard lock(mutex_);  // no missed wakeup in exchange()
            cv_.notify_all();
            return;
        }
        pending.append(buf, static_cast<std::size_t>(n));
        for (auto at = pending.find('\n'); at != std::string::npos; at = pending.find('\n')) {
            std::string line = pending.substr(0, at);
            pending.erase(0, at + 1);
            while (!line.empty() && line.back() == '\r') line.pop_back();
            if (!line.empty()) on_line(line);
        }
        if (pending.size() > 4 * max_line_) pending.clear();  // garbage without line ends
    }
}

void LineLink::on_line(const std::string& line) {
    if (debug_) std::cout << "[" << tag_ << "] ← " << line << std::endl;
    if (line.starts_with("*")) {
        events_.push(line);
        return;
    }
    const uint16_t id = reply_id(line);
    std::lock_guard lock(mutex_);
    if (id != 0 && id == waiting_for_) {
        reply_ = line;
        cv_.notify_all();
    } else if (!debug_) {
        std::cout << "[" << tag_ << "] unexpected line from the Pico: " << line << std::endl;
    }
}

} // namespace buddy
