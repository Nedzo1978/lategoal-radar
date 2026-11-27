from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import io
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

st.set_page_config(page_title="MultiSport Radar 3-in-1", layout="wide")
st_autorefresh(interval=60000, key="datarefresh")
if "history" not in st.session_state:
    st.session_state["history"] = {}
if "alarm_log" not in st.session_state:
    st.session_state["alarm_log"] = []
if "spoken_keys" not in st.session_state:
    st.session_state["spoken_keys"] = {}
if "goal_spoken" not in st.session_state:
    st.session_state["goal_spoken"] = set()

TG_TOKEN = "DEIN_TELEGRAM_BOT_TOKEN"
TG_CHAT_ID = "DEINE_CHAT_ID"


def send_telegram(msg):
    if TG_TOKEN and TG_TOKEN != "DEIN_TELEGRAM_BOT_TOKEN" and TG_CHAT_ID:
        try:
            u = f"https://telegram.org{TG_TOKEN}/sendMessage"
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


def play_alarm(txt="Achtung Alarm! Ein Spiel hat alle Kriterien erreicht."):
    try:
        tts = gTTS(text=txt, lang="de")
        mp3_buf = io.BytesIO()
        tts.write_to_fp(mp3_buf)
        st.audio(mp3_buf.getvalue(), format="audio/mp3", autoplay=True)
    except Exception:
        st.audio(make_beep_wav(), format="audio/wav", autoplay=True)


html("""[[style]]
.stApp { background-color: #0b0719; color: #fff; }
[data-testid="stExpander"] label, [data-testid="stExpander"] summary, [data-testid="stExpander"] summary p { color: #ffffff !important; }
[data-testid="stMetricValue"], [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] p { color: #ffffff !important; }
div[role="radiogroup"] label p { color: #ffffff !important; font-size: 18px !important; font-weight: bold !important; }
.stButton > button, .stDownloadButton > button { background-color: #2a1b54 !important; color: #ffffff !important; border: 1px solid #7c4dff !important; }
.card { background-color: #161032; border: 1px solid #4c2a85; border-radius: 12px; padding: 20px; margin-bottom: 15px; }
.alarm-box { background-color: #0d3b26; border: 2px solid #00e676; border-radius: 10px; padding: 15px; text-align: center; color: #00e676; font-size: 20px; font-weight: bold; }
.bet-box { background-color: #2b2310; border: 2px solid #ffd54f; border-radius: 10px; padding: 15px; text-align: center; }
[[/style]]""")

ESPN_ROOT = (
    ".".join(("https://site", "api", "espn", "com")) + "/apis/site/v2/sports"
)


def num(v):
    try:
        return int(float(str(v).replace("%", "").strip().split("/")[0]))
    except Exception:
        return 0


