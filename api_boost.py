import unicodedata
import requests
import streamlit as st

ODDS_BASE = ".".join(("https://api", "the-odds-api", "com")) + "/v4"
APIFB_BASE = ".".join(("https://v3", "football", "api-sports", "io"))


def _get_secret(name):
    try:
        val = st.secrets.get(name, "")
        return val.strip() if isinstance(val, str) else ""
    except Exception:
        return ""


def _norm(txt):
    s = unicodedata.normalize("NFKD", str(txt).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    for w in ("fc ", " fc", "cf ", " cf", "sc ", " sc", "ac ", " ac", "sv ", "vfl ", "vfb ", "rb ", "1. "):
        s = s.replace(w, " ")
    return " ".join(s.split())


@st.cache_data(ttl=43200, show_spinner=False)
def _fetch_odds_snapshot(api_key):
    if not api_key:
        return (), None
    try:
        r = requests.get(
            f"{ODDS_BASE}/sports/soccer/odds",
            params={
                "apiKey": api_key,
                "regions": "eu",
                "markets": "totals",
                "oddsFormat": "decimal",
            },
            timeout=6,
        )
        rem = r.headers.get("x-requests-remaining")
        rem_int = int(float(rem)) if rem is not None else None
        if r.status_code != 200:
            return (), rem_int if rem_int is not None else 0
        return tuple(r.json()), rem_int
    except Exception:
        return (), None


@st.cache_data(ttl=43200, show_spinner=False)
def _fetch_apifb_status(api_key):
    if not api_key:
        return None
    try:
        r = requests.get(
            f"{APIFB_BASE}/status",
            headers={"x-apisports-key": api_key},
            timeout=6,
        )
        rem = r.headers.get("x-ratelimit-requests-remaining")
        if rem is not None:
            return int(float(rem))
        data = r.json().get("response", {}).get("requests", {})
        cur = int(data.get("current", 0))
        lim = int(data.get("limit_day", 100))
        return max(0, lim - cur)
    except Exception:
        return None


def get_api_status_line():
    odds_key = _get_secret("ODDS_API_KEY")
    apifb_key = _get_secret("APIFOOTBALL_KEY")
    if not odds_key and not apifb_key:
        return "📡 Datenquelle: ESPN Live-Engine (100 % kostenlos)"

    parts = ["📡 ESPN aktiv"]
    if odds_key:
        if st.session_state.get("odds_empty"):
            parts.append("🟡 Odds-API: 0 übrig (Auto-Fallback ESPN)")
        else:
            _, rem = _fetch_odds_snapshot(odds_key)
            if rem is not None:
                st.session_state["odds_rem"] = rem
                if rem <= 5:
                    st.session_state["odds_empty"] = True
            r_disp = st.session_state.get("odds_rem", "?")
            parts.append(f"💎 Odds-API: {r_disp}/500 Credits übrig")

    if apifb_key:
        rem_fb = _fetch_apifb_status(apifb_key)
        if rem_fb is not None:
            st.session_state["apifb_rem"] = rem_fb
        fb_disp = st.session_state.get("apifb_rem", "?")
        parts.append(f"⚽ API-Football: {fb_disp}/100 heute übrig")

    return " | ".join(parts)


def check_alarm_value(g):
    odds_key = _get_secret("ODDS_API_KEY")
    if not odds_key or st.session_state.get("odds_empty"):
        return ""
    rem_known = st.session_state.get("odds_rem")
    if isinstance(rem_known, int) and rem_known <= 5:
        st.session_state["odds_empty"] = True
        return ""

    cache = st.session_state.setdefault("real_odds_cache", {})
    gid = g.get("id", "")
    if gid in cache:
        return cache[gid]

    events, rem = _fetch_odds_snapshot(odds_key)
    if rem is not None:
        st.session_state["odds_rem"] = rem
        if rem <= 5:
            st.session_state["odds_empty"] = True

    hn, an = _norm(g.get("heim", "")), _norm(g.get("gast", ""))
    target_line = (g.get("th", 0) + g.get("tg", 0)) + 0.5
    best_odd = 0.0

    for ev in events:
        eh = _norm(ev.get("home_team", ""))
        ea = _norm(ev.get("away_team", ""))
        if (hn and (hn in eh or eh in hn)) and (an and (an in ea or ea in an)):
            for bm in ev.get("bookmakers", ()):
                for mkt in bm.get("markets", ()):
                    if mkt.get("key") == "totals":
                        for out in mkt.get("outcomes", ()):
                            if out.get("name") == "Over" and abs(float(out.get("point", 0)) - target_line) < 0.01:
                                best_odd = max(best_odd, float(out.get("price", 0)))

    fair = float(g.get("quote", 0))
    if best_odd > 1.01 and fair > 1.01:
        val_pct = int(round(((best_odd / fair) - 1.0) * 100))
        tag = f" | 💎 Buchmacher: {best_odd:.2f} ({val_pct:+}% Value)" if val_pct >= 5 else f" | 📊 Markt-Quote: {best_odd:.2f}"
    else:
        tag = ""
    cache[gid] = tag
    return tag
