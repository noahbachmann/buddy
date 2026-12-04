// table: Buddy's physical Riftbound cards (Phase 2, 2.5). Piles, hand order, scans and recovery behind
// buddy/table/cmd; the sim backend, or the dispensers (Phases 3–4, #114: BUDDY_TABLE_BACKEND=hardware). Protocol:
// shared/table_protocol.hpp; how it works: services/table/CLAUDE.md.
//
//   buddy-table                      live: buddy/table/cmd in, buddy/table/event out (one done/failed per seq),
//                                    retained buddy/table/debug (the belief: Buddy's hand, so not a /state topic
//                                    the web panel would stream)
//   buddy-table --cmd '<json>'…      test: commands in order on a fresh sim (seq optional), events and the belief
//                                    printed, no MQTT
//   buddy-table --soak <file|-> [--faults <rates>] [--confirm-reads N] [--post-check on|off] [--seed S]
//                                    plays a workload (buddy-game --table-workload) against the sim, standing in
//                                    for game: unrecovered states, feeds and scans per play, recoveries, faults
//                                    injected; exit 1 if anything wasn't recovered. Rates: "stress", "none" or
//                                    misread=0.02,… (sim.hpp)
//   buddy-table --hw <op> [n]        bench: one dispenser op on the hardware, no MQTT: home, feed [n], take [n],
//                                    stack, status, off, raw [hand|deck] "<id> <line>" (the service must be stopped:
//                                    it holds the ports)
//
// Config (env, see deploy/config/buddy.env.example): BUDDY_TABLE_*
#include <chrono>
#include <fstream>
#include <memory>
#include <iostream>
#include <optional>
#include <random>
#include <string>
#include <vector>

#include <nlohmann/json.hpp>

#include "buddy/config.hpp"
#include "buddy/lifecycle.hpp"
#include "buddy/mqtt.hpp"
#include "buddy/queue.hpp"
#include "buddy/systemd.hpp"
#include "buddy/topics.hpp"
#include "dispenser_link.hpp"
#include "hardware.hpp"
#include "sim.hpp"
#include "soak.hpp"
#include "table.hpp"

