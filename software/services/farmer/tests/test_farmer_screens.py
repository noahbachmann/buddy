import pytest
from synth import W, frame

from buddy_farmer.layout import MARKS, NUMBERS, VILLAGE_GRASS
from buddy_farmer.phone import Box, Dialog
from buddy_farmer.screens import Forbidden, Kind, Screen, actions, classify, classify_dialog, target
from buddy_farmer.templates import Templates


def test_templates_survive_a_reload_and_match_any_frame_size(tpl):
    t = Templates(tpl.dir)
    assert t.known() == set(MARKS) and t.missing() == []
    import cv2
    import numpy as np
    big = cv2.resize(frame(["village_battle"]), (2280, 1080), interpolation=cv2.INTER_NEAREST)
    hit = t.found("village_battle", big)
    assert hit is not None and hit.score > 0.9
    b = MARKS["village_battle"].box
    assert abs(hit.box.x - b.x) <= 2 and abs(hit.box.y - b.y) <= 2


@pytest.mark.parametrize("marks, kind", [
    (["village_battle", "village_build"], Kind.VILLAGE),
    (["village_battle", "village_build", "bar_info"], Kind.BUILDING),
    (["battle_find", "village_build"], Kind.BATTLE_MENU),
    (["army_tab", "popup_close"], Kind.ARMY),
    (["builder_title", "popup_close"], Kind.BUILDER_MENU),
    (["scout_next", "scout_end"], Kind.SCOUT),
    (["battle_damage", "scout_end"], Kind.BATTLE),
    (["battle_damage", "battle_surrender"], Kind.BATTLE),
    (["results_home"], Kind.RESULTS),
    (["defense_home", "defense_loot"], Kind.DEFENSE),
    (["defense_home"], Kind.UNKNOWN),
    (["popup_close", "village_battle", "village_build"], Kind.POPUP),
    (["tut_bubble", "tut_bubble_r", "popup_close"], Kind.TUTORIAL),       # a guide over a window (#137)
    (["tut_bubble", "tut_bubble_r", "village_battle", "village_build"], Kind.TUTORIAL),
    (["tut_card", "tut_card_r", "village_battle", "village_build"], Kind.TUTORIAL),   # a bubble with a picture
    (["tut_bubble", "village_battle", "village_build"], Kind.VILLAGE),    # one corner: any rounded white corner
    (["tut_continue", "popup_close"], Kind.TUTORIAL),                     # an event's explainer
    (["tut_arrow", "village_battle", "village_build"], Kind.VILLAGE),     # the arrow alone: the session's call
    (["village_build"], Kind.UNKNOWN),
    ([], Kind.UNKNOWN),
])
def test_rules_pick_the_most_specific_screen(tpl, marks, kind):
    assert classify(frame(marks), tpl).kind == kind


def test_a_dimmed_village_behind_a_popup_is_not_the_village(tpl):
    img = frame(["village_battle", "village_build"])
    dim = (img * 0.45).astype(img.dtype)
    s = classify(dim, tpl)
    assert s.kind == Kind.UNKNOWN and s.scores["village_battle"] < MARKS["village_battle"].threshold


def test_marks_are_found_where_they_moved_inside_their_search_area(tpl):
    at = {"popup_close": Box(1500, 120, 84, 80), "bar_info": Box(900, 760, 150, 150)}
    s = classify(frame(["popup_close"], at=at), tpl)
    assert s.kind == Kind.POPUP and abs(target(s, "close").x - 1500) <= 2
    s = classify(frame(["village_battle", "village_build", "bar_info"], at=at), tpl)
    assert s.kind == Kind.BUILDING and abs(target(s, "info").x - 900) <= 2


def test_bubbles_are_optional_marks_of_the_village(tpl):
    s = classify(frame(["village_battle", "village_build", "bubble_gold"]), tpl)
    assert s.kind == Kind.VILLAGE and "bubble_gold" in s.hits and "bubble_elixir" not in s.hits
    assert "collect_gold" in actions(s) and "collect_elixir" not in actions(s)


