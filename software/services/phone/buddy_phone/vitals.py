"""The phone's vitals from one `adb shell` run: what the panel's phone card shows (#122). Pure: no adb here.

`SCRIPT` prints sections headed `@<name>`; `parse()` turns its output into the retained `buddy/phone/state`
payload. Kinds only for the app in front (`front`): the panel has no login (D19) and the repo never names the
screener's app.
"""

import re

# Read-only: getprop, dumpsys, /proc. Nothing here wakes the screen or touches an app.
# No `grep -m1`: it closes the pipe early and dumpsys complains on stderr.
SCRIPT = """\
echo @model; getprop ro.product.manufacturer; getprop ro.product.model
echo @android; getprop ro.build.version.release
echo @battery; dumpsys battery
echo @power; dumpsys power | grep mWakefulness=
echo @focus; dumpsys window windows | grep mCurrentFocus
echo @home; cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.HOME
echo @df; df /data
echo @mem; head -3 /proc/meminfo
echo @uptime; cat /proc/uptime
echo @wifi; cat /proc/net/wireless
"""

PLUGGED = (("AC powered", "ac"), ("USB powered", "usb"), ("Wireless powered", "wireless"))


def sections(out: str) -> dict[str, list[str]]:
    secs: dict[str, list[str]] = {}
    cur: list[str] | None = None
    for line in out.replace("\r", "").splitlines():
        if line.startswith("@") and line[1:].isalnum():
            cur = secs.setdefault(line[1:], [])
        elif cur is not None and line.strip():
            cur.append(line.strip())
    return secs


def _field(lines: list[str], key: str) -> str | None:
    for line in lines:
        k, sep, v = line.partition(":")
        if sep and k.strip() == key:
            return v.strip()
    return None


def battery(lines: list[str]) -> dict | None:
    level, temp, status = (_field(lines, k) for k in ("level", "temperature", "status"))
    if not (level and temp and status) or not (level + temp + status).lstrip("-").isdigit():
        return None
    return {"level": int(level), "temp_c": int(temp) / 10,
            "charging": int(status) in (2, 5),   # 2 charging, 5 full (plugged in)
            "plugged": next((name for key, name in PLUGGED if _field(lines, key) == "true"), "")}


def focus_package(lines: list[str]) -> str:
    """mCurrentFocus=Window{c92dcde u0 pkg/activity} → pkg; a window without an activity (StatusBar, a dialog) →
    its name."""
    m = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([^/ }]+)", " ".join(lines))
    return m.group(1) if m else ""


def front_kind(pkg: str, home: str, apps: dict[str, str]) -> str:
    """game | screener | home | lock | other | none: whose app is in front, never which."""
    if not pkg:
        return "none"
    kind = next((k for k, p in apps.items() if p and p == pkg), "")
    if kind:
        return kind
    if pkg == home:
        return "home"
    return "lock" if pkg in ("StatusBar", "NotificationShade") else "other"


def parse(out: str, now: float, apps: dict[str, str]) -> dict:
    """The payload for a phone that answered (`link: ok`). Values the dump lacks are left out, never guessed.
    `apps`: kind → package (the farmer's game, the screener's app)."""
    s = sections(out)
    p: dict = {"link": "ok"}
    model = " ".join(s.get("model", []))
    if model:
        p["model"] = model
    if s.get("android"):
        p["android"] = s["android"][0]
    if (b := battery(s.get("battery", []))) is not None:
        p["battery"] = b
    awake = any("mWakefulness=Awake" in line for line in s.get("power", []))
    p["screen"] = "on" if awake else "off"
    if awake:
        home = next((line.split("/")[0] for line in s.get("home", []) if "/" in line), "")
        p["front"] = front_kind(focus_package(s.get("focus", [])), home, apps)
    df = next((line.split() for line in s.get("df", [])[1:] if len(line.split()) >= 4), None)
    if df and df[1].isdigit() and df[3].isdigit():
        p["storage"] = {"free_gb": round(int(df[3]) / 1024**2, 1), "total_gb": round(int(df[1]) / 1024**2, 1)}
    mem = {k: int(v.split()[0]) for k, v in (line.split(":", 1) for line in s.get("mem", []) if ":" in line)
           if v.split() and v.split()[0].isdigit()}
    if "MemTotal" in mem and "MemAvailable" in mem:
        p["ram"] = {"used_mb": (mem["MemTotal"] - mem["MemAvailable"]) // 1024, "total_mb": mem["MemTotal"] // 1024}
    up = s.get("uptime", [""])[0].split()
    if up and re.fullmatch(r"\d+(\.\d+)?", up[0]):
        p["boot"] = round((now - float(up[0])) / 60) * 60   # whole minutes: stays put between polls
    wlan = next((line.split() for line in s.get("wifi", []) if line.startswith("wlan0:")), None)
    if wlan and len(wlan) >= 4:
        dbm = wlan[3].rstrip(".")
        if dbm.lstrip("-").isdigit() and -150 < int(dbm) < 0:   # 0 / -256: not associated
            p["wifi_dbm"] = int(dbm)
    return p