namespace {

using namespace buddy;
using namespace buddy::table;
using json = nlohmann::json;

AxisConfig axis_from_env(const std::string& prefix, AxisConfig a) {
    const auto key = [&](const char* k) { return prefix + k; };
    a.driver.run_ma = env_int(key("_MA").c_str(), a.driver.run_ma);
    a.driver.hold_ma = env_int(key("_HOLD_MA").c_str(), a.driver.hold_ma);
    a.driver.invert = env_int(key("_INVERT").c_str(), a.driver.invert ? 1 : 0) != 0;
    a.speed_mm_s = env_float(key("_SPEED_MM_S").c_str(), static_cast<float>(a.speed_mm_s));
    a.accel_mm_s2 = env_float(key("_ACCEL_MM_S2").c_str(), static_cast<float>(a.accel_mm_s2));
    return a;
}

// Calibration: defaults in HandConfig / DeckConfig (dispensers.hpp), the keys in buddy.env.example.
HandConfig hand_from_env() {
    HandConfig h;
    h.roller = axis_from_env("BUDDY_TABLE_HAND_ROLLER", h.roller);
    h.lift = axis_from_env("BUDDY_TABLE_HAND_LIFT", h.lift);
    h.pusher = axis_from_env("BUDDY_TABLE_HAND_PUSHER", h.pusher);
    h.pusher.driver.stall = env_int("BUDDY_TABLE_HAND_PUSHER_STALL", h.pusher.driver.stall);
    h.feed_mm = env_float("BUDDY_TABLE_HAND_FEED_MM", static_cast<float>(h.feed_mm));
    h.take_mm = env_float("BUDDY_TABLE_HAND_TAKE_MM", static_cast<float>(h.take_mm));
    h.lift_push_mm = env_float("BUDDY_TABLE_HAND_LIFT_PUSH_MM", static_cast<float>(h.lift_push_mm));
    h.push_mm = env_float("BUDDY_TABLE_HAND_PUSH_MM", static_cast<float>(h.push_mm));
    return h;
}

DeckConfig deck_from_env() {
    DeckConfig d;
    d.roller = axis_from_env("BUDDY_TABLE_DECK_ROLLER", d.roller);
    d.lift = axis_from_env("BUDDY_TABLE_DECK_LIFT", d.lift);
    d.deal_mm = env_float("BUDDY_TABLE_DECK_DEAL_MM", static_cast<float>(d.deal_mm));
    return d;
}

struct Config {
    std::string backend = env_string("BUDDY_TABLE_BACKEND", "sim");
    SimFaults faults = parse_faults(env_string("BUDDY_TABLE_SIM_FAULTS", ""));
    TrackerConfig tracker = [] {
        TrackerConfig t;
        t.confirm_reads = env_int("BUDDY_TABLE_CONFIRM_READS", t.confirm_reads);
        t.post_check = env_int("BUDDY_TABLE_POST_CHECK", t.post_check ? 1 : 0) != 0;
        return t;
    }();
    std::uint64_t seed = static_cast<std::uint64_t>(env_int("BUDDY_TABLE_SIM_SEED", 0));  // 0 = random
    std::string hand_device = env_string("BUDDY_TABLE_HAND_DEVICE", "/dev/rift-hand-disp");
    std::string deck_device = env_string("BUDDY_TABLE_DECK_DEVICE", "");  // "": no deck dispenser yet (#94)
    // the drivers stay on (pinged) this long after the last command; then the boards turn them off and the next
    // command homes again
    int hold_s = env_int("BUDDY_TABLE_HOLD_S", 300);
    HandConfig hand = hand_from_env();
    DeckConfig deck = deck_from_env();
    bool debug = env_int("BUDDY_TABLE_DEBUG", 0) != 0;  // every protocol line to the log
};

// The dispensers and what they're made of, for the service and --hw.
struct Hardware {
    explicit Hardware(const Config& cfg)
        : hand_link("hand", cfg.hand_device, cfg.debug),
          deck_link(cfg.deck_device.empty() ? nullptr : std::make_unique<DispenserLink>("deck", cfg.deck_device, cfg.debug)),
          hand(hand_link, scanner, cfg.hand),
          deck(deck_link ? std::make_unique<DeckDispenser>(*deck_link, cfg.deck) : nullptr),
          backend(hand, deck.get(), scanner, [](const std::string& s) { std::cout << "[table] " << s << std::endl; }) {}

