#include "touch.hpp"

#include <gtest/gtest.h>
#include <linux/input.h>

using namespace farmer_touch;

TEST(TouchParse, KnownLines) {
    auto d = parse("d 1 100 2000 50 8\n");
    ASSERT_TRUE(d);
    EXPECT_EQ(d->op, Op::down);
    EXPECT_EQ(d->id, 1);
    EXPECT_EQ(d->x, 100);
    EXPECT_EQ(d->y, 2000);
    EXPECT_EQ(parse("m 0 1 2 3 4")->op, Op::down);
    EXPECT_EQ(parse("u 9")->op, Op::up);
    EXPECT_EQ(parse("c")->op, Op::commit);
    EXPECT_EQ(parse("w 70")->ms, 70);
    EXPECT_EQ(parse("s abc12")->token, "abc12");
}

TEST(TouchParse, RefusesBadLines) {
    for (const char* bad : {"", "x", "d 1 2 3 4", "d 10 1 1 1 1", "d 0 -1 1 1 1", "d 0 1 1 0 1", "u", "u 11",
                            "w 10001", "w -1", "w x", "c extra", "dd 0 1 1 1 1", "s", "d 0 1 1 1 1 9"})
        EXPECT_FALSE(parse(bad)) << bad;
}

TEST(TouchFrame, TapIsDownThenUpWithBtnTouch) {
    Touch t;
    t.apply(*parse("d 0 500 1200 50 8"));
    auto down = t.frame();
    std::vector<Event> want{{EV_ABS, ABS_MT_TRACKING_ID, 0}, {EV_ABS, ABS_MT_POSITION_X, 500},
                            {EV_ABS, ABS_MT_POSITION_Y, 1200}, {EV_ABS, ABS_MT_PRESSURE, 50},
                            {EV_ABS, ABS_MT_TOUCH_MAJOR, 8},     {EV_SYN, SYN_MT_REPORT, 0},
                            {EV_KEY, BTN_TOUCH, 1},              {EV_SYN, SYN_REPORT, 0}};
    EXPECT_EQ(down, want);
    t.apply(*parse("u 0"));
    std::vector<Event> up{{EV_SYN, SYN_MT_REPORT, 0}, {EV_KEY, BTN_TOUCH, 0}, {EV_SYN, SYN_REPORT, 0}};
    EXPECT_EQ(t.frame(), up);
}

TEST(TouchFrame, TwoFingersAndMovesKeepBtnTouchOnce) {
    Touch t;
    t.apply(*parse("d 0 100 100 50 8"));
    t.apply(*parse("d 1 900 100 50 8"));
    auto f = t.frame();
    EXPECT_EQ(f.size(), 6u * 2 + 2);   // two contacts, BTN_TOUCH, SYN_REPORT
    t.apply(*parse("m 1 800 100 50 8"));
    f = t.frame();
    EXPECT_EQ(f.size(), 6u * 2 + 1);   // still touching: no BTN_TOUCH
    EXPECT_EQ(f[7], (Event{EV_ABS, ABS_MT_POSITION_X, 800}));
}

TEST(TouchFrame, ReleaseLiftsEveryFingerOnce) {
    Touch t;
    EXPECT_TRUE(t.release().empty());
    t.apply(*parse("d 3 1 1 1 1"));
    t.frame();
    auto r = t.release();
    ASSERT_FALSE(r.empty());
    EXPECT_EQ(r[1], (Event{EV_KEY, BTN_TOUCH, 0}));
    EXPECT_FALSE(t.any_down());
    EXPECT_TRUE(t.release().empty());
}