def calc_trend(eid, d, state):
    now = time.time()
    h = st.session_state["history"].setdefault(eid, [])
    h.append((now, d))
    h[:] = [(t, val) for (t, val) in h if now - t <= 900]
    old = [val for (t, val) in h if now - t >= 480]
    if state == "in" and old:
        return d - next(iter(old))
    return max((d - 60) // 2, 4) if d >= 60 else -4
c1, c2 = st.columns((3, 1))
with c1:
    html("# 🏆 MultiSport Radar [[span style='color:#b388ff']]3-in-1[[/span]]")
with c2:
    html("[[br]]")
    if st.button("🔊 Alarm & Sprache testen"):
        play_alarm("Multi-Sport Radar aktiv! Sprachausgabe ist bereit.")

sport = st.radio(
    "Sportart wählen:",
    ["⚽ Fußball", "🏒 Eishockey", "🏀 Basketball"],
    horizontal=True,
    label_visibility="collapsed",
)

if sport == "⚽ Fußball":
    SPORT_PATH = f"{ESPN_ROOT}/soccer"
    LEAGUES = (
        "ger.1",
        "ger.2",
        "ger.3",
        "aut.1",
        "sui.1",
        "eng.1",
        "eng.2",
        "ita.1",
        "ita.2",
        "esp.1",
        "esp.2",
        "fra.1",
        "tur.1",
        "ned.1",
        "ned.2",
        "bel.1",
        "cze.1",
        "rou.1",
        "ksa.1",
        "isr.1",
        "ukr.1",
        "aus.1",
        "jpn.1",
        "chn.1",
        "bra.1",
        "arg.1",
        "uefa.champions",
        "uefa.europa",
        "uefa.europa.conf",
    )
    LEAGUE_NAMES = {
        "ger.1": "🇩🇪 Bundesliga",
        "ger.2": "🇩🇪 2. Bundesliga",
        "ger.3": "🇩🇪 3. Liga",
        "aut.1": "🇦🇹 Österreich Bundesliga",
        "sui.1": "🇨🇭 Schweiz Super League",
        "eng.1": "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier League",
        "eng.2": "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Championship",
        "ita.1": "🇮🇹 Serie A",
        "ita.2": "🇮🇹 Serie B",
        "esp.1": "🇪🇸 LaLiga",
        "esp.2": "🇪🇸 LaLiga 2",
        "fra.1": "🇫🇷 Ligue 1",
        "tur.1": "🇹🇷 Süper Lig",
        "ned.1": "🇳🇱 Eredivisie",
        "ned.2": "🇳🇱 Eerste Divisie",
        "bel.1": "🇧🇪 Jupiler Pro League",
        "cze.1": "🇨🇿 Tschechien 1. Liga",
        "rou.1": "🇷🇴 Rumänien SuperLiga",
        "ksa.1": "🇸🇦 Saudi Pro League",
        "isr.1": "🇮🇱 Israel Premier League",
        "ukr.1": "🇺🇦 Ukraine Premier Liga",
        "aus.1": "🇦🇺 Australien A-League",
        "jpn.1": "🇯🇵 Japan J1 League",
        "chn.1": "🇨🇳 China Super League",
        "bra.1": "🇧🇷 Brasilien Série A",
        "arg.1": "🇦🇷 Argentinien Liga Prof.",
        "uefa.champions": "🇪🇺 Champions League",
        "uefa.europa": "🇪🇺 Europa League",
        "uefa.europa.conf": "🇪🇺 Conference League",
    }
elif sport == "🏒 Eishockey":
    SPORT_PATH = f"{ESPN_ROOT}/hockey"
    LEAGUES = ("nhl",)
    LEAGUE_NAMES = {"nhl": "🇺🇸🇨🇦 NHL"}
else:
    SPORT_PATH = f"{ESPN_ROOT}/basketball"
    LEAGUES = ("nba", "mens-college-basketball")
    LEAGUE_NAMES = {
        "nba": "🇺🇸 NBA",
        "mens-college-basketball": "🇺🇸 NCAA College",
    }

with st.expander("⚙️ Alarm-Kriterien anpassen", expanded=False):
    sc1, sc2 = st.columns(2)
    min_druck = sc1.slider(
        "Mindest-Druck / Tempo-Wert:",
        50,
        95,
        68 if sport != "🏀 Basketball" else 72,
    )
    min_quote = sc2.slider("Mindest-Quote:", 1.10, 2.50, 1.50, step=0.05)
    if sport == "⚽ Fußball":
        sc3, sc4 = st.columns(2)
        start_w1 = sc3.slider("Start 1. HZ (ab Minute):", 1, 40, 20)
        stop_w1 = sc4.slider("Stopp 1. HZ (max. Minute):", 30, 45, 38)
        sc5, sc6 = st.columns(2)
        start_w2 = sc5.slider("Start 2. HZ (ab Minute):", 46, 80, 60)
        stop_w2 = sc6.slider("Stopp 2. HZ (max. Minute):", 75, 90, 82)
        nur_knapp = st.checkbox(
            "Nur knappe Spielstände (max. 1 Tor Unterschied)", value=True
        )
    elif sport == "🏒 Eishockey":
        sc3, sc4 = st.columns(2)
        start_w1 = sc3.slider("Start Scan (ab Spielminute):", 1, 50, 45)
        stop_w1 = sc4.slider("Stopp Scan (max. Spielminute):", 50, 60, 57)
        start_w2, stop_w2 = start_w1, stop_w1
        nur_knapp = st.checkbox(
            "Nur knappe Spielstände (max. 1 Tor Unterschied)", value=True
        )
    else:
        sc3, sc4 = st.columns(2)
        start_w1 = sc3.slider("Start Scan (ab Spielminute):", 10, 40, 28)
        stop_w1 = sc4.slider("Stopp Scan (max. Spielminute):", 35, 47, 44)
        start_w2, stop_w2 = start_w1, stop_w1
        nur_knapp = st.checkbox(
            "Nur knappe Spielstände (max. 12 Punkte Unterschied)", value=True
        )
def get_stats(code, eid):
    try:
        teams = (
            requests.get(f"{SPORT_PATH}/{code}/summary?event={eid}", timeout=6)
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
    ch, ca = next(iter(comp["competitors"])), list(comp["competitors"])[-1]
    ln, lc = ev.get("_liga_label", sport), ev.get("_liga_code", LEAGUES[0])
    det, state = (
        ev["status"]["type"]["shortDetail"],
        ev["status"]["type"]["state"],
    )
    period = num(ev["status"].get("period", 1))
    clk_str = ev["status"].get("displayClock", "0:00").replace("'", "")
    clk_min = num(clk_str.split(":")[0])
    heim, gast = ch["team"]["displayName"], ca["team"]["displayName"]
    th, tg = num(ch.get("score", 0)), num(ca.get("score", 0))
    sh, sa = get_stats(lc, ev["id"])
    diff = abs(th - tg)

    if sport == "⚽ Fußball":
        minute = (
            90
            if state == "post"
            else (45 if det == "HT" else max(clk_min, 1))
        )
        hb, gb = (
            num(sh.get("possessionPct", 50)),
            num(sa.get("possessionPct", 50)),
        )
        hs, gs = num(sh.get("totalShots", 0)), num(sa.get("totalShots", 0))
        hc, gc = num(sh.get("wonCorners", 0)), num(sa.get("wonCorners", 0))
        hst, gst = (
            num(sh.get("shotsOnTarget", 0)),
            num(sa.get("shotsOnTarget", 0)),
        )
        ha, ga = (
            num(sh.get("totalPasses", 0)) // 10,
            num(sa.get("totalPasses", 0)) // 10,
        )
        basis = (
            ((hst + gst) * 5.5)
            + (max((hs + gs) - (hst + gst), 0) * 1.5)
            + ((hc + gc) * 2.5)
        )
        faktor = (
            1.15
            if diff == 0
            else (1.10 if diff == 1 else (0.75 if diff >= 3 else 1.0))
        )
        druck = min(
            int(
                ((basis / max(minute, 6)) * 55 * faktor)
                + (8 if max(hb, gb) >= 65 else 0)
            ),
            100,
        )
        h_pwr = (hst * 5.5) + (max(hs - hst, 0) * 1.5) + (hc * 2.5) + (hb * 0.2)
        g_pwr = (gst * 5.5) + (max(gs - gst, 0) * 1.5) + (gc * 2.5) + (gb * 0.2)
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
        stat_rows = {
            "Ballbesitz (%)": (hb, gb),
            "Torschüsse": (hs, gs),
            "Ecken": (hc, gc),
            "Schüsse aufs Tor": (hst, gst),
            "Angriffe": (ha, ga),
        }
        if state != "in":
            quote, markt = 0.0, ""
        elif minute <= 43:
            prob = 1 - ((1 - (0.036 + min(th + tg, 4) * 0.002)) ** max(48 - minute, 3))
            quote, markt = (
                max(1.25, min(round(1 / max(prob * 1.06, 0.25), 2), 4.50)),
                f"1. HZ Über {th+tg+0.5} Tore",
            )
        else:
            prob = 1 - (
                (
                    1
                    - (
                        0.032
                        + (0.008 if minute >= 70 else 0.0)
                        + min(th + tg, 6) * 0.002
                    )
                )
                ** max(95 - minute, 4)
            )
            quote, markt = (
                max(1.12, min(round(1 / max(prob * 1.06, 0.25), 2), 4.50)),
                f"Über {th+tg+0.5} Tore",
            )

    elif sport == "🏒 Eishockey":
        minute = (
            60
            if state == "post"
            else min(max(((period - 1) * 20) + (20 - clk_min), 1), 60)
        )
        hs, gs = num(sh.get("shotsOnGoal", 0)), num(sa.get("shotsOnGoal", 0))
        hh, gh = num(sh.get("hits", 0)), num(sa.get("hits", 0))
        hf, gf = num(sh.get("faceoffsWon", 0)), num(sa.get("faceoffsWon", 0))
        hp, gp = num(sh.get("powerPlayOpportunities", 0)), num(
            sa.get("powerPlayOpportunities", 0)
        )
        basis = ((hs + gs) * 3.8) + ((hp + gp) * 5.0) + ((hh + gh) * 0.6)
        faktor = 1.18 if diff == 1 else (1.10 if diff == 0 else 0.85)
        druck = min(int(((basis / max(minute, 4)) * 38 * faktor)), 100)
        h_pwr = (hs * 3.8) + (hp * 5.0) + (hf * 0.5)
        g_pwr = (gs * 3.8) + (gp * 5.0) + (gf * 0.5)
        h_dom = int((h_pwr / max(h_pwr + g_pwr, 1)) * 100)
        dom_team = (
            f"🔥 {heim} ({h_dom}%)"
            if h_dom >= 58
            else (
                f"🔥 {gast} ({100-h_dom}%)"
                if h_dom <= 42
                else f"⚔️ Ausgeglichen ({h_dom}% : {100-h_dom}%)"
            )
        )
        stat_rows = {
            "Torschüsse aufs Tor": (hs, gs),
            "Powerplays": (hp, gp),
            "Bullys gewonnen": (hf, gf),
            "Checks (Hits)": (hh, gh),
        }
        rest = max(60 - minute, 2)
        prob = 1 - ((1 - 0.055) ** rest)
        quote = (
            max(1.20, min(round(1 / max(prob * 1.06, 0.25), 2), 4.20))
            if state == "in"
            else 0.0
        )
        markt = f"Über {th+tg+0.5} Tore" if state == "in" else ""

    else:
        q_len = 12 if lc == "nba" else 20
        tot_len = q_len * 4
        minute = (
            tot_len
            if state == "post"
            else min(
                max(((period - 1) * q_len) + (q_len - clk_min), 1), tot_len
            )
        )
        hf, gf = num(sh.get("fieldGoalsAttempted", 0)), num(
            sa.get("fieldGoalsAttempted", 0)
        )
        h3, g3 = num(sh.get("threePointFieldGoalsAttempted", 0)), num(
            sa.get("threePointFieldGoalsAttempted", 0)
        )
        hft, gft = num(sh.get("freeThrowsAttempted", 0)), num(
            sa.get("freeThrowsAttempted", 0)
        )
        hr, gr = num(sh.get("totalRebounds", 0)), num(sa.get("totalRebounds", 0))
        pace = ((th + tg) + ((hf + gf) * 0.5) + ((hft + gft) * 0.3)) / max(
            minute, 4
        )
        ziel_pace = 7.4 if lc == "nba" else 5.2
        druck = min(
            int((pace / ziel_pace) * 75 + (8 if diff <= 10 else 0)), 100
        )
        h_dom = int((th / max(th + tg, 1)) * 100)
        dom_team = (
            f"🔥 {heim} ({h_dom}%)"
            if h_dom >= 56
            else (
                f"🔥 {gast} ({100-h_dom}%)"
                if h_dom <= 44
                else f"⚡ High-Pace ({h_dom}% : {100-h_dom}%)"
            )
        )
        stat_rows = {
            "Punkte": (th, tg),
            "Wurfversuche (FG)": (hf, gf),
            "3er-Versuche": (h3, g3),
            "Freiwürfe": (hft, gft),
            "Rebounds": (hr, gr),
        }
        rest = max(tot_len - minute, 2)
        proj = int(
            (th + tg) + (((th + tg) / max(minute, 4)) * rest * 1.03)
        )
        quote = 1.85 if state == "in" else 0.0
        markt = f"Über {proj - 0.5} Punkte" if state == "in" else ""

    return {
        "id": ev["id"],
        "sport": sport,
        "ln": ln,
        "state": state,
        "det": det,
        "min": minute,
        "heim": heim,
        "gast": gast,
        "th": th,
        "tg": tg,
        "druck": druck,
        "dom_team": dom_team,
        "stat_rows": stat_rows,
        "quote": quote,
        "markt": markt,
        "diff": diff,
    }


def fetch_board(code):
    try:
        data = requests.get(f"{SPORT_PATH}/{code}/scoreboard", timeout=6).json()
        evs = data.get("events", ())
        for ev in evs:
            ev["_liga_label"] = LEAGUE_NAMES.get(code, sport)
            ev["_liga_code"] = code
        return evs
    except Exception:
        return ()


seen_ids = set()
all_evs = []
with ThreadPoolExecutor(max_workers=10) as ex:
    for board in ex.map(fetch_board, LEAGUES):
        for ev in board:
            nm = ev.get("name", "")
            if any(
                x in nm
                for x in ("U17", "U18", "U19", "U20", "U21", "U23", "Women")
            ):
                continue
            if ev["id"] not in seen_ids:
                seen_ids.add(ev["id"])
                all_evs.append(ev)

live_raw = [e for e in all_evs if e["status"]["type"]["state"] == "in"]
other_raw = [e for e in all_evs if e["status"]["type"]["state"] != "in"][:15]
with ThreadPoolExecutor(max_workers=10) as ex:
    analyzed = list(ex.map(analyze, live_raw + other_raw))
by_all_id = {g["id"]: g for g in analyzed}
speech_queue = []

for row in st.session_state["alarm_log"]:
    gm = by_all_id.get(row.get("_eid"))
    if gm and gm.get("sport") == sport:
        akt_ges = gm["th"] + gm["tg"]
        tipp = row.get("Tipp", "")
        if "Punkte" in tipp:
            ziel = float(tipp.replace("Über ", "").replace(" Punkte", ""))
            if akt_ges > ziel:
                row["Ergebnis"] = f"✅ Treffer ({gm['th']}:{gm['tg']})"
            elif gm["state"] == "post":
                row["Ergebnis"] = f"❌ Daneben ({gm['th']}:{gm['tg']})"
        else:
            is_hz1 = "1. HZ" in tipp
            if akt_ges > row.get("_tore", 0):
                if not is_hz1 or gm["min"] <= 45 or gm["det"] == "HT":
                    row["Ergebnis"] = f"✅ Treffer ({gm['th']}:{gm['tg']})"
                    g_key = f"{row['_key']}_hit"
                    if g_key not in st.session_state["goal_spoken"]:
                        st.session_state["goal_spoken"].add(g_key)
                        speech_queue.append(
                            f"Tooor! Treffer bei {gm['heim']} gegen {gm['gast']}! Neuer Stand {gm['th']} zu {gm['tg']}."
                        )
                        send_telegram(
                            f"🎉 <b>TREFFER!</b>\n<b>{gm['heim']} {gm['th']}:{gm['tg']} {gm['gast']}</b>\nTipp <b>{tipp}</b> hat getroffen!"
                        )
            elif gm["state"] == "post" or (
                is_hz1 and (gm["min"] > 45 or gm["det"] == "HT")
            ):
                if "Treffer" not in row.get("Ergebnis", ""):
                    row["Ergebnis"] = f"❌ Daneben ({gm['th']}:{gm['tg']})"

for g in analyzed:
    g["trend"] = calc_trend(g["id"], g["druck"], g["state"])
    trend_ok = g["trend"] >= -3
    if sport == "⚽ Fußball":
        zeit_ok = (
            (start_w1 <= g["min"] <= stop_w1)
            if g["min"] <= 45
            else (start_w2 <= g["min"] <= stop_w2)
        )
        knapp_ok = (g["diff"] <= 1) if nur_knapp else True
    elif sport == "🏒 Eishockey":
        zeit_ok = start_w1 <= g["min"] <= stop_w1
        knapp_ok = (g["diff"] <= 1) if nur_knapp else True
    else:
        zeit_ok = start_w1 <= g["min"] <= stop_w1
        knapp_ok = (g["diff"] <= 12) if nur_knapp else True

    g["zeit_ok"] = zeit_ok
    g["alarm"] = (
        (g["state"] == "in")
        and zeit_ok
        and knapp_ok
        and (g["druck"] >= min_druck)
        and trend_ok
        and (g["quote"] >= min_quote)
    )
    if g["alarm"]:
        log_key = f"{g['id']}_{g['th']}_{g['tg']}_{g['markt']}"
        if not any(
            item.get("_key") == log_key
            for item in st.session_state["alarm_log"]
        ):
            de_zeit = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%H:%M")
            st.session_state["alarm_log"].insert(
                0,
                {
                    "_key": log_key,
                    "_eid": g["id"],
                    "_tore": g["th"] + g["tg"],
                    "Uhrzeit": de_zeit,
                    "Liga": g["ln"],
                    "Spiel": f"{g['heim']} vs. {g['gast']}",
                    "Stand": f"{g['th']}:{g['tg']}",
                    "Min.": f"{g['min']}'",
                    "Druck": f"{g['druck']}/100",
                    "Dominanz": g.get("dom_team", ""),
                    "Tipp": g["markt"],
                    "Quote": f"{g['quote']:.2f}",
                    "Ergebnis": "⏳ Läuft...",
                },
            )
            send_telegram(
                f"🚨 <b>{sport} ALARM</b>\n<b>{g['heim']} {g['th']}:{g['tg']} {g['gast']}</b> ({g['min']}. Min.)\n📊 Wert: <b>{g['druck']}/100</b> | 🎯 <b>{g['markt']}</b> (Quote: {g['quote']:.2f})"
            )

analyzed.sort(key=lambda x: x["druck"], reverse=True)
active_alarms = [g for g in analyzed if g["alarm"]]

if active_alarms:
    top = next(iter(active_alarms))
    top_key = f"{top['id']}_{top['th']}_{top['tg']}_{top['markt']}"
    cnt = st.session_state["spoken_keys"].get(top_key, 0)
    if cnt < 2:
        st.session_state["spoken_keys"][top_key] = cnt + 1
        quote_ansage = str(f"{top['quote']:.2f}").replace(".", " Punkt ")
        speech_queue.insert(
            0,
            f"Achtung {sport.split()[-1]} Alarm! {top['heim']} gegen {top['gast']}, {top['min']}. Minute, Wert {top['druck']}, {top['markt']}, Quote {quote_ansage}.",
        )
    for a in active_alarms:
        html(
            f'[[div class="alarm-box" style="margin-bottom:10px;"]]🚨 LIVE-ALARM: {a["heim"]} {a["th"]}:{a["tg"]} {a["gast"]} ({a["min"]}. Min.) | Wert: {a["druck"]}/100 ({a["dom_team"]}) | Tipp: {a["markt"]} (Quote: {a["quote"]:.2f})[[/div]]'
        )
else:
    st.info(
        f"📡 {sport}-Scanner aktiv ({len(live_raw)} Live-Spiele) | Zeitfenster: {start_w1}–{stop_w1}'"
        + (f" & {start_w2}–{stop_w2}'" if sport == "⚽ Fußball" else "")
    )

if speech_queue:
    play_alarm(" ".join(speech_queue))
display_list = [g for g in analyzed if g["state"] == "in"] or analyzed

live_top5 = [g for g in analyzed if g["state"] == "in"][:5]
if live_top5:
    with st.expander(
        f"🔥 Top-5-Vorschau ({sport} Live-Spiele)", expanded=False
    ):
        top_rows = [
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
        ]
        st.dataframe(top_rows, use_container_width=True, hide_index=True)

if display_list:
    by_id = {g["id"]: g for g in display_list}
    ids = list(by_id.keys())
    if (
        "sel_id" not in st.session_state
        or st.session_state["sel_id"] not in by_id
    ):
        st.session_state["sel_id"] = next(iter(ids))
    sel_id = st.selectbox(
        "Spiel im Detail-Radar anzeigen:",
        ids,
        index=ids.index(st.session_state["sel_id"]),
        format_func=lambda i: f"{'🚨' if by_id[i]['alarm'] else ('🔴' if by_id[i]['state']=='in' else '⚪')} [{by_id[i]['ln']}] {by_id[i]['heim']} {by_id[i]['th']}:{by_id[i]['tg']} {by_id[i]['gast']} ({by_id[i]['det']}) — Wert: {by_id[i]['druck']} ({by_id[i]['trend']:+}%)",
    )
    st.session_state["sel_id"] = sel_id
    g = by_id[sel_id]
else:
    g = {
        "ln": f"{sport} (Demo)",
        "det": "Live",
        "min": 34,
        "heim": "Heimteam",
        "gast": "Gastteam",
        "th": 1,
        "tg": 1,
        "stat_rows": {"Torschüsse": (14, 8), "Chancen": (7, 3)},
        "druck": 84,
        "trend": 12,
        "quote": 1.75,
        "markt": "Über 2.5 Tore",
        "alarm": True,
        "zeit_ok": True,
        "state": "in",
        "dom_team": "🔥 Heimteam (65%)",
    }

col1, col2 = st.columns(2)
with col1:
    html(
        f'[[div class="card"]][[div style="color:#b388ff;font-size:14px;"]]{g["ln"]} ({g["det"]}) | {g["min"]}. Min.[[/div]][[div style="display:flex;justify-content:space-around;align-items:center;margin-top:15px;"]][[h2]]{g["heim"]}[[/h2]][[h1 style="font-size:48px;"]]{g["th"]} : {g["tg"]}[[/h1]][[h2]]{g["gast"]}[[/h2]][[/div]][[/div]]'
    )
    st.subheader("📊 Druck- & Tempo-Bewertung")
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
        is_up = g["trend"] >= -3
        st_txt = (
            "Steigend"
            if g["trend"] > 0
            else ("Stabil" if is_up else "Fallend")
        )
        st_col = "#00e676" if is_up else "#ff5252"
        html(
            f"[[b]]📈 Trend[[/b]][[h2 style='color:{st_col};margin:0;']]{st_txt}[[/h2]][[b]]{g['trend']:+} %[[/b]] (letzte 10 Min.)[[br]][[br]][[b]]🎯 Dominanz:[[/b]][[div style='color:#ffd54f;font-size:16px;font-weight:bold;margin-top:4px;']]{dom_txt}[[/div]]"
        )

with col2:
    html(
        f'[[div class="card"]][[h3]]👥 Teamvergleich[[/h3]][[div style="display:flex;justify-content:space-between;background:linear-gradient(90deg,#8e1b1b 50%,#4a151b 50%);padding:8px 15px;border-radius:6px;font-weight:bold;margin-bottom:15px;"]][[span]]{g["heim"]}[[/span]][[span]]{g["gast"]}[[/span]][[/div]]'
    )
    for lbl, (vh, vg) in g["stat_rows"].items():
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
        st.info(
            "⏳ Spiel hat noch nicht begonnen – Live-Scan startet automatisch zum Anpfiff."
        )
    else:
        trend_check = g["trend"] >= -3
        html(
            '[[div class="alarm-box"]]✅ Alarm AKTIV![[/div]]'
            if g["alarm"]
            else "[[p]]⏳ Warte auf erfüllte Kriterien...[[/p]]"
        )
        st.write(
            f"{'✅' if g.get('zeit_ok', True) else '❌'} Zeitfenster | {'✅' if g['druck'] >= min_druck else '❌'} Wert ≥ {min_druck} | {'✅' if trend_check else '❌'} Trend | {'✅' if g['quote'] >= min_quote else '❌'} Quote ≥ {min_quote:.2f}"
        )
with ac2:
    if g["alarm"]:
        b_domain = ".".join(("https://www", "betano", "de"))
        b365_domain = ".".join(("https://www", "bet365", "de"))
        betano_url = f"{b_domain}/live/"
        bet365_url = f"{b365_domain}/#/IP/B1"
        suchwort = max(g["heim"].split(), key=len)
        html(
            f'[[div class="bet-box"]][[div style="color:#ffd54f;"]]Empfehlung:[[/div]][[h2 style="color:#ffd54f;margin:5px 0;"]]{g.get("markt", "")}[[/h2]][[b]]Quote: {g["quote"]:.2f} 📈[[/b]][[br]][[br]][[a href="{betano_url}" target="_blank" style="display:inline-block;background:#ff5722;color:#fff;padding:8px 14px;border-radius:6px;text-decoration:none;font-weight:bold;margin-right:8px;"]]🟠 Betano öffnen[[/a]][[a href="{bet365_url}" target="_blank" style="display:inline-block;background:#007b5e;color:#ffd54f;padding:8px 14px;border-radius:6px;text-decoration:none;font-weight:bold;"]]🟢 Bet365 öffnen[[/a]][[/div]]'
        )
        st.caption(
            "🔍 Suchbegriff für Bet365 / Betano (1-Klick kopieren):"
        )
        st.code(suchwort, language=None)

st.divider()
l1, l2, l3 = st.columns((3, 1, 1))
with l1:
    st.subheader(f"📋 Alarm-Logbuch ({len(st.session_state['alarm_log'])})")

if st.session_state["alarm_log"]:
    clean_rows = [
        {k: v for k, v in row.items() if not k.startswith("_")}
        for row in st.session_state["alarm_log"]
    ]
    header = ";".join(next(iter(clean_rows)).keys())
    lines = [";".join(str(v) for v in r.values()) for r in clean_rows]
    csv_data = ("\ufeff" + header + "\n" + "\n".join(lines)).encode("utf-8")

    with l2:
        st.download_button(
            "📥 CSV laden",
            data=csv_data,
            file_name=f"multisport_alarme_{datetime.now().strftime('%Y-%m-%d')}.csv",
            mime="text/csv",
        )
    with l3:
        if st.button("🗑️ Leeren"):
            st.session_state["alarm_log"] = []
            st.session_state["spoken_keys"] = {}
            st.session_state["goal_spoken"] = set()
            st.rerun()

    hits = [r for r in clean_rows if "Treffer" in r.get("Ergebnis", "")]
    misses = [r for r in clean_rows if "Daneben" in r.get("Ergebnis", "")]
    done = len(hits) + len(misses)
    win_rate = (len(hits) / done * 100) if done > 0 else 0.0
    avg_q = (
        (sum(float(r["Quote"]) for r in hits) / len(hits)) if hits else 0.0
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("🎯 Abgeschlossen", f"{done} / {len(clean_rows)}")
    m2.metric("✅ Treffer", f"{len(hits)}")
    m3.metric("📊 Trefferquote", f"{win_rate:.1f} %")
    m4.metric("📈 Ø Treffer-Quote", f"{avg_q:.2f}")

    st.dataframe(clean_rows, use_container_width=True, hide_index=True)
else:
    st.caption(
        "Noch keine Alarme in dieser Sitzung ausgelöst – sobald ein Spiel alle Kriterien erfüllt, erscheint es hier automatisch."
    )