    NoScanner scanner;  // ⚠️ until the card reader exists (#113)
    DispenserLink hand_link;
    std::unique_ptr<DispenserLink> deck_link;
    HandDispenser hand;
    std::unique_ptr<DeckDispenser> deck;
    HardwareBackend backend;
};

// The sim lays out what the setup command says: its decks' codes if game sent them, else placeholders.
SimSetup sim_setup(const Command& c) {
    SimSetup s;
    s.deck = c.sim_deck;
    s.runes = c.sim_runes;
    for (int i = static_cast<int>(s.deck.size()); i < c.deck; ++i) s.deck.push_back("SIM-" + std::to_string(i + 1));
    for (int i = static_cast<int>(s.runes.size()); i < c.runes; ++i) s.runes.push_back("SIM-R" + std::to_string(i % 2 + 1));
    s.legend = c.legend;
    s.champion = c.champion;
    s.shuffle = true;
    return s;
}

// One payload → its events. A command that doesn't parse still gets its `failed` if it has a seq.
std::vector<Event> handle(Table& table, Sim* sim, const std::string& payload) {
    try {
        const Command c = parse_payload(payload);
        if (sim && c.kind == CommandKind::Setup) sim->configure(sim_setup(c));
        return table.execute(c);
    } catch (const ProtocolError& e) {
        const json j = json::parse(payload, nullptr, /*allow_exceptions=*/false);
        const bool has_seq = j.is_object() && j.contains("seq") && j["seq"].is_number_integer();
        Event f{.kind = EventKind::Failed, .seq = has_seq ? j["seq"].get<std::int64_t>() : -1,
                .reason = FailReason::Invalid, .message = e.what()};
        return {f};
    }
}

void log_events(const std::vector<Event>& events) {
    for (const Event& e : events) {
        if (e.kind == EventKind::Done) continue;  // quiet in steady state (microSD)
        std::cout << "[table] " << to_json(e).dump() << std::endl;
    }
}

int offline(const std::vector<std::string>& commands, const Config& cfg) {
    Sim sim({}, cfg.faults, cfg.seed ? cfg.seed : 1);
    Table table(sim, cfg.tracker);
    std::int64_t seq = 0;
    for (const auto& text : commands) {
        json j = json::parse(text, nullptr, /*allow_exceptions=*/false);
        if (j.is_object() && !j.contains("seq")) j["seq"] = seq + 1;
        if (j.is_object() && j["seq"].is_number_integer()) seq = j["seq"].get<std::int64_t>();
        for (const Event& e : handle(table, &sim, j.is_discarded() ? text : j.dump())) {
            std::cout << to_json(e).dump() << "\n";
        }
    }
    std::cout << table.state().dump(2) << "\n";
    return 0;
}

int soak_file(const std::string& file_name, const SoakOptions& options) {
    std::ifstream file;
    if (file_name != "-") {
        file.open(file_name);
        if (!file) throw std::runtime_error("can't read " + file_name);
    }
    const SoakReport r = soak(file_name == "-" ? std::cin : file, options, &std::cerr);
    print_report(r, options, std::cout);
    return r.unrecovered == 0 ? 0 : 1;
}

int bench(const std::vector<std::string>& args, const Config& cfg) {
    Hardware hw(cfg);
    const std::string& op = args.at(0);
    const int n = args.size() > 1 && op != "raw" ? std::stoi(args[1]) : 1;
    try {
        if (op == "home") {
            hw.hand.ready();
            if (hw.deck) hw.deck->ready();
        } else if (op == "feed" || op == "take") {
            for (int i = 0; i < n; ++i) op == "feed" ? hw.hand.feed() : hw.hand.take();
        } else if (op == "stack") {
            hw.hand.stack();
        } else if (op == "off") {
            hw.hand_link.off();
            if (hw.deck_link) hw.deck_link->off();
        } else if (op == "status") {
            for (DispenserLink* l : {&hw.hand_link, hw.deck_link.get()}) {
                if (!l) continue;
                l->epoch();  // connects
                std::cout << l->name() << ": firmware " << l->firmware() << "\n";
                for (int a = 0; a < dispenser::axis_count; ++a) {
                    const auto line = l->raw("1 STATUS " + std::string(1, dispenser::axis_name(a)));
                    std::cout << "  " << dispenser::axis_name(a) << ": " << line.value_or("no reply") << "\n";
                }
            }
        } else if (op == "raw" && args.size() == 3 && (args[1] == "hand" || args[1] == "deck")) {
            DispenserLink* l = args[1] == "hand" ? &hw.hand_link : hw.deck_link.get();
            if (!l) throw std::runtime_error("no deck dispenser (BUDDY_TABLE_DECK_DEVICE)");
            std::cout << l->raw(args[2]).value_or("no reply") << "\n";
        } else {
            return 2;
        }
    } catch (const std::exception& e) {
        std::cerr << "✗ " << e.what() << "\n";
        return 1;
    }
    return 0;
}

int usage(const char* argv0) {
    std::cerr << "usage: " << argv0 << "                       (service)\n"
              << "       " << argv0 << " --cmd '<json>'…\n"
              << "       " << argv0
              << " --soak <file|-> [--faults <rates>] [--confirm-reads N] [--post-check on|off] [--seed S]\n"
              << "       " << argv0 << " --hw home|feed [n]|take [n]|stack|status|off|raw hand|deck '<id> <line>'\n";
    return 2;
}

} // namespace