def test_the_allowlist_refuses_everything_else(tpl):
    village = classify(frame(["village_battle", "village_build"]), tpl)
    assert target(village, "grass") == VILLAGE_GRASS
    assert target(village, "builders") == NUMBERS["builders"]
    for bad in ("find", "close", "buy", "collect_gold"):
        with pytest.raises(Forbidden):
            target(village, bad)
    menu = classify(frame(["battle_find"]), tpl)
    assert actions(menu) == ["close"]   # Find a Match costs gold: only when farming
    assert actions(menu, farm=True) == ["close", "find"]
    army = classify(frame(["army_tab", "army_close"]), tpl)
    assert actions(army) == ["close"]
    army = classify(frame(["army_tab", "army_close", "army_attack"]), tpl)
    assert actions(army) == ["close"] and actions(army, farm=True) == ["close", "attack", "edit_troops", "edit_spells",
                                                              "heroes"]
    scout = classify(frame(["scout_next", "scout_end"]), tpl)
    with pytest.raises(Forbidden):
        target(scout, "next")
    assert target(scout, "next", farm=True).x == MARKS["scout_next"].box.x
    with pytest.raises(Forbidden):
        target(Screen(Kind.UNKNOWN), "grass")


def test_dialogs_by_title_and_only_their_known_button():
    d = Dialog("Anyone there?", "disconnected", {"RELOAD GAME": Box(489, 620, 356, 144)})
    s = classify(None, None, d)
    assert s.kind == Kind.INACTIVITY and target(s, "RELOAD GAME") == Box(489, 620, 356, 144)
    with pytest.raises(Forbidden):
        target(s, "OK")
    assert classify_dialog(Dialog("Connection lost", "", {})) == Kind.CONNECTION_LOST
    unknown = classify(None, None, Dialog("Something new", "", {"OK": Box(0, 0, 9, 9)}))
    assert unknown.kind == Kind.DIALOG and actions(unknown) == []


def test_other_app_and_no_frame():
    assert classify(frame([]), None, in_front=False).kind == Kind.OTHER_APP
    assert classify(None, None).kind == Kind.UNKNOWN


def test_two_reads_agree_only_on_the_same_screen(tpl):
    a = classify(frame(["village_battle", "village_build"]), tpl)
    b = classify(frame(["village_battle", "village_build"], seed=1), tpl)
    c = classify(frame(["village_battle", "village_build", "bubble_gold"]), tpl)
    assert a.same(b) and not a.same(c)
    assert W == 1140


def test_army_edit_and_drops_only_when_farming(tpl):
    army = classify(frame(["army_tab", "army_close", "troop_bin", "army_dragons10"]), tpl)
    assert "bin_troops" in actions(army, farm=True) and "bin_troops" not in actions(army)
    with pytest.raises(Forbidden):
        target(army, "dragons10", farm=True)   # a look, never a tap
    battle = classify(frame(["battle_damage", "scout_end", "slot_dragon"]), tpl)
    assert target(battle, "drop", farm=True, at=(1000, 400)).x == 994
    for bad in ((1000, 400, False), (300, 800, True), (2000, 760, True), (100, 100, True)):   # not farming; Boost Army; Next; HUD
        with pytest.raises(Forbidden):
            target(battle, "drop", farm=bad[2], at=bad[:2])
    with pytest.raises(Forbidden):
        target(classify(frame(["village_battle", "village_build"]), tpl), "drop", farm=True, at=(1000, 400))


def test_okay_answers_only_the_known_questions(tpl):
    known = classify(frame(["confirm_okay", "confirm_cancel", "confirm_troops", "army_tab"]), tpl)
    assert known.kind == Kind.CONFIRM and target(known, "okay", farm=True)
    other = classify(frame(["confirm_okay", "confirm_cancel"]), tpl)
    with pytest.raises(Forbidden):
        target(other, "okay", farm=True)
    assert actions(other, farm=True) == ["cancel"]


def test_end_battle_s_question_has_its_own_okay(tpl):
    end = classify(frame(["confirm_okay", "confirm_cancel", "confirm_end"]), tpl)
    assert end.kind == Kind.CONFIRM and set(actions(end)) == {"end_okay", "cancel"}   # any session, not only a farming one
    with pytest.raises(Forbidden):
        target(end, "okay", farm=True)   # the Remove troops / Spells Okay stays theirs
    troops = classify(frame(["confirm_okay", "confirm_cancel", "confirm_troops"]), tpl)
    assert "end_okay" not in actions(troops, farm=True)


