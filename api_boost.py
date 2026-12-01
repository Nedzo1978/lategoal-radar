import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
import streamlit as st


def _get_secret(name):
    try:
        val = st.secrets.get(name, "")
        return str(val).strip() if val else ""
    except Exception:
        return ""


def _norm(txt):
    s = unicodedata.normalize("NFKD", str(txt or "")).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"\b(fc|cf|sc|ac|as|fk|sk|sv|vfl|vfb|tsg|fsv|rb|1|ud|cd|rcd|sd|afc|utd|united|city|sporting|real|club|de|la|el)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


@st.cache_data(ttl=180, show_spinner=False)
def _fetch_goal_api(key):
    if not key:
        return [], "off"
    headers = {"X-API-Key": key, "Authorization": f"Bearer {key}"}
    last_code = "conn_err"
    for url, params in (
        ("https://goal-api.com", {}),
        ("https://goal-api.com", {"status": "LIVE"}),
        ("https://goal-api.com", {"status": "LIVE"}),
    ):
        try:
            r = requests.get(url, headers=headers, params=params, timeout=6)
            last_code = f"HTTP_{r.status_code}"
            if r.status_code == 200:
                js = r.json()
                if isinstance(js, list):
                    return js, "ok"
                if isinstance(js, dict):
                    for k in ("data", "fixtures", "matches", "response", "results"):
                        if isinstance(js.get(k), list):
                            return js[k], "ok"
                    return [], "ok"
            if r.status_code == 429:
                return [], "limit_429"
        except Exception as e:
            last_code = type(e).__name__
            continue
    return [], last_code

def get_sportmonks_boost(heim, gast):
    token = _get_secret("SPORTMONKS_TOKEN")
    if not token:
        return {}
    data, status = _fetch_sportmonks(token)
    st.session_state["sm_status"] = status
    if not data:
        return {}
    hn, an = _norm(heim), _norm(gast)
    for fx in data:
        parts = fx.get("participants", [])
        ph = next((p.get("name", "") for p in parts if p.get("meta", {}).get("location") == "home"), "")
        pa = next((p.get("name", "") for p in parts if p.get("meta", {}).get("location") == "away"), "")
        nh, na = _norm(ph), _norm(pa)
        if (hn and (hn in nh or nh in hn)) and (an and (an in na or na in an)):
            hid = next((p.get("id") for p in parts if p.get("meta", {}).get("location") == "home"), None)
            aid = next((p.get("id") for p in parts if p.get("meta", {}).get("location") == "away"), None)
            da_h = da_a = red_h = red_a = 0
            for st_item in fx.get("statistics", []):
                tid = st_item.get("type_id")
                pid = st_item.get("participant_id")
                val = int(st_item.get("data", {}).get("value") or 0)
                if tid == 44:
                    if pid == hid:
                        da_h = val
                    elif pid == aid:
                        da_a = val
                elif tid == 83:
                    if pid == hid:
                        red_h = val
                    elif pid == aid:
                        red_a = val
            return {"da_h": da_h, "da_a": da_a, "red_h": red_h, "red_a": red_a}
    return {}


@st.cache_data(ttl=120, show_spinner=False)
def _fetch_goal_api(key):
    if not key:
        return [], "off"
    headers = {"Authorization": f"Bearer {key}"}
    last_st = "err"
    for url, params in (
        ("https://goal-api.com", {"status": "LIVE"}),
        ("https://goal-api.com", {}),
        ("https://api.goal-api.com/v1/leagues", {"limit": 1}),
    ):
        try:
            r = requests.get(url, headers=headers, params=params, timeout=6)
            last_st = f"HTTP_{r.status_code}"
            if r.status_code == 200:
                js = r.json()
                d = js.get("data", js) if isinstance(js, dict) else js
                if isinstance(d, list):
                    return d, "ok"
                if isinstance(d, dict):
                    for k in ("matches", "fixtures", "items", "results"):
                        if isinstance(d.get(k), list):
                            return d[k], "ok"
                    return [], "ok"
        except Exception:
            continue
    return [], last_st


@st.cache_data(ttl=90, show_spinner=False)
def _fetch_goal_api(key):
    if not key:
        return [], "off"
    headers = {"X-API-Key": key, "Authorization": f"Bearer {key}"}
    for url, params in (
        ("https://goal-api.com", {}),
        ("https://goal-api.com", {"status": "LIVE"}),
    ):
        try:
            r = requests.get(url, headers=headers, params=params, timeout=6)
            if r.status_code == 200:
                js = r.json()
                items = js.get("data", js) if isinstance(js, dict) else js
                if isinstance(items, list):
                    return items, "ok"
        except Exception:
            continue
    return [], "err"