int main(int argc, char** argv) {
    install_signal_handlers();
    const std::vector<std::string> args(argv + 1, argv + argc);
    std::optional<Config> cfg;
    try {
        cfg.emplace();
        if (cfg->backend != "sim" && cfg->backend != "hardware") throw std::invalid_argument("BUDDY_TABLE_BACKEND: sim or hardware");
        if (cfg->tracker.confirm_reads < 1) throw std::invalid_argument("BUDDY_TABLE_CONFIRM_READS must be ≥ 1");
    } catch (const std::exception& e) {
        std::cerr << "[table] " << e.what() << std::endl;
        return 1;
    }

    if (!args.empty() && args[0] == "--cmd") {
        if (args.size() < 2) return usage(argv[0]);
        return offline({args.begin() + 1, args.end()}, *cfg);
    }
    if (!args.empty() && args[0] == "--hw") {
        if (args.size() < 2) return usage(argv[0]);
        const int r = bench({args.begin() + 1, args.end()}, *cfg);
        return r == 2 ? usage(argv[0]) : r;
    }
    if (!args.empty() && args[0] == "--soak") {
        SoakOptions options{.faults = cfg->faults, .tracker = cfg->tracker, .seed = cfg->seed};
        std::string file;
        try {
            for (std::size_t i = 0; i < args.size(); ++i) {
                const bool value = i + 1 < args.size();
                if (args[i] == "--soak" && value) file = args[++i];
                else if (args[i] == "--faults" && value) options.faults = parse_faults(args[++i]);
                else if (args[i] == "--confirm-reads" && value) options.tracker.confirm_reads = std::stoi(args[++i]);
                else if (args[i] == "--post-check" && value && (args[i + 1] == "on" || args[i + 1] == "off"))
                    options.tracker.post_check = args[++i] == "on";
                else if (args[i] == "--seed" && value) options.seed = std::stoull(args[++i]);
                else return usage(argv[0]);
            }
            if (file.empty() || options.tracker.confirm_reads < 1) return usage(argv[0]);
            return soak_file(file, options);
        } catch (const std::exception& e) {
            std::cerr << "✗ " << e.what() << "\n";
            return 1;
        }
    }
    if (!args.empty()) return usage(argv[0]);

    // ⚠️ D19: the panel has no login; buddy/table/cmd is "web": false, but a login comes before this moves hardware
    // with anyone else on the LAN.
    std::unique_ptr<Sim> sim;
    std::unique_ptr<Hardware> hw;
    Backend* backend = nullptr;
    if (cfg->backend == "hardware") {
        hw = std::make_unique<Hardware>(*cfg);
        backend = &hw->backend;
        std::cout << "[table] hardware backend: hand " << cfg->hand_device << ", deck "
                  << (cfg->deck_device.empty() ? "none" : cfg->deck_device) << ", confirm_reads "
                  << cfg->tracker.confirm_reads << ", post-check " << (cfg->tracker.post_check ? "on" : "off") << std::endl;
    } else {
        const std::uint64_t seed = cfg->seed ? cfg->seed : std::random_device{}();
        sim = std::make_unique<Sim>(SimSetup{}, cfg->faults, seed);
        backend = sim.get();
        std::cout << "[table] sim backend, faults " << to_string(cfg->faults) << ", confirm_reads "
                  << cfg->tracker.confirm_reads << ", post-check " << (cfg->tracker.post_check ? "on" : "off") << std::endl;
    }
    Table table(*backend, cfg->tracker);
    const auto debug_state = [&] {
        json j = table.state();
        if (hw) j["hardware"] = hw->backend.status();
        return j.dump();
    };

    BlockingQueue<std::string> queue;
    on_stop([&] { queue.close(); });
    Mqtt mqtt("table", mqtt_config_from_env());
    mqtt.subscribe(topic::table_cmd, [&](const std::string&, const std::string& payload) { queue.push(payload); });
    if (!mqtt.start()) return 0;
    mqtt.publish(topic::table_debug, debug_state(), 1, true);

    using Clock = std::chrono::steady_clock;
    auto last_command = Clock::now() - std::chrono::hours(1);  // nothing to hold at start
    while (running()) {
        systemd::notify_watchdog();
        // the boards turn their drivers off 2 s after the last line: ping well within that while holding
        const auto payload = queue.pop(hw ? std::chrono::milliseconds(500) : std::chrono::milliseconds(5000));
        if (hw && Clock::now() - last_command < std::chrono::seconds(cfg->hold_s)) hw->backend.ping();
        if (!payload) continue;
        last_command = Clock::now();
        const auto events = handle(table, sim.get(), *payload);
        for (const Event& e : events) mqtt.publish(topic::table_event, to_json(e).dump(), 1);
        log_events(events);
        mqtt.publish(topic::table_debug, debug_state(), 1, true);
    }
    mqtt.stop();
    return 0;
}
