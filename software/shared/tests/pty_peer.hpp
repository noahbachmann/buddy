#pragma once
// The far end of a pseudo-terminal for tests of a LineLink user: the code under test opens path() like
// /dev/buddy-pico, the peer reads its lines on the master side and answers them (a fake firmware). unplug() makes the
// slave side see EIO/HUP like a vanished USB device.

#include <atomic>
#include <functional>
#include <mutex>
#include <pty.h>
#include <stdexcept>
#include <string>
#include <thread>
#include <unistd.h>
#include <vector>

#include <poll.h>

class PtyPeer {
public:
    // answer(request line) → reply text ("" = stay silent; may hold several lines, each ending in '\n')
    std::function<std::string(const std::string&)> answer;

    explicit PtyPeer(std::function<std::string(const std::string&)> a) : answer(std::move(a)) {
        char name[256];
        if (openpty(&master_, &slave_, name, nullptr, nullptr) != 0) throw std::runtime_error("openpty");
        path_ = name;
        thread_ = std::thread([this] { run(); });
    }
    virtual ~PtyPeer() {
        stop_ = true;
        if (thread_.joinable()) thread_.join();
        if (master_ >= 0) ::close(master_);
        ::close(slave_);
    }
    PtyPeer(const PtyPeer&) = delete;
    PtyPeer& operator=(const PtyPeer&) = delete;

    const std::string& path() const { return path_; }
    void send(const std::string& text) { (void)!::write(master_, text.data(), text.size()); }
    void unplug() {
        stop_ = true;
        thread_.join();
        ::close(master_);
        master_ = -1;
    }
    std::vector<std::string> received() {
        std::lock_guard lock(mutex_);
        return received_;
    }

private:
    void run() {
        std::string pending;
        char buf[256];
        while (!stop_) {
            pollfd p{.fd = master_, .events = POLLIN, .revents = 0};
            if (poll(&p, 1, 20) <= 0) continue;
            const ssize_t n = ::read(master_, buf, sizeof buf);
            if (n <= 0) continue;
            pending.append(buf, static_cast<std::size_t>(n));
            for (auto at = pending.find('\n'); at != std::string::npos; at = pending.find('\n')) {
                const std::string line = pending.substr(0, at);
                pending.erase(0, at + 1);
                {
                    std::lock_guard lock(mutex_);
                    received_.push_back(line);
                }
                if (const auto reply = answer(line); !reply.empty()) send(reply);
            }
        }
    }

    int master_ = -1, slave_ = -1;  // slave_ stays open: otherwise the master reads EIO between link sessions
    std::string path_;
    std::thread thread_;
    std::atomic<bool> stop_{false};
    std::mutex mutex_;
    std::vector<std::string> received_;
};