def test_yes_only_skips_a_chest_opening(tpl):
    chest = classify(frame(["confirm_yes", "confirm_no", "confirm_chest"]), tpl)
    assert chest.kind == Kind.CONFIRM and "yes" in actions(chest)
    other = classify(frame(["confirm_yes", "confirm_no"]), tpl)
    assert actions(other) == ["no"]


def test_a_coin_reads_as_its_resource():
    import cv2
    import numpy as np

    from buddy_farmer.colours import coin
    hsv = np.zeros((540, 1140, 3), np.uint8)
    hsv[100:120, 100:120] = (25, 168, 228)    # the walls' gold coin (measured 2026-12-01)
    hsv[100:120, 200:220] = (147, 138, 207)   # their elixir drop
    hsv[100:120, 300:320] = (90, 30, 200)     # a grey button
    f = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    assert coin(f, Box(204, 204, 28, 28)) == "gold" and coin(f, Box(404, 204, 28, 28)) == "elixir"
    assert coin(f, Box(604, 204, 28, 28)) is None and coin(None, Box(0, 0, 4, 4)) is None


def test_select_hero_s_ticks_move_with_the_popup(tpl):
    # 12-09 15:01: a second hero slot narrowed the first one's card, Select Hero hung 114 px further left (a hold)
    from buddy_farmer.layout import HERO_TICKS
    at = {"hero_pick_title": Box(686, 192, 220, 44)}
    s = classify(frame(["hero_pick_title"], at=at), tpl)
    assert s.kind == Kind.HERO_PICK
    assert abs(target(s, "pick1", farm=True).x - (HERO_TICKS[1].x - 114)) <= 2
    s = classify(frame(["equip_pick_title"], at={"equip_pick_title": Box(642, 192, 304, 44)}),
                 tpl)
    assert s.kind == Kind.EQUIP_PICK


def test_a_guide_s_bubble_is_tapped_inside_wherever_it_hangs(tpl):
    at = {"tut_bubble": Box(1204, 710, 44, 32), "tut_bubble_r": Box(1652, 712, 44, 32)}   # the Craft Event's (#137)
    s = classify(frame(["tut_bubble", "tut_bubble_r", "popup_close"], at=at), tpl)
    b = target(s, "next")
    assert s.kind == Kind.TUTORIAL and actions(s) == ["next"]
    assert 1204 + 80 - 2 <= b.x <= 1204 + 80 + 2 and 710 + 40 - 2 <= b.y <= 710 + 40 + 2
    apart = {"tut_bubble": Box(464, 520, 44, 32), "tut_bubble_r": Box(1200, 520, 44, 32)}   # two corners, no bubble
    assert classify(frame(["tut_bubble", "tut_bubble_r", "popup_close"], at=apart), tpl).kind == Kind.POPUP


def test_a_guide_s_arrow_points_only_at_the_playfield(tpl):
    s = classify(frame(["tut_arrow", "village_battle", "village_build"]), tpl)
    x, y = target(s, "point").center
    assert s.kind == Kind.VILLAGE and abs(x - 1140) <= 4 and abs(y - 486) <= 4
    hud = classify(frame(["tut_arrow", "village_battle", "village_build"],
                         at={"tut_arrow": Box(500, 740, 80, 84)}), tpl)   # over the bottom bar
    assert "tut_arrow" in hud.hits and "point" not in actions(hud)
    with pytest.raises(Forbidden):
        target(hud, "point")
    with pytest.raises(Forbidden):
        target(classify(frame(["village_battle", "village_build"]), tpl), "point")


@pytest.mark.parametrize("mark, dx", [("shop_tab", 0), ("shop_tab", 80), ("shop_tab2", 80), ("shop_tab2", -80)])
def test_shop_offers_tab_moves_with_the_tabs(mark, dx):
    # 12-14: a 7th tab moved the centred row 80 px right; Offers stays 5 tabs right of the sword's
    from buddy_farmer.layout import SHOP_OFFERS_TAB
    from buddy_farmer.templates import Hit
    b = MARKS[mark].box
    s = Screen(Kind.SHOP, {mark: Hit(0.93, Box(b.x + dx, b.y, b.w, b.h)), "shop_close": Hit(0.99, MARKS["shop_close"].box)})
    assert target(s, "offers").x == SHOP_OFFERS_TAB.x + dx


def test_shop_offers_needs_a_tab():
    with pytest.raises(Forbidden):
        target(Screen(Kind.SHOP, {}), "offers")
