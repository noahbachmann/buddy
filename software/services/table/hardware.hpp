#pragma once
// The real table behind the Backend interface (Phases 3–5): hand pile ops go to the hand dispenser, deals from the
// deck to the deck dispenser, reads to the Scanner. What has no hardware yet is virtual: placing and moving cards on
// the mat, turning them, tokens, the rune deck and the trash shuffle (the playfield machine, #95), and every card
// either dispenser puts out lands on its own take belts, which both count as "the spot" until then. A virtual op is
// logged once per kind, then silently assumed done.
//
// Ops the mechanism can't do throw HardwareError (→ `failed hardware`): stacking H onto B, scanning B, feeding
// between other piles.

#include <functional>
#include <set>
#include <string>

#include <nlohmann/json_fwd.hpp>

#include "backend.hpp"
#include "dispensers.hpp"

namespace buddy::table {

class HardwareBackend : public Backend {
public:
    using Log = std::function<void(const std::string&)>;

    // deck may be null (no deck dispenser: deals fail `hardware`)
    HardwareBackend(HandDispenser& hand, DeckDispenser* deck, Scanner& scanner, Log log);

    void setup(int legend_id, int champion_id) override;
    Scan scan(Pile p) override;
    void feed(Pile from, Pile to) override;
    void take(Pile from) override;
    void deal(Pile from) override;
    void stack(Pile from, Pile onto) override;
    void place(Pile to, End end) override;
    void place(Place spot, int id) override;
    void put(int id, Pile to, End end) override;
    void put(int id, Place spot) override;
    void turn(int id, bool exhausted) override;
    void shuffle_trash_into_deck(const std::vector<int>& order) override;
    void token(Place spot, int id, const std::string& code) override;
    void remove(int id) override;

    // Keeps the boards' drivers on (their link timeout); call ≤ every second while a game may need them.
    void ping();
    // Per dispenser: connected, ready (configured and homed this epoch), last error. For buddy/table/debug.
    nlohmann::json status() const;

private:
    void virtual_op(const std::string& kind);
    template <typename F>
    void on(const char* which, F&& f);  // runs f, remembers its error for status()

    HandDispenser& hand_;
    DeckDispenser* deck_;
    Scanner& scanner_;
    Log log_;
    std::set<std::string> logged_;
    std::string hand_error_, deck_error_;
};

} // namespace buddy::table
