from datetime import datetime
import unicodedata
from zoneinfo import ZoneInfo
import requests
import streamlit as st

ODDS_BASE = ".".join(("https://api", "the-odds-api", "com")) + "/v4"
APIFB_BASE = ".".join(("https://v3", "football", "api-sports", "io"))
SM_BASE = ".".join(("https://api", "sportmonks", "com")) + "/v3/football"

APIFB_TO_ESPN = {
    ("Denmark", "Superliga"): ("den.1", "🇩🇰 Dänemark Superliga"),
    ("Norway", "Eliteserien"): ("nor.1", "🇳🇴 Norwegen Eliteserien"),
    ("Sweden", "Allsvenskan"): ("swe.1", "🇸🇪 Schweden Allsvenskan"),
    ("Poland", "Ekstraklasa"): ("pol.1", "🇵🇱 Polen Ekstraklasa"),
    ("Greece", "Super League 1"): ("gre.1", "🇬🇷 Griechenland Super League"),
    ("Croatia", "HNL"): ("cro.1", "🇭🇷 Kroatien HNL"),
    ("Serbia", "Super Liga"): ("srb.1", "🇷🇸 Serbien Super Liga"),
    ("Hungary", "NB I"): ("hun.1", "🇭🇺 Ungarn NB I"),
    ("Bulgaria", "First League"): ("bul.1", "🇧🇬 Bulgarien First League"),
    ("Mexico", "Liga MX"): ("mex.1", "🇲🇽 Mexiko Liga MX"),
    ("Colombia", "Primera A"): ("col.1", "🇨🇴 Kolumbien Primera A"),
    ("Chile", "Primera Division"): ("chi.1", "🇨🇱 Chile Primera División"),
    ("Japan", "J1 League"): ("jpn.1", "🇯🇵 Japan J1 League"),
    ("South-Korea", "K League 1"): ("kor.1", "🇰🇷 Südkorea K League 1"),
    ("Germany", "DFB Pokal"): ("ger.dfb_pokal", "🇩🇪 DFB-Pokal"),
    ("England", "League Cup"): ("eng.league_cup", "🏴󠁧󠁢󠁥󠁮󠁧󠁿 EFL Carabao Cup"),
    ("World", "UEFA Champions League"): ("uefa.champions", "🇪🇺 Champions League"),
    ("World", "UEFA Europa League"): ("uefa.europa", "🇪🇺 Europa League"),
    ("World", "UEFA Europa Conference League"): ("uefa.europa.conf", "🇪🇺 Conference League"),
    ("World", "Copa Libertadores"): ("conmebol.libertadores", "🌎 Copa Libertadores"),
    ("World", "Copa Sudamericana"): ("conmebol.sudamericana", "🌎 Copa Sudamericana"),
}

SM_STAT_MAP = {
    43: "attacks",
    44: "dangerous_attacks",
    45: "possession",
    42: "shots_total",
    86: "shots_on_target",
    34: "corners",
    83: "redcards",
}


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


@st.cache_data(ttl=55, show_spinner=False)
def _fetch_sportmonks_inplay(api_key):
    if not api_key:
        return (), "off", None
    try:
        r = requests.get(
            f"{SM_BASE}/livescores/inplay",
            params={
                "api_token": api_key,
                "include": "participants;statistics",
            },
            timeout=6,
        )
        body = r.json() if r.text.strip() else {}
        rem_sm = body.get("rate_limit", {}).get("remaining")
        if r.status_code != 200:
            return (), f"err_{r.status_code}", rem_sm
        parsed = []
        for fix in body.get("data", ()):
            parts = fix.get("participants", ())
            home_id, away_id = None, None
            home_name, away_name = "", ""
            for p in parts:
                loc = p.get("meta", {}).get("location", "")
                if loc == "home":
                    home_id, home_name = p.get("id"), p.get("name", "")
                elif loc == "away":
                    away_id, away_name = p.get("id"), p.get("name", "")
            if not home_id or not away_id:
                continue

            h_stats, a_stats = {}, {}
            for st_item in fix.get("statistics", ()):
                tid = st_item.get("type_id")
                key_name = SM_STAT_MAP.get(tid)
                if not key_name:
                    dev = str(st_item.get("type", {}).get("developer_name", "")).lower()
                    if "dangerous" in dev:
                        key_name = "dangerous_attacks"
                    elif "attack" in dev:
                        key_name = "attacks"
                if not key_name:
                    continue
                val_raw = st_item.get("data", {}).get("value", 0)
                try:
                    val = int(float(val_raw))
                except Exception:
                    val = 0
                pid = st_item.get("participant_id")
                if pid == home_id:
                    h_stats[key_name] = val
                elif pid == away_id:
                    a_stats[key_name] = val

            parsed.append({
                "hn": _norm(home_name),
                "an": _norm(away_name),
                "h": h_stats,
                "a": a_stats,
            })
        return tuple(parsed), "ok", rem_sm
    except Exception:
        return (), "err", None
