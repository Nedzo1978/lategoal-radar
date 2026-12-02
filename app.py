from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import io
from itertools import islice
import math
import struct
import time
import wave
from zoneinfo import ZoneInfo
from gtts import gTTS
import plotly.graph_objects as go
import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh
from github_archive import (
    load_archive_rows,
    sync_completed_alarms,
    load_bankroll,
    save_bankroll,
    load_settings,
    save_settings,
)
from api_boost import check_alarm_value, get_api_status_line, get_dynamic_leagues, get_sportmonks_boost

st.set_page_config(page_title="LateGoal Radar 2.1", layout="wide")
st_autorefresh(interval=45000, key="datarefresh")

DEFAULT_CFG = {
    "profil": "⚡ Standard (Wochentags)",
    "min_druck": 70,
    "min_quote": 1.60,
    "max_quote": 2.15,
    "start_hz1": 25,
    "stop_hz1": 38,
    "start_hz2": 65,
    "stop_hz2": 82,
    "nur_knapp": True,
    "risiko_pct": 5.0,
}

if "history" not in st.session_state:
    st.session_state["history"] = {}
if "stat_history" not in st.session_state:
    st.session_state["stat_history"] = {}

STAT_HISTORY = st.session_state["stat_history"]

if "alarm_log" not in st.session_state:
    st.session_state["alarm_log"] = load_archive_rows()
if "saved_bankroll" not in st.session_state:
    st.session_state["saved_bankroll"] = load_bankroll(40.0)
if "saved_cfg" not in st.session_state:
    st.session_state["saved_cfg"] = load_settings(DEFAULT_CFG)
if "spoken_keys" not in st.session_state:
    st.session_state["spoken_keys"] = {}
if "goal_spoken" not in st.session_state:
    st.session_state["goal_spoken"] = set()

try:
    TG_TOKEN = st.secrets.get("TG_TOKEN", "").strip()
    TG_CHAT_ID = str(st.secrets.get("TG_CHAT_ID", "")).strip()
except Exception:
    TG_TOKEN, TG_CHAT_ID = "", ""


def send_telegram(msg):
    if TG_TOKEN and TG_TOKEN != "DEIN_TELEGRAM_BOT_TOKEN" and TG_CHAT_ID:
        try:
            tg_dom = ".".join(("https://api", "telegram", "org"))
            u = f"{tg_dom}/bot{TG_TOKEN}/sendMessage"
            requests.post(
                u,
                json={"chat_id": TG_CHAT_ID, "text": msg, "parse_mode": "HTML"},
                timeout=4,
            )
        except Exception:
            pass


def html(t):
    st.markdown(
        t.replace("[[", "<").replace("]]", ">"), unsafe_allow_html=True
    )


def make_beep_wav():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(22050)
        frames = bytearray()
        for freq, dur in ((880, 0.15), (0, 0.05), (1150, 0.25)):
            for i in range(int(22050 * dur)):
                val = (
                    int(16000 * math.sin(2 * math.pi * freq * i / 22050))
                    if freq > 0
                    else 0
                )
                frames += struct.pack("<h", val)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def play_alarm(txt="Achtung Tor-Alarm! Ein Spiel hat alle Kriterien erreicht."):
    try:
        tts = gTTS(text=txt, lang="de")
        mp3_buf = io.BytesIO()
        tts.write_to_fp(mp3_buf)
        st.audio(mp3_buf.getvalue(), format="audio/mp3", autoplay=True)
    except Exception:
        st.audio(make_beep_wav(), format="audio/wav", autoplay=True)
html("""[[style]]label, label p, .stRadio label p, .stCheckbox label p, .stSlider label p, .stSelectbox label p { color: #ffffff !important; font-weight: 600 !important; }
.stApp { background-color: #0b0719; color: #fff; }
[data-testid="stExpander"] label, [data-testid="stExpander"] summary, [data-testid="stExpander"] summary p { color: #ffffff !important; }
[data-testid="stMetricValue"], [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] p { color: #ffffff !important; }
.stButton > button, .stDownloadButton > button { background-color: #2a1b54 !important; color: #ffffff !important; border: 1px solid #7c4dff !important; }
.card { background-color: #161032; border: 1px solid #4c2a85; border-radius: 12px; padding: 20px; margin-bottom: 15px; }
.alarm-box { background-color: #0d3b26; border: 2px solid #00e676; border-radius: 10px; padding: 15px; text-align: center; color: #00e676; font-size: 20px; font-weight: bold; }
.alarm-card { background: linear-gradient(145deg, #0d3b26, #112a38); border: 2px solid #00e676; border-radius: 12px; padding: 14px 16px; margin-bottom: 12px; box-shadow: 0 4px 12px rgba(0, 230, 118, 0.15); }
.alarm-card-top { display: flex; justify-content: space-between; font-size: 12px; color: #80cbc4; margin-bottom: 6px; font-weight: 600; }
.alarm-card-match { font-size: 16px; font-weight: 800; color: #ffffff; margin-bottom: 6px; }
.alarm-card-tip { background-color: rgba(0, 230, 118, 0.14); border: 1px solid rgba(0, 230, 118, 0.4); border-radius: 8px; padding: 6px 10px; color: #00e676; font-weight: 700; font-size: 14px; margin-bottom: 6px; }
.alarm-card-meta { font-size: 12px; color: #e0e0e0; display: flex; justify-content: space-between; }
.bet-box { background-color: #2b2310; border: 2px solid #ffd54f; border-radius: 10px; padding: 15px; text-align: center; }
[[/style]]""")

BASE_URL = (
    ".".join(("https://site", "api", "espn", "com"))
    + "/apis/site/v2/sports/soccer"
)


