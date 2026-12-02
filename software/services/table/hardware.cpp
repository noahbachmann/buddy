#include "hardware.hpp"

#include <nlohmann/json.hpp>

namespace buddy::table {

using json = nlohmann::json;

HardwareBackend::HardwareBackend(HandDispenser& hand, DeckDispenser* deck, Scanner& scanner, Log log)
    : hand_(hand), deck_(deck), scanner_(scanner), log_(std::move(log)) {}

template <typename F>
void HardwareBackend::on(const char* which, F&& f) {
    std::string& error = std::string_view(which) == "hand" ? hand_error_ : deck_error_;
    try {
        f();
        error.clear();
    } catch (const std::exception& e) {
        error = e.what();
        throw;
    }
}

void HardwareBackend::virtual_op(const std::string& kind) {
    if (logged_.insert(kind).second) log_("no hardware for " + kind + " until the playfield machine (#95): assumed done");
}

void HardwareBackend::setup(int, int) {
    // Dev lays out the legend, champion and decks by hand; the machines get ready (configured, homed) now rather
    // than in the middle of the first deal.
    on("hand", [&] { hand_.ready(); });
    if (deck_) on("deck", [&] { deck_->ready(); });
}

Scan HardwareBackend::scan(Pile p) {
    switch (p) {
        case Pile::H: return scanner_.read(Camera::Hand);
        case Pile::Spot: return scanner_.read(Camera::Spot);
        default: throw HardwareError("no camera under that pile");
    }
}

void HardwareBackend::feed(Pile from, Pile to) {
    if (from != Pile::H || to != Pile::B) throw HardwareError("the roller feeds only H → B");
    on("hand", [&] { hand_.feed(); });
}

void HardwareBackend::take(Pile from) {
    if (from != Pile::H) throw HardwareError("only H's bottom card can be taken");
    on("hand", [&] { hand_.take(); });
}

void HardwareBackend::deal(Pile from) {
    if (from == Pile::Runes) {
        virtual_op("the rune deck");
        return;
    }
    if (from != Pile::Deck) throw HardwareError("deals come from the deck");
    if (!deck_) throw HardwareError("no deck dispenser (BUDDY_TABLE_DECK_DEVICE)");
    on("deck", [&] { deck_->deal(); });
}

void HardwareBackend::stack(Pile from, Pile onto) {
    if (from != Pile::B || onto != Pile::H) throw HardwareError("the pusher stacks only B onto H");
    on("hand", [&] { hand_.stack(); });
}

void HardwareBackend::place(Pile, End) { virtual_op("placing a card from the take belts onto a pile"); }
void HardwareBackend::place(Place, int) { virtual_op("placing a card on the mat"); }
void HardwareBackend::put(int, Pile, End) { virtual_op("taking a card from the mat onto a pile"); }
void HardwareBackend::put(int, Place) { virtual_op("moving a card on the mat"); }
void HardwareBackend::turn(int, bool) { virtual_op("exhausting and readying cards"); }
void HardwareBackend::shuffle_trash_into_deck(const std::vector<int>&) { virtual_op("shuffling the trash into the deck"); }
void HardwareBackend::token(Place, int, const std::string&) { virtual_op("tokens"); }
void HardwareBackend::remove(int) { virtual_op("removing tokens"); }

void HardwareBackend::ping() {
    // errors stay quiet here: the next op reports them, and status() shows them
    try {
        on("hand", [&] { hand_.board().ping(); });
    } catch (const std::exception&) {
    }
    if (!deck_) return;
    try {
        on("deck", [&] { deck_->board().ping(); });
    } catch (const std::exception&) {
    }
}

json HardwareBackend::status() const {
    json j = {{"hand", {{"ready", hand_.is_ready()}, {"error", hand_error_}}}};
    if (deck_) j["deck"] = {{"ready", deck_->is_ready()}, {"error", deck_error_}};
    return j;
}

} // namespace buddy::table