def get_extra_live_events(seen_pairs):
    extra = []
    af_key = _get_secret("APIFOOTBALL_KEY")
    if af_key:
        rows, rem, status = _fetch_apifootball(af_key)
        st.session_state["af_rem"] = rem
        st.session_state["af_status"] = status
        for fx in rows:
            lg = fx.get("league", {})
            tm = fx.get("teams", {})
            gl = fx.get("goals", {})
            st_info = fx.get("fixture", {}).get("status", {})
            hn = tm.get("home", {}).get("name", "")
            an = tm.get("away", {}).get("name", "")
            pair = (_norm(hn), _norm(an))
            if not pair[0] or not pair[1] or pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            elp = int(st_info.get("elapsed") or 0)
            short = str(st_info.get("short") or "")
            extra.append({
                "id": f"af_{fx.get('fixture', {}).get('id')}",
                "_league_label": f"🌍 {lg.get('country', '')}: {lg.get('name', 'Liga')}",
                "status": {"type": {"state": "in", "detail": f"{elp}'" if short != "HT" else "HT"}},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": hn}, "score": str(gl.get("home") or 0), "statistics": []},
                        {"homeAway": "away", "team": {"displayName": an}, "score": str(gl.get("away") or 0), "statistics": []},
                    ]
                }],
            })

    goal_key = _get_secret("GOAL_API_KEY")
    if goal_key:
        g_rows, g_status = _fetch_goal_api(goal_key)
        st.session_state["goal_status"] = g_status
        for m in g_rows:
            ht = m.get("homeTeam") or m.get("home_team") or {}
            at = m.get("awayTeam") or m.get("away_team") or {}
            hn = ht.get("name", "") if isinstance(ht, dict) else str(ht)
            an = at.get("name", "") if isinstance(at, dict) else str(at)
            pair = (_norm(hn), _norm(an))
            if not pair[0] or not pair[1] or pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            lg_obj = m.get("competition") or m.get("league") or {}
            lg_name = lg_obj.get("name", "GOAL-API Live") if isinstance(lg_obj, dict) else str(lg_obj)
            sc = m.get("score") or {}
            th = sc.get("home", m.get("homeScore", 0))
            tg = sc.get("away", m.get("awayScore", 0))
            elp = int(m.get("minute") or m.get("elapsed") or 0)
            extra.append({
                "id": f"goal_{m.get('id', pair[0]+pair[1])}",
                "_league_label": f"🎯 {lg_name}",
                "status": {"type": {"state": "in", "detail": f"{elp}'"}},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": hn}, "score": str(th or 0), "statistics": []},
                        {"homeAway": "away", "team": {"displayName": an}, "score": str(tg or 0), "statistics": []},
                    ]
                }],
            })
    return extra
@st.cache_data(ttl=2700, show_spinner=False)
def _fetch_odds_snapshot(api_key):
    if not api_key:
        return [], None
    try:
        r = requests.get(
            "https://the-odds-api.com",
            params={"apiKey": api_key, "regions": "eu", "markets": "totals", "oddsFormat": "decimal"},
            timeout=6,
        )
        rem = r.headers.get("x-requests-remaining")
        rem_int = int(float(rem)) if rem is not None else None
        if r.status_code != 200:
            return [], rem_int
        return r.json(), rem_int
    except Exception:
        return [], None


@st.cache_data(ttl=60, show_spinner=False)
def _fetch_sharp_odds(api_key):
    if not api_key:
        return []
    try:
        r = requests.get(
            "https://sharpapi.io",
            headers={"X-Api-Key": api_key},
            params={"sport": "soccer", "market": "totals", "live": "true"},
            timeout=6,
        )
        if r.status_code != 200:
            st.session_state["sharp_status"] = f"err_{r.status_code}"
            return []
        st.session_state["sharp_status"] = "ok"
        js = r.json()
        return js.get("data", js) if isinstance(js, dict) else (js if isinstance(js, list) else [])
    except Exception:
        st.session_state["sharp_status"] = "err"
        return []