def num(v):
    try:
        return int(float(str(v).replace("%", "").strip()))
    except Exception:
        return 0


def get_live_odds(heim, gast, minute, tore_gesamt, state):
    if state != "in":
        return 0.0, ""
    if minute <= 43:
        rest_hz = max(48 - minute, 3)
        tor_rate = 0.036 + (min(tore_gesamt, 4) * 0.002)
        prob = 1 - ((1 - tor_rate) ** rest_hz)
        quote = 1 / max(prob * 1.06, 0.25)
        return (
            max(1.25, min(round(quote, 2), 4.50)),
            f"1. HZ Über {tore_gesamt + 0.5}",
        )

    zusatz_min = 2 if tore_gesamt >= 4 else 0
    rest_min = max((95 + zusatz_min) - minute, 4)
    tor_rate = (
        0.032 + (0.008 if minute >= 70 else 0.0) + (min(tore_gesamt, 6) * 0.002)
    )
    prob = 1 - ((1 - tor_rate) ** rest_min)
    quote = 1 / max(prob * 1.06, 0.25)
    return (
        max(1.12, min(round(quote, 2), 4.50)),
        f"Über {tore_gesamt + 0.5}",
    )


def calc_trend(eid, d, state):
    now = time.time()
    h = st.session_state["history"].setdefault(eid, [])
    h.append((now, d))
    h[:] = [(t, val) for t, val in h if now - t <= 900]
    if state != "in":
        return 0
    old = [val for t, val in h if 240 <= now - t <= 360]
    return (d - old[-1]) if old else 0


def get_stats(code, eid):
    try:
        teams = (
            requests.get(f"{BASE_URL}/{code}/summary?event={eid}", timeout=6)
            .json()
            .get("boxscore", {})
            .get("teams", ())
        )
        return tuple(
            {
                i["name"]: i.get("displayValue", "0")
                for i in teams[x].get("statistics", ())
            }
            for x in (0, 1)
        )
    except Exception:
        return ({}, {})