def get_sportmonks_boost(heim, gast):
    sm_key = _get_secret("SPORTMONKS_KEY")
    if not sm_key:
        return None
    matches, status, rem_sm = _fetch_sportmonks_inplay(sm_key)
    st.session_state["sm_status"] = status
    if rem_sm is not None:
        st.session_state["sm_rem"] = rem_sm
    if not matches:
        return None

    hn, an = _norm(heim), _norm(gast)
    for m in matches:
        if (hn and (hn in m["hn"] or m["hn"] in hn)) and (an and (an in m["an"] or m["an"] in an)):
            return m
    return None


@st.cache_data(ttl=2700, show_spinner=False)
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
def _fetch_apifb_daily_leagues(api_key, date_str):
    if not api_key:
        return {}, None
    try:
        r = requests.get(
            f"{APIFB_BASE}/fixtures",
            headers={"x-apisports-key": api_key},
            params={"date": date_str},
            timeout=8,
        )
        rem = r.headers.get("x-ratelimit-requests-remaining")
        rem_int = int(float(rem)) if rem is not None else None
        if r.status_code != 200:
            return {}, rem_int if rem_int is not None else 0
        found = {}
        for item in r.json().get("response", ()):
            lg = item.get("league", {})
            key = (lg.get("country", ""), lg.get("name", ""))
            if key in APIFB_TO_ESPN:
                slug, label = APIFB_TO_ESPN[key]
                found[slug] = label
        return found, rem_int
    except Exception:
        return {}, None


def get_dynamic_leagues(base_leagues, base_names):
    apifb_key = _get_secret("APIFOOTBALL_KEY")
    if not apifb_key or st.session_state.get("apifb_empty"):
        return base_leagues, base_names, 0
    rem_known = st.session_state.get("apifb_rem")
    if isinstance(rem_known, int) and rem_known <= 5:
        st.session_state["apifb_empty"] = True
        return base_leagues, base_names, 0

    today_de = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d")
    extra_map, rem = _fetch_apifb_daily_leagues(apifb_key, today_de)
    if rem is not None:
        st.session_state["apifb_rem"] = rem
        if rem <= 5:
            st.session_state["apifb_empty"] = True

    merged_names = dict(base_names)
    added = []
    for slug, label in extra_map.items():
        if slug not in merged_names:
            merged_names[slug] = label
            added.append(slug)
    return tuple(base_leagues) + tuple(added), merged_names, len(added)


def get_api_status_line(extra_count=0):
    sm_key = _get_secret("SPORTMONKS_KEY")
    odds_key = _get_secret("ODDS_API_KEY")
    apifb_key = _get_secret("APIFOOTBALL_KEY")
    if not sm_key and not odds_key and not apifb_key:
        return "📡 Datenquelle: ESPN Live-Engine (100 % kostenlos)"

    parts = ["📡 ESPN aktiv"]
    if sm_key:
        sm_st = st.session_state.get("sm_status", "ok")
        sm_rem = st.session_state.get("sm_rem")
        rem_txt = f" ({sm_rem}/Std. frei)" if sm_rem is not None else ""
        if str(sm_st).startswith("err"):
            parts.append(f"🟡 Sportmonks ({sm_st})")
        else:
            parts.append(f"⚡ Sportmonks v3: aktiv{rem_txt}")

    if odds_key:
        if st.session_state.get("odds_empty"):
            parts.append("🟡 Odds-API: 0 übrig (Auto-Fallback ESPN)")
        else:
            r_disp = st.session_state.get("odds_rem", "Bereit")
            parts.append(f"💎 Odds-API: {r_disp}/500 Credits")

    if apifb_key:
        if st.session_state.get("apifb_empty"):
            parts.append("🟡 API-Football: Limit erreicht (Fallback ESPN)")
        else:
            fb_disp = st.session_state.get("apifb_rem", "?")
            plus_txt = f" (+{extra_count} Tages-Ligen)" if extra_count > 0 else ""
            parts.append(f"⚽ API-Football: {fb_disp}/100 heute übrig{plus_txt}")

    return " | ".join(parts)


def check_alarm_value(g):
    if "1. HZ" in str(g.get("markt", "")):
        return ""
    odds_key = _get_secret("ODDS_API_KEY")
    if not odds_key or st.session_state.get("odds_empty"):
        return ""
    rem_known = st.session_state.get("odds_rem")
    if isinstance(rem_known, int) and rem_known <= 5:
        st.session_state["odds_empty"] = True
        return ""

    cache = st.session_state.setdefault("real_odds_cache", {})
    target_line = (g.get("th", 0) + g.get("tg", 0)) + 0.5
    cache_key = f"{g.get('id', '')}_{target_line}"

    if cache_key in cache:
        best_odd = cache[cache_key]
    else:
        events, rem = _fetch_odds_snapshot(odds_key)
        if rem is not None:
            st.session_state["odds_rem"] = rem
            if rem <= 5:
                st.session_state["odds_empty"] = True

        hn, an = _norm(g.get("heim", "")), _norm(g.get("gast", ""))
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
        cache[cache_key] = best_odd

    fair = float(g.get("quote", 0))
    if best_odd > 1.01 and fair > 1.01:
        val_pct = int(round(((best_odd / fair) - 1.0) * 100))
        if val_pct >= 3:
            return f" | 💎 Buchmacher: {best_odd:.2f} ({val_pct:+}% Value)"
        return f" | 📊 Buchmacher: {best_odd:.2f}"
    return ""