def check_alarm_value(g):
    if "1. HZ" in str(g.get("markt", "")):
        return ""

    cache = st.session_state.setdefault("real_odds_cache", {})
    target_line = (g.get("th", 0) + g.get("tg", 0)) + 0.5
    cache_key = f"{g.get('id', '')}_{target_line}"
    hn, an = _norm(g.get("heim", "")), _norm(g.get("gast", ""))

    if cache_key in cache:
        best_odd, src_tag = cache[cache_key]
    else:
        best_odd, src_tag = 0.0, "Buchmacher"
        odds_key = _get_secret("ODDS_API_KEY")
        rem_known = st.session_state.get("odds_rem")
        if odds_key and not st.session_state.get("odds_empty") and not (isinstance(rem_known, int) and rem_known <= 5):
            events, rem = _fetch_odds_snapshot(odds_key)
            if rem is not None:
                st.session_state["odds_rem"] = rem
                if rem <= 5:
                    st.session_state["odds_empty"] = True
            for ev in events:
                eh, ea = _norm(ev.get("home_team", "")), _norm(ev.get("away_team", ""))
                if (hn and (hn in eh or eh in hn)) and (an and (an in ea or ea in an)):
                    for bm in ev.get("bookmakers", ()):
                        for mkt in bm.get("markets", ()):
                            if mkt.get("key") == "totals":
                                for out in mkt.get("outcomes", ()):
                                    if out.get("name") == "Over" and abs(float(out.get("point", 0)) - target_line) < 0.01:
                                        best_odd = max(best_odd, float(out.get("price", 0)))

        sharp_key = _get_secret("SHARP_API_KEY")
        if best_odd <= 1.01 and sharp_key:
            s_events = _fetch_sharp_odds(sharp_key)
            for ev in s_events:
                eh = _norm(ev.get("home_team") or ev.get("home", ""))
                ea = _norm(ev.get("away_team") or ev.get("away", ""))
                if (hn and (hn in eh or eh in hn)) and (an and (an in ea or ea in an)):
                    src_tag = "SharpAPI"
                    for item in ev.get("odds", ev.get("outcomes", [])):
                        pt = float(item.get("line", item.get("point", 0)) or 0)
                        side = str(item.get("selection", item.get("name", ""))).lower()
                        price = float(item.get("decimal", item.get("price", 0)) or 0)
                        if "over" in side and abs(pt - target_line) < 0.01:
                            best_odd = max(best_odd, price)

        cache[cache_key] = (best_odd, src_tag)

    fair = float(g.get("quote", 0))
    if best_odd > 1.01 and fair > 1.01:
        val_pct = int(round(((best_odd / fair) - 1.0) * 100))
        if val_pct >= 3:
            return f" | 💎 {src_tag}: {best_odd:.2f} ({val_pct:+}% Value)"
        return f" | 📊 {src_tag}: {best_odd:.2f}"
    return ""


def get_api_status_line(extra_count=0):
    parts = ["📡 ESPN aktiv"]

    sm_tok = _get_secret("SPORTMONKS_TOKEN")
    if sm_tok:
        sm_st = st.session_state.get("sm_status", "bereit")
        parts.append("⚡ Sportmonks v3: aktiv" if sm_st in ("ok", "bereit") else f"⚡ Sportmonks: {sm_st}")

    odds_key = _get_secret("ODDS_API_KEY")
    if odds_key:
        rem = st.session_state.get("odds_rem")
        parts.append(f"💎 Odds-API: {rem}/500 Credits" if rem is not None else "💎 Odds-API: Bereit/500 Credits")

    sharp_key = _get_secret("SHARP_API_KEY")
    if sharp_key:
        sh_st = st.session_state.get("sharp_status", "bereit")
        parts.append("⚡ SharpAPI: aktiv" if sh_st in ("ok", "bereit") else f"⚡ SharpAPI: {sh_st}")

    af_key = _get_secret("APIFOOTBALL_KEY")
    if af_key:
        af_st = st.session_state.get("af_status", "bereit")
        af_rem = st.session_state.get("af_rem")
        if af_st == "suspended":
            parts.append("⚽ API-Football: pausiert")
        elif af_rem is not None:
            parts.append(f"⚽ API-Football: {af_rem}/100 heute übrig")
        else:
            parts.append("⚽ API-Football: aktiv")

    goal_key = _get_secret("GOAL_API_KEY")
    if goal_key:
        g_st = st.session_state.get("goal_status", "bereit")
        parts.append("🎯 GOAL-API: aktiv" if g_st in ("ok", "bereit") else f"🎯 GOAL-API: {g_st}")

    return " | ".join(parts)
    
def get_dynamic_leagues(extra_leagues=None, league_names=None):
    orig_is_tuple = isinstance(extra_leagues, tuple)
    extra_list = list(extra_leagues or [])
    names_dict = dict(league_names or {})
    seen_pairs = set()
    events = get_extra_live_events(seen_pairs)
    added = 0
    for ev in events:
        lg_code = ev.get("id", "live_extra")
        lg_label = ev.get("_league_label", "🌍 Live-Liga")
        if lg_code not in extra_list:
            extra_list.append(lg_code)
            names_dict[lg_code] = lg_label
            added += 1
    out_leagues = tuple(extra_list) if orig_is_tuple else extra_list
    return out_leagues, names_dict, added