def analyze(ev):
    comp = next(iter(ev["competitions"]))
    comps_tuple = tuple(comp["competitors"])
    ch, ca = next(iter(comps_tuple)), comps_tuple[-1]
    ln, lc = ev.get("_liga_label") or ev.get("league", {}).get(
        "name"
    ) or "International", ev.get("league", {}).get("slug") or "all"
    det, state = (
        ev["status"]["type"]["shortDetail"],
        ev["status"]["type"]["state"],
    )
    det_clean = str(det).replace("'", "").strip()
    if "+" in det_clean:
        minute = sum(int(p) for p in det_clean.split("+") if p.isdigit())
    else:
        clk = ev["status"].get("displayClock", "0'").replace("'", "").split(":")
        minute = 90 if state == "post" else (45 if det == "HT" else num(next(iter(clk))))
    heim, gast = ch["team"]["displayName"], ca["team"]["displayName"]
    th, tg = num(ch.get("score", 0)), num(ca.get("score", 0))
    sh, sa = get_stats(lc, ev["id"])
    sm = get_sportmonks_boost(heim, gast) if state == "in" else None
    sm_h = sm["h"] if sm else {}
    sm_a = sm["a"] if sm else {}

    hb = sm_h.get("possession") or num(sh.get("possessionPct", 50))
    gb = sm_a.get("possession") or num(sa.get("possessionPct", 50))
    hs = sm_h.get("shots_total") or num(sh.get("totalShots", 0))
    gs = sm_a.get("shots_total") or num(sa.get("totalShots", 0))
    hc = sm_h.get("corners") or num(sh.get("wonCorners", 0))
    gc = sm_a.get("corners") or num(sa.get("wonCorners", 0))
    hst = sm_h.get("shots_on_target") or num(sh.get("shotsOnTarget", 0))
    gst = sm_a.get("shots_on_target") or num(sa.get("shotsOnTarget", 0))

    da_h, da_a = sm_h.get("dangerous_attacks", 0), sm_a.get("dangerous_attacks", 0)
    has_da = (da_h + da_a) > 0
    ha = da_h if has_da else (sm_h.get("attacks") or (num(sh.get("totalPasses", 0)) // 10))
    ga = da_a if has_da else (sm_a.get("attacks") or (num(sa.get("totalPasses", 0)) // 10))

    sot_ges = hst + gst
    daneben = max((hs + gs) - sot_ges, 0)
    ecken_ges = hc + gc
    da_bonus_basis = ((da_h + da_a) * 0.35) if has_da else 0.0
    basis = (sot_ges * 5.5) + (daneben * 1.5) + (ecken_ges * 2.5) + da_bonus_basis
    tempo = basis / max(minute, 6)
    diff = abs(th - tg)
    faktor = (
        1.15
        if diff == 0
        else (1.10 if diff == 1 else (0.75 if diff >= 3 else 1.0))
    )
    red_h, red_a = sm_h.get("redcards", 0), sm_a.get("redcards", 0)
    red_bonus = 6 if (red_h != red_a) else 0
    bonus = (8 if max(hb, gb) >= 65 else 0) + red_bonus
    base_druck = min(int((tempo * 55 * faktor) + bonus), 100)

    h_pwr = (hst * 5.5) + (max(hs - hst, 0) * 1.5) + (hc * 2.5) + (hb * 0.2) + (da_h * 0.35)
    g_pwr = (gst * 5.5) + (max(gs - gst, 0) * 1.5) + (gc * 2.5) + (gb * 0.2) + (da_a * 0.35)
    h_dom = int((h_pwr / max(h_pwr + g_pwr, 1)) * 100)
    dom_team = (
        f"🔥 {heim} ({h_dom}%)"
        if h_dom >= 60
        else (
            f"🔥 {gast} ({100-h_dom}%)"
            if h_dom <= 40
            else f"⚔️ Ausgeglichen ({h_dom}% : {100-h_dom}%)"
        )
    )
    if has_da:
        dom_team += f" • ⚡DA {da_h}:{da_a}"
    if red_h > 0 or red_a > 0:
        dom_team += f" • 🟥 {red_h}:{red_a}"

    return {
        "id": ev["id"],
        "ln": ln,
        "state": state,
        "det": det,
        "min": minute,
        "heim": heim,
        "gast": gast,
        "th": th,
        "tg": tg,
        "hb": hb,
        "gb": gb,
        "hs": hs,
        "gs": gs,
        "hc": hc,
        "gc": gc,
        "hst": hst,
        "gst": gst,
        "ha": ha,
        "ga": ga,
        "druck": base_druck,
        "basis": basis,
        "faktor": faktor,
        "bonus": bonus,
        "dom_team": dom_team,
    }
c1, c2 = st.columns((3, 1))
with c1:
    html("# ⚽ LateGoal Radar [[span style='color:#b388ff']]2.1[[/span]]")
    st.caption(
        "Ganzspiel-Scanner • 1. & 2. HZ Quoten • Auto-Ergebnis-Check • Telegram"
    )
    st.caption(get_api_status_line(globals().get("EXTRA_LIGA_COUNT", 0)))
with c2:
    html("[[br]]")
    if st.button("🔊 Alarm & Sprache testen"):
        play_alarm("System aktiv! Sprachausgabe und Telegram sind bereit.")
        send_telegram(
            "<blockquote>🟩🟩🟩 <b>LATEGOAL RADAR 2.1 TEST</b> 🟩🟩🟩\n✅ Deine farbigen Telegram-Kästen & Sprachausgabe sind bereit!</blockquote>"
        )
        if TG_TOKEN and TG_CHAT_ID:
            st.toast("📲 Telegram-Testnachricht gesendet!")
        else:
            st.warning("⚠️ TG_TOKEN oder TG_CHAT_ID fehlt noch in den Secrets.")

cfg = st.session_state["saved_cfg"]
profil_opts = ("⚡ Standard (Wochentags)", "🔥 Samstag Scharf-Modus")
profil_idx = profil_opts.index(cfg["profil"]) if cfg.get("profil") in profil_opts else 0

profil = st.radio(
    "Filter-Profil:",
    profil_opts,
    index=profil_idx,
    horizontal=True,
)
scharf = profil == "🔥 Samstag Scharf-Modus"

if profil != cfg.get("profil"):
    if scharf:
        cfg.update({"profil": profil, "min_druck": 78, "min_quote": 1.65, "start_hz1": 27, "stop_hz1": 38, "start_hz2": 67, "stop_hz2": 82})
    else:
        cfg.update({"profil": profil, "min_druck": 70, "min_quote": 1.60, "start_hz1": 25, "stop_hz1": 38, "start_hz2": 65, "stop_hz2": 82})
    st.session_state["saved_cfg"] = dict(cfg)
    save_settings(cfg)
    st.rerun()

with st.expander("⚙️ Alarm-Kriterien & Bankroll anpassen", expanded=False):
    sc1, sc2, sc_mq = st.columns(3)
    min_druck = sc1.slider("Mindest-Druckbewertung:", 50, 95, int(cfg["min_druck"]))
    min_quote = sc2.slider("Mindest-Quote:", 1.10, 2.50, float(cfg["min_quote"]), step=0.05)
    max_quote = sc_mq.slider("Max.-Quote:", 1.60, 3.00, float(cfg.get("max_quote", 2.15)), step=0.05)
    sc3, sc4 = st.columns(2)
    start_hz1 = sc3.slider("Start 1. HZ (ab Minute):", 1, 40, int(cfg["start_hz1"]))
    stop_hz1 = sc4.slider("Stopp 1. HZ (max. Minute):", 30, 45, int(cfg["stop_hz1"]))
    sc5, sc6 = st.columns(2)
    start_hz2 = sc5.slider("Start 2. HZ (ab Minute):", 46, 80, int(cfg["start_hz2"]))
    stop_hz2 = sc6.slider("Stopp 2. HZ (max. Minute):", 75, 90, int(cfg["stop_hz2"]))
    nur_knapp = st.checkbox(
        "Nur knappe Spielstände (max. 1 Tor Unterschied)", value=bool(cfg["nur_knapp"])
    )
    st.divider()
    bc1, bc2 = st.columns(2)
    bankroll = bc1.number_input(
        "💰 Aktuelle Bankroll (€):",
        min_value=5.0,
        value=float(st.session_state["saved_bankroll"]),
        step=1.0,
    )
    if bankroll != st.session_state["saved_bankroll"]:
        st.session_state["saved_bankroll"] = bankroll
        save_bankroll(bankroll)
    risiko_pct = bc2.slider("📊 Einsatz pro Wette (%):", 1.0, 5.0, float(cfg["risiko_pct"]), step=0.5)
    einsatz_empf = max(0.5, math.floor((bankroll * (risiko_pct / 100.0)) * 10 + 1e-9) / 10)
    st.caption(f"👉 Aktuelle Einsatz-Empfehlung: **{einsatz_empf:.2f} €** ({risiko_pct:.1f}% von {bankroll:.2f} €)")

new_cfg = {
    "profil": profil,
    "min_druck": min_druck,
    "min_quote": round(min_quote, 2),
    "max_quote": round(max_quote, 2),
    "start_hz1": start_hz1,
    "stop_hz1": stop_hz1,
    "start_hz2": start_hz2,
    "stop_hz2": stop_hz2,
    "nur_knapp": nur_knapp,
    "risiko_pct": round(risiko_pct, 1),
}
if new_cfg != st.session_state["saved_cfg"]:
    st.session_state["saved_cfg"] = new_cfg
    save_settings(new_cfg)

EXTRA_LEAGUES = (
    "ger.1", "ger.2", "ger.3", "ger.dfb_pokal", "aut.1", "sui.1",
    "esp.copa_del_rey", "ita.coppa_italia", "eng.5", "por.1", "eng.1",
    "eng.2", "eng.fa", "sco.tennents", "sco.1", "ita.1", "ita.2",
    "esp.1", "esp.2", "fra.1", "tur.1", "tur.2", "ned.1", "ned.2",
    "bel.1", "cze.1", "rou.1", "ksa.1", "isr.1", "ukr.1", "aus.1",
    "chn.1", "bra.1", "arg.1", "usa.1", "all",
    "fra.coupe_de_france", "uefa.champions", "uefa.europa",
    "uefa.europa.conf",
)

LEAGUE_NAMES = {
    "ger.1": "🇩🇪 Bundesliga",
    "ger.2": "🇩🇪 2. Bundesliga",
    "ger.3": "🇩🇪 3. Liga",
    "ger.dfb_pokal": "🇩🇪 DFB-Pokal",
    "aut.1": "🇦🇹 Österreich Bundesliga",
    "sui.1": "🇨🇭 Schweiz Super League",
    "eng.1": "🇬🇧 Premier League",
    "eng.2": "🇬🇧 Championship",
    "eng.fa": "🇬🇧 FA Cup",
    "sco.tennents": "🇬🇧 Scottish Cup",
    "sco.1": "🇬🇧 Schottland Premiership",
    "ita.1": "🇮🇹 Serie A",
    "ita.2": "🇮🇹 Serie B",
    "esp.1": "🇪🇸 LaLiga",
    "esp.2": "🇪🇸 LaLiga 2",
    "fra.1": "🇫🇷 Ligue 1",
    "esp.copa_del_rey": "🇪🇸 Copa del Rey",
    "ita.coppa_italia": "🇮🇹 Coppa Italia",
    "eng.5": "🇬🇧 England National League",
    "por.1": "🇵🇹 Portugal Liga Portugal",
    "tur.1": "🇹🇷 Süper Lig",
    "tur.2": "🇹🇷 TFF 1. Lig",
    "ned.1": "🇳🇱 Eredivisie",
    "ned.2": "🇳🇱 Eerste Divisie",
    "bel.1": "🇧🇪 Jupiler Pro League",
    "cze.1": "🇨🇿 Tschechien 1. Liga",
    "rou.1": "🇷🇴 Rumänien SuperLiga",
    "ksa.1": "🇸🇦 Saudi Pro League",
    "isr.1": "🇮🇱 Israel Premier League",
    "ukr.1": "🇺🇦 Ukraine Premier Liga",
    "aus.1": "🇦🇺 Australien A-League",
    "chn.1": "🇨🇳 China Super League",
    "bra.1": "🇧🇷 Brasilien Série A",
    "arg.1": "🇦🇷 Argentinien Liga Prof.",
    "usa.1": "🇺🇸 USA MLS",
    "fra.coupe_de_france": "🇫🇷 Coupe de France",
    "uefa.champions": "🇪🇺 Champions League",
    "uefa.europa": "🇪🇺 Europa League",
    "uefa.europa.conf": "🇪🇺 Conference League",
}

EXTRA_LEAGUES, LEAGUE_NAMES, EXTRA_LIGA_COUNT = get_dynamic_leagues(EXTRA_LEAGUES, LEAGUE_NAMES)


def fetch_board(code):
    try:
        data = requests.get(f"{BASE_URL}/{code}/scoreboard", timeout=6).json()
        board_name = next(iter(data.get("leagues", ())), {}).get("name", "")
        evs = data.get("events", ())
        for ev in evs:
            slug = ev.get("league", {}).get("slug") or code
            ev["_liga_label"] = (
                LEAGUE_NAMES.get(slug)
                or LEAGUE_NAMES.get(code)
                or ev.get("league", {}).get("name")
                or board_name
                or "International"
            )
        return evs
    except Exception:
        return ()
seen_ids = set()
all_evs = []
with ThreadPoolExecutor(max_workers=10) as ex:
    for board in ex.map(fetch_board, EXTRA_LEAGUES):
        for ev in board:
            nm = ev.get("name", "")
            if any(x in nm for x in ("U17", "U18", "U19", "U20", "U21", "U23", "Women")):
                continue
            if ev["id"] not in seen_ids:
                seen_ids.add(ev["id"])
                all_evs.append(ev)

live_raw = list(e for e in all_evs if e["status"]["type"]["state"] == "in")
other_raw = tuple(islice((e for e in all_evs if e["status"]["type"]["state"] != "in"), 15))
with ThreadPoolExecutor(max_workers=10) as ex:
    analyzed = list(ex.map(analyze, tuple(live_raw) + other_raw))

now_ts = time.time()
hist_store = st.session_state.setdefault("match_hist_v2", {})
for g in analyzed:
    if g.get("state") != "in":
        continue
    det_low = str(g.get("det", "")).lower()
    if any(x in det_low for x in ("half", "ht", "pause")):
        continue
    hz_key = f"{g['id']}_{'1H' if g['min'] <= 45 and '2h' not in det_low else '2H'}"
    mh = hist_store.setdefault(hz_key, [])
    mh.append({"t": now_ts, "b": g.get("basis", 0.0)})
    mh[:] = [x for x in mh if now_ts - x["t"] <= 1200]

    cur_w = [x for x in mh if now_ts - x["t"] <= 600]
    prev_w = [x for x in mh if 600 < now_ts - x["t"] <= 1200]

    if len(cur_w) >= 2 and (cur_w[-1]["t"] - cur_w[0]["t"]) >= 120:
        dt_min = max((cur_w[-1]["t"] - cur_w[0]["t"]) / 60.0, 2.0)
        cur_rate = max(cur_w[-1]["b"] - cur_w[0]["b"], 0.0) / dt_min
        mom_druck = min(int((cur_rate * 55 * g.get("faktor", 1.0)) + g.get("bonus", 0)), 100)
        g["druck"] = min(int(round(0.65 * mom_druck + 0.35 * g["druck"])), 100)

        if len(prev_w) >= 2 and (prev_w[-1]["t"] - prev_w[0]["t"]) >= 120:
            prev_dt = max((prev_w[-1]["t"] - prev_w[0]["t"]) / 60.0, 2.0)
            prev_rate = max(prev_w[-1]["b"] - prev_w[0]["b"], 0.0) / prev_dt
            prev_druck = min(int((prev_rate * 55 * g.get("faktor", 1.0)) + g.get("bonus", 0)), 100)
            g["trend"] = mom_druck - prev_druck
            g["trend_valid"] = True

by_all_id = {g["id"]: g for g in analyzed}
speech_queue = []

for row in st.session_state["alarm_log"]:
    if row.get("_locked"):
        continue
    gm = by_all_id.get(row.get("_eid"))
    if not gm and row.get("_eid"):
        try:
            r_ev = requests.get(
                f"{BASE_URL}/all/summary?event={row['_eid']}",
                timeout=5,
            ).json()
            comp_ev = next(iter(r_ev.get("header", {}).get("competitions", ())), {})
            st_ev = comp_ev.get("status", {}).get("type", {})
            cs_ev = tuple(comp_ev.get("competitors", ()))
            if cs_ev:
                gm = {
                    "heim": cs_ev[0].get("team", {}).get("displayName", ""),
                    "gast": cs_ev[-1].get("team", {}).get("displayName", ""),
                    "th": num(cs_ev[0].get("score", 0)),
                    "tg": num(cs_ev[-1].get("score", 0)),
                    "state": st_ev.get("state", ""),
                    "det": st_ev.get("shortDetail", ""),
                    "min": 90 if st_ev.get("state") == "post" else 0,
                }
        except Exception:
            pass
    if gm:
        akt_tore = gm["th"] + gm["tg"]
        is_hz1 = "1. HZ" in row.get("Tipp", "")
        hz1_vorbei = is_hz1 and (
            gm["min"] > 55 or gm["det"] in ("HT", "Halftime") or gm["state"] == "post"
        )
        if akt_tore > row.get("_tore", 0) and not hz1_vorbei:
            row["Ergebnis"] = f"✅ Treffer ({gm['th']}:{gm['tg']})"
            if is_hz1:
                row["_locked"] = True
            g_key = f"{row['_key']}_hit"
            if g_key not in st.session_state["goal_spoken"]:
                st.session_state["goal_spoken"].add(g_key)
                speech_queue.append(
                    f"Tooor! Treffer bei {gm['heim']} gegen {gm['gast']}! Neuer Stand {gm['th']} zu {gm['tg']}."
                )
                send_telegram(
                    f"<blockquote>🟩🟩🟩 <b>TOOOOR! TREFFER!</b> 🟩🟩🟩\n⚽ <b>{gm['heim']} {gm['th']}:{gm['tg']} {gm['gast']}</b> ({gm['det']})\n✅ Tipp <b>{row['Tipp']}</b> hat getroffen!</blockquote>"
                )
        else:
            if "Treffer" in row.get("Ergebnis", "") and not hz1_vorbei:
                row["Ergebnis"] = "⏳ Läuft..."
                speech_queue.append(
                    f"Tor aberkannt! Spielstand bei {gm['heim']} gegen {gm['gast']} wieder {gm['th']} zu {gm['tg']}."
                )
            if gm["state"] == "post" or hz1_vorbei:
                row["Ergebnis"] = f"❌ Daneben ({gm['th']}:{gm['tg']})"
                row["_locked"] = True
                l_key = f"{row['_key']}_loss"
                if l_key not in st.session_state["goal_spoken"]:
                    st.session_state["goal_spoken"].add(l_key)
                    send_telegram(
                        f"<blockquote>🟥🟥🟥 <b>KEIN TOR – VERLOREN</b> 🟥🟥🟥\n⚽ <b>{gm['heim']} {gm['th']}:{gm['tg']} {gm['gast']}</b> ({gm['det']})\n❌ Tipp <b>{row['Tipp']}</b> leider nicht gefallen.</blockquote>"
                    )
for g in analyzed:
    if "trend" not in g:
        g["trend"] = calc_trend(g["id"], g["druck"], g["state"])
        g["trend_valid"] = False
    g["quote"], g["markt"] = get_live_odds(
        g["heim"], g["gast"], g["min"], g["th"] + g["tg"], g["state"]
    )
    trend_ok = g.get("trend_valid", False) and (g["trend"] >= -3)

    zeit_ok = (
        (start_hz1 <= g["min"] <= stop_hz1)
        if g["min"] <= 45
        else (start_hz2 <= g["min"] <= stop_hz2)
    )
    g["zeit_ok"] = zeit_ok
    knapp_ok = (abs(g["th"] - g["tg"]) <= 1) if nur_knapp else True
    g["alarm"] = (
        (g["state"] == "in")
        and zeit_ok
        and knapp_ok
        and (g["druck"] >= min_druck)
        and trend_ok
        and (min_quote <= g["quote"] <= max_quote)
    )
    if g["alarm"]:
        hz_tag = "HT1" if "1. HZ" in str(g.get("markt", "")) else "FT"
        log_key = f"{g['id']}_{hz_tag}"
        if not any(item.get("_key") == log_key for item in st.session_state["alarm_log"]):
            de_now = datetime.now(ZoneInfo("Europe/Berlin"))
            st.session_state["alarm_log"].insert(
                0,
                {
                    "_key": log_key,
                    "_eid": g["id"],
                    "_tore": g["th"] + g["tg"],
                    "_locked": False,
                    "_archived": False,
                    "Datum": de_now.strftime("%Y-%m-%d"),
                    "Uhrzeit": de_now.strftime("%H:%M"),
                    "Profil": "Scharf" if scharf else "Standard",
                    "Liga": g["ln"],
                    "Spiel": f"{g['heim']} vs. {g['gast']}",
                    "Stand": f"{g['th']}:{g['tg']}",
                    "Min.": f"{g['min']}'",
                    "Druck": f"{g['druck']}/100",
                    "Trend": f"{g['trend']:+}%",
                    "Dominanz": g.get("dom_team", ""),
                    "Tipp": g["markt"],
                    "Quote": f"{g['quote']:.2f}",
                    "Ergebnis": "⏳ Läuft...",
                },
            )
            val_tg = check_alarm_value(g)
            send_telegram(
                f"<blockquote>🟨🟨🟨 <b>NEUER LIVE-ALARM</b> 🟨🟨🟨\n🏆 {g['ln']} • {g['min']}. Min.\n⚽ <b>{g['heim']} {g['th']}:{g['tg']} {g['gast']}</b>\n🔥 Druck: <b>{g['druck']}/100</b> | 📈 Trend: <b>{g['trend']:+}%</b>\n🎯 Tipp: <b>{g['markt']} Tore</b> | Quote: <b>{g['quote']:.2f}</b>{val_tg}</blockquote>"
            )
            st.session_state["sel_id"] = g["id"]

analyzed.sort(key=lambda x: x["druck"], reverse=True)
active_alarms = list(g for g in analyzed if g["alarm"])
st.info(
    f"📡 Scanner aktiv ({len(live_raw)} Live-Spiele) | Zeitfenster: {start_hz1}–{stop_hz1}' (1. HZ) & {start_hz2}–{stop_hz2}' (2. HZ) | 💰 Einsatz-Empfehlung: {einsatz_empf:.2f} €"
)

if active_alarms:
    new_spoken = []
    for a in active_alarms:
        a_hz = "HT1" if "1. HZ" in str(a.get("markt", "")) else "FT"
        a_key = f"{a['id']}_{a_hz}"
        cnt = st.session_state["spoken_keys"].get(a_key, 0)
        if cnt < 1:
            st.session_state["spoken_keys"][a_key] = 1
            q_say = str(f"{a['quote']:.2f}").replace(".", " Punkt ")
            new_spoken.append(
                f"{a['heim']} gegen {a['gast']}, {a['min']}. Minute, {a['markt']} Tore, Quote {q_say}"
            )
    if new_spoken:
        prefix = f"Achtung, {len(new_spoken)} neue Tor-Alarme! " if len(new_spoken) > 1 else "Achtung Tor-Alarm! "
        speech_queue.insert(0, prefix + " ... ".join(new_spoken))

    cols_cards = st.columns(3)
    for idx, a in enumerate(active_alarms):
        val_txt = check_alarm_value(a)
        with cols_cards[idx % 3]:
            html(
                f'[[div class="alarm-card"]][[div class="alarm-card-top"]][[span]]{a["ln"]}[[/span]][[span]]⏱️ {a["min"]}. Min.[[/span]][[/div]][[div class="alarm-card-match"]]{a["heim"]} {a["th"]}:{a["tg"]} {a["gast"]}[[/div]][[div class="alarm-card-tip"]]🎯 {a["markt"]} Tore • Quote {a["quote"]:.2f}{val_txt}[[/div]][[div class="alarm-card-meta"]][[span]]🔥 Druck: {a["druck"]} ({a["trend"]:+}%)[[/span]][[span]]💰 {einsatz_empf:.2f} €[[/span]][[/div]][[/div]]'
            )

if speech_queue:
    play_alarm(" ... ".join(speech_queue))
if not active_alarms:
    demos = (
        ("🧪 DEMO • Premier League", "74. Min.", "Arsenal 1:1 Man. United", "Über 2.5 Tore", "1.85", "82 (+14%)"),
        ("🧪 DEMO • Bundesliga", "33. Min.", "VfB Stuttgart 0:0 Bayern", "1. HZ Über 0.5", "1.72", "79 (+11%)"),
        ("🧪 DEMO • Serie A", "78. Min.", "Inter Mailand 2:1 AC Mailand", "Über 3.5 Tore", "1.95", "86 (+18%)"),
    )
    d_cols = st.columns(3)
    for idx, (d_lg, d_mn, d_sp, d_mk, d_qt, d_dr) in enumerate(demos):
        with d_cols[idx]:
            html(
                f'[[div class="alarm-card" style="opacity:0.75;border-style:dashed;"]][[div class="alarm-card-top"]][[span]]{d_lg}[[/span]][[span]]⏱️ {d_mn}[[/span]][[/div]][[div class="alarm-card-match"]]{d_sp}[[/div]][[div class="alarm-card-tip"]]🎯 {d_mk} • Quote {d_qt}[[/div]][[div class="alarm-card-meta"]][[span]]🔥 Druck: {d_dr}[[/span]][[span]]💰 {einsatz_empf:.2f} €[[/span]][[/div]][[/div]]'
            )
display_list = list(g for g in analyzed if g["state"] == "in") or analyzed

live_top5 = tuple(islice((g for g in analyzed if g["state"] == "in"), 5))
if live_top5:
    with st.expander("🔥 Top-5-Druck-Vorschau (Live-Spiele)", expanded=False):
        top_rows = list(
            {
                "Status": "🚨 Alarm" if x["alarm"] else "👀 Beobachten",
                "Liga": x["ln"],
                "Spiel": f"{x['heim']} vs. {x['gast']}",
                "Stand": f"{x['th']}:{x['tg']}",
                "Min.": f"{x['min']}'",
                "Druck": f"{x['druck']}/100",
                "Trend": f"{x['trend']:+} %",
                "Dominanz": x.get("dom_team", ""),
                "Tipp": x["markt"],
                "Quote": f"{x['quote']:.2f}",
            }
            for x in live_top5
        )
        st.dataframe(top_rows, use_container_width=True, hide_index=True)

if display_list:
    by_id = {g["id"]: g for g in display_list}
    ids = list(by_id.keys())
    if "sel_id" not in st.session_state or st.session_state["sel_id"] not in by_id:
        st.session_state["sel_id"] = next(iter(ids))
    sel_id = st.selectbox(
        "Spiel im Detail-Radar anzeigen:",
        ids,
        key="sel_id",
        format_func=lambda i: f"{'🚨' if by_id[i]['alarm'] else ('🔴' if by_id[i]['state']=='in' else '⚪')} [{by_id[i]['ln']}] {by_id[i]['heim']} {by_id[i]['th']}:{by_id[i]['tg']} {by_id[i]['gast']} ({by_id[i]['det']}) — Druck: {by_id[i]['druck']} ({by_id[i]['trend']:+}%)",
    )
    g = by_id[sel_id]
else:
    g = {
        "ln": "Premier League (Demo)",
        "det": "34'",
        "min": 34,
        "heim": "Arsenal",
        "gast": "Man. United",
        "th": 1,
        "tg": 1,
        "hb": 62,
        "gb": 38,
        "hs": 15,
        "gs": 7,
        "hc": 7,
        "gc": 2,
        "hst": 8,
        "gst": 3,
        "ha": 46,
        "ga": 22,
        "druck": 87,
        "trend": 18,
        "quote": 1.85,
        "markt": "1. HZ Über 2.5",
        "alarm": True,
        "zeit_ok": True,
        "state": "in",
        "dom_team": "🔥 Arsenal (68%)",
    }

stats = {
    "Ballbesitz (%)": (g["hb"], g["gb"]),
    "Torschüsse": (g["hs"], g["gs"]),
    "Ecken": (g["hc"], g["gc"]),
    "Schüsse aufs Tor": (g["hst"], g["gst"]),
    "Angriffe": (g["ha"], g["ga"]),
}
col1, col2 = st.columns(2)
with col1:
    html(
        f'[[div class="card"]][[div style="color:#b388ff;font-size:14px;"]]{g["ln"]} ({g["det"]}) | {g["min"]}. Min.[[/div]][[div style="display:flex;justify-content:space-around;align-items:center;margin-top:15px;"]][[h2]]{g["heim"]}[[/h2]][[h1 style="font-size:48px;"]]{g["th"]} : {g["tg"]}[[/h1]][[h2]]{g["gast"]}[[/h2]][[/div]][[/div]]'
    )
    st.subheader("📊 Druckbewertung")
    cg, ct = st.columns((1.2, 1))
    with cg:
        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=g["druck"],
                domain={"x": (0, 1), "y": (0, 1)},
                gauge={
                    "axis": {"range": (0, 100), "visible": False},
                    "bar": {"color": "#00e676"},
                    "bgcolor": "#2a214a",
                },
            )
        )
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            font={"color": "white"},
            height=180,
            margin=dict(l=10, r=10, t=10, b=10),
        )
        st.plotly_chart(fig, use_container_width=True)
        with ct:
            dom_txt = g.get("dom_team", "⚔️ Ausgeglichen")
            trend = g["trend"]
            if trend > 2:
                st_txt, st_col = "Steigend", "#00e676"
            elif trend < -2:
                st_txt, st_col = "Fallend", "#ff5252"
            else:
                st_txt, st_col = "Stabil", "#ffd54f"
            html(
                f"[[b]]📈 Drucktrend[[/b]][[h2 style='color:{st_col};margin:0;']]{st_txt}[[/h2]][[b]]{trend:+} %[[/b]] (letzte 10 Min.)[[br]][[br]][[b]]🎯 Dominanz:[[/b]][[div style='color:#ffd54f;font-size:16px;font-weight:bold;margin-top:4px;']]{dom_txt}[[/div]]"
            )

with col2:
    html(
        f'[[div class="card"]][[h3]]👥 Teamvergleich[[/h3]][[div style="display:flex;justify-content:space-between;background:linear-gradient(90deg,#8e1b1b 50%,#4a151b 50%);padding:8px 15px;border-radius:6px;font-weight:bold;margin-bottom:15px;"]][[span]]{g["heim"]}[[/span]][[span]]{g["gast"]}[[/span]][[/div]]'
    )
    for lbl, (vh, vg) in stats.items():
        ph = int((vh / max(vh + vg, 1)) * 100)
        html(
            f'[[div style="margin-bottom:12px;"]][[div style="display:flex;justify-content:space-between;font-size:14px;"]][[b]]{vh}[[/b]][[span style="color:#ccc;"]]{lbl}[[/span]][[b]]{vg}[[/b]][[/div]][[div style="display:flex;height:8px;background:#2a214a;border-radius:4px;overflow:hidden;"]][[div style="width:{ph}%;background:#ff1744;"]][[/div]][[div style="width:{100-ph}%;background:#536dfe;"]][[/div]][[/div]][[/div]]'
        )
    html("[[/div]]")

st.divider()
st.subheader("🔔 Intelligenter Alarm")
ac1, ac2 = st.columns((1.2, 1))
with ac1:
    if g["state"] == "pre":
        st.info("⏳ Spiel hat noch nicht begonnen – Live-Scan startet automatisch zum Anpfiff.")
    else:
        trend_check = g["trend"] >= -3
        html(
            '[[div class="alarm-box"]]✅ Alarm AKTIV![[/div]]'
            if g["alarm"]
            else "[[p]]⏳ Warte auf erfüllte Kriterien...[[/p]]"
        )
        st.write(
            f"{'✅' if g.get('zeit_ok', True) else '❌'} Zeitfenster ({start_hz1}–{stop_hz1}' / {start_hz2}–{stop_hz2}') | {'✅' if g['druck'] >= min_druck else '❌'} Druck ≥ {min_druck} | {'✅' if trend_check else '❌'} Trend + | {'✅' if (min_quote <= g['quote'] <= max_quote) else '❌'} Quote {min_quote:.2f}–{max_quote:.2f}"
        )
with ac2:
    if g["alarm"]:
        b_domain = ".".join(("https://www", "betano", "de"))
        b365_domain = ".".join(("https://www", "bet365", "de"))
        betano_url = f"{b_domain}/live/"
        bet365_url = f"{b365_domain}/#/IP/B1"
        html(
            f'[[div class="bet-box"]][[div style="color:#ffd54f;"]]Empfehlung:[[/div]][[h2 style="color:#ffd54f;margin:5px 0;"]]{g.get("markt", "Über 0.5")} Tore[[/h2]][[b]]Quote: {g["quote"]:.2f} 📈 | 💰 Einsatz: {einsatz_empf:.2f} €[[/b]][[br]][[br]][[a href="{betano_url}" target="_blank" style="display:inline-block;background:#ff5722;color:#fff;padding:8px 14px;border-radius:6px;text-decoration:none;font-weight:bold;margin-right:8px;"]]🟠 Betano öffnen[[/a]][[a href="{bet365_url}" target="_blank" style="display:inline-block;background:#007b5e;color:#ffd54f;padding:8px 14px;border-radius:6px;text-decoration:none;font-weight:bold;"]]🟢 Bet365 öffnen[[/a]][[/div]]'
        )

sync_completed_alarms(st.session_state["alarm_log"])
st.divider()

if st.session_state["alarm_log"]:
    treffer_cnt = sum(1 for r in st.session_state["alarm_log"] if "Treffer" in str(r.get("Ergebnis", "")))
    daneben_cnt = sum(1 for r in st.session_state["alarm_log"] if "Daneben" in str(r.get("Ergebnis", "")))
    fertig_cnt = treffer_cnt + daneben_cnt
    quote_pct = (treffer_cnt / fertig_cnt * 100.0) if fertig_cnt > 0 else 0.0
    net_units = 0.0
    for r in st.session_state["alarm_log"]:
        res_str = str(r.get("Ergebnis", ""))
        if "Treffer" in res_str:
            try:
                net_units += float(str(r.get("Quote", 1.0)).replace(",", ".")) - 1.0
            except Exception:
                pass
        elif "Daneben" in res_str:
            net_units -= 1.0

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("✅ Treffer", f"{treffer_cnt} / {fertig_cnt}")
    m2.metric("📊 Trefferquote", f"{quote_pct:.1f} %")
    m3.metric("❌ Fehlschläge", f"{daneben_cnt}")
    m4.metric("💰 Bilanz (1 Einh.)", f"{net_units:+.2f} E")

l1, l2, l3 = st.columns((3, 1, 1))
with l1:
    st.subheader(f"📋 Alarm-Logbuch ({len(st.session_state['alarm_log'])})")

if st.session_state["alarm_log"]:
    clean_rows = list(
        {k: v for k, v in r.items() if not str(k).startswith("_")}
        for r in st.session_state["alarm_log"]
    )
    st.dataframe(clean_rows, use_container_width=True, hide_index=True)
    heute_str = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d")
    cols = (
        "Datum", "Uhrzeit", "Profil", "Liga", "Spiel", "Stand",
        "Min.", "Druck", "Trend", "Dominanz", "Tipp", "Quote", "Ergebnis"
    )
    csv_lines = [";".join(cols)]
    for r in clean_rows:
        csv_lines.append(";".join(str(r.get(c, "")) for c in cols))
    csv_data = "\ufeff" + "\n".join(csv_lines)
    with l2:
        st.download_button(
            "📥 CSV laden", csv_data, f"alarme_{heute_str}.csv", "text/csv"
        )
    with l3:
        if st.button("🗑️ Logbuch leeren"):
            st.session_state["alarm_log"] = []
            st.rerun()
else:
    st.caption(
        "Noch keine Alarme ausgelöst – sobald ein Spiel die Kriterien erfüllt, erscheint es hier automatisch."
    )
