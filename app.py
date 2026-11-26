from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import io
import math
import struct
import time
from urllib.parse import quote_plus
import wave
from gtts import gTTS
import plotly.graph_objects as go
import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="LateGoal Radar 2.0", layout="wide")
st_autorefresh(interval=60000, key="datarefresh")
if "history" not in st.session_state:
    st.session_state["history"] = {}
if "alarm_log" not in st.session_state:
    st.session_state["alarm_log"] = []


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


html("""[[style]]
.stApp { background-color: #0b0719; color: #fff; }
.stButton > button, .stDownloadButton > button { background-color: #2a1b54 !important; color: #ffffff !important; border: 1px solid #7c4dff !important; }
.card { background-color: #161032; border: 1px solid #4c2a85; border-radius: 12px; padding: 20px; margin-bottom: 15px; }
.alarm-box { background-color: #0d3b26; border: 2px solid #00e676; border-radius: 10px; padding: 15px; text-align: center; color: #00e676; font-size: 20px; font-weight: bold; }
.bet-box { background-color: #2b2310; border: 2px solid #ffd54f; border-radius: 10px; padding: 15px; text-align: center; }
[[/style]]""")

BASE_URL = (
    ".".join(("https://site", "api", "espn", "com"))
    + "/apis/site/v2/sports/soccer"
)
ODDS_API_KEY = "DEIN_ODDS_API_KEY_HIER"


def num(v):
    try:
        return int(float(str(v).replace("%", "").strip()))
    except Exception:
        return 0


@st.cache_data(ttl=180)
def fetch_odds_cached(api_key):
    u = (
        ".".join(("https://api", "the-odds-api", "com"))
        + f"/v4/sports/soccer/odds/?apiKey={api_key}&regions=eu&markets=totals"
    )
    res = requests.get(u, timeout=8)
    return res.json() if res.status_code == 200 else ()


def get_live_odds(heim, gast, minute, tore_gesamt, state):
    if ODDS_API_KEY and ODDS_API_KEY != "DEIN_ODDS_API_KEY_HIER":
        try:
            games = fetch_odds_cached(ODDS_API_KEY)
            h_short = heim.lower().split()[-1]
            a_short = gast.lower().split()[-1]
            for gm in games:
                ht = gm.get("home_team", "").lower()
                at = gm.get("away_team", "").lower()
                if h_short in ht or a_short in at:
                    for bm in gm.get("bookmakers", ()):
                        for mk in bm.get("markets", ()):
                            if mk.get("key") == "totals":
                                for out in mk.get("outcomes", ()):
                                    if (
                                        out.get("name") == "Over"
                                        and out.get("point")
                                        == tore_gesamt + 0.5
                                    ):
                                        return float(out.get("price", 1.85))
        except Exception:
            pass
    if state != "in":
        return 0.0
    zusatz_min = 2 if tore_gesamt >= 4 else 0
    rest_min = max((95 + zusatz_min) - minute, 4)
    tor_rate = (
        0.032 + (0.008 if minute >= 70 else 0.0) + (min(tore_gesamt, 6) * 0.002)
    )
    prob = 1 - ((1 - tor_rate) ** rest_min)
    quote = 1 / max(prob * 1.06, 0.25)
    return max(1.12, min(round(quote, 2), 4.50))


def calc_trend(eid, d, state):
    now = time.time()
    h = st.session_state["history"].setdefault(eid, [])
    h.append((now, d))
    h[:] = [(t, val) for (t, val) in h if now - t <= 900]
    old = [val for (t, val) in h if now - t >= 480]
    if state == "in" and old:
        return d - next(iter(old))
    return max((d - 60) // 2, 4) if d >= 60 else -4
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
    ch, ca = next(iter(comp["competitors"])), list(comp["competitors"])[-1]
    ln, lc = ev.get("league", {}).get("name") or "International", ev.get(
        "league", {}
    ).get("slug") or "all"
    det, state = (
        ev["status"]["type"]["shortDetail"],
        ev["status"]["type"]["state"],
    )
    clk = ev["status"].get("displayClock", "0'").replace("'", "").split(":")
    minute = (
        90 if state == "post" else (45 if det == "HT" else num(next(iter(clk))))
    )
    heim, gast = ch["team"]["displayName"], ca["team"]["displayName"]
    th, tg = num(ch.get("score", 0)), num(ca.get("score", 0))
    sh, sa = get_stats(lc, ev["id"])
    hb, gb = num(sh.get("possessionPct", 50)), num(sa.get("possessionPct", 50))
    hs, gs = num(sh.get("totalShots", 0)), num(sa.get("totalShots", 0))
    hc, gc = num(sh.get("wonCorners", 0)), num(sa.get("wonCorners", 0))
    hst, gst = num(sh.get("shotsOnTarget", 0)), num(sa.get("shotsOnTarget", 0))
    ha, ga = (
        num(sh.get("totalPasses", 0)) // 10,
        num(sa.get("totalPasses", 0)) // 10,
    )

    sot_ges = hst + gst
    daneben = max((hs + gs) - sot_ges, 0)
    ecken_ges = hc + gc
    basis = (sot_ges * 5.5) + (daneben * 1.5) + (ecken_ges * 2.5)
    tempo = basis / max(minute, 6)
    diff = abs(th - tg)
    faktor = (
        1.15
        if diff == 0
        else (1.10 if diff == 1 else (0.75 if diff >= 3 else 1.0))
    )
    bonus = 8 if max(hb, gb) >= 65 else 0
    druck = min(int((tempo * 55 * faktor) + bonus), 100)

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
        "druck": druck,
        "dom_team": dom_team,
    }


c1, c2 = st.columns((3, 1))
with c1:
    html("# ⚽ LateGoal Radar [[span style='color:#b388ff']]2.0[[/span]]")
    st.caption(
        "Ganzspiel-Scanner • Profi-Druckformel • Sprachausgabe • Alarm-Logbuch"
    )
with c2:
    html("[[br]]")
    if st.button("🔊 Alarm & Sprache testen"):
        play_alarm("System aktiv! Sprachausgabe ist bereit.")

with st.expander("⚙️ Alarm-Kriterien anpassen", expanded=False):
    sc1, sc2, sc3 = st.columns(3)
    min_minute = sc1.slider("Ab Spielminute scannen:", 1, 85, 20)
    min_druck = sc2.slider("Mindest-Druckbewertung:", 50, 95, 72)
    min_quote = sc3.slider("Mindest-Quote:", 1.10, 2.50, 1.45, step=0.05)

EXTRA_LEAGUES = (
    "all",
    "ger.2",
    "ger.3",
    "aut.1",
    "sui.1",
    "eng.2",
    "ita.2",
    "esp.2",
    "tur.1",
    "ned.1",
)


def fetch_board(code):
    try:
        return (
            requests.get(f"{BASE_URL}/{code}/scoreboard", timeout=6)
            .json()
            .get("events", ())
        )
    except Exception:
        return ()


seen_ids = set()
all_evs = []
with ThreadPoolExecutor(max_workers=10) as ex:
    for board in ex.map(fetch_board, EXTRA_LEAGUES):
        for ev in board:
            if ev["id"] not in seen_ids:
                seen_ids.add(ev["id"])
                all_evs.append(ev)

live_raw = [e for e in all_evs if e["status"]["type"]["state"] == "in"]
other_raw = [e for e in all_evs if e["status"]["type"]["state"] != "in"][:15]
with ThreadPoolExecutor(max_workers=10) as ex:
    analyzed = list(ex.map(analyze, live_raw if live_raw else other_raw))
for g in analyzed:
    g["trend"] = calc_trend(g["id"], g["druck"], g["state"])
    g["quote"] = get_live_odds(
        g["heim"], g["gast"], g["min"], g["th"] + g["tg"], g["state"]
    )
    g["alarm"] = (
        (g["state"] == "in")
        and (g["min"] >= min_minute)
        and (g["druck"] >= min_druck)
        and (g["trend"] > 0)
        and (g["quote"] >= min_quote)
    )
    if g["alarm"]:
        log_key = f"{g['id']}_{g['th']}_{g['tg']}"
        if not any(
            item.get("_key") == log_key
            for item in st.session_state["alarm_log"]
        ):
            st.session_state["alarm_log"].insert(
                0,
                {
                    "_key": log_key,
                    "Uhrzeit": datetime.now().strftime("%H:%M"),
                    "Liga": g["ln"],
                    "Spiel": f"{g['heim']} vs. {g['gast']}",
                    "Stand": f"{g['th']}:{g['tg']}",
                    "Min.": f"{g['min']}'",
                    "Druck": f"{g['druck']}/100",
                    "Dominanz": g.get("dom_team", ""),
                    "Tipp": f"Über {(g['th']+g['tg'])+0.5}",
                    "Quote": f"{g['quote']:.2f}",
                },
            )

analyzed.sort(key=lambda x: x["druck"], reverse=True)
active_alarms = [g for g in analyzed if g["alarm"]]

if active_alarms:
    top = next(iter(active_alarms))
    quote_ansage = str(f"{top['quote']:.2f}").replace(".", " Punkt ")
    play_alarm(
        f"Achtung Tor-Alarm! {top['heim']} gegen {top['gast']}, {top['min']}. Minute, Druckwert {top['druck']}, Quote {quote_ansage}."
    )
    for a in active_alarms:
        html(
            f'[[div class="alarm-box" style="margin-bottom:10px;"]]🚨 LIVE-ALARM: {a["heim"]} {a["th"]}:{a["tg"]} {a["gast"]} ({a["min"]}. Min.) | Druck: {a["druck"]}/100 ({a["dom_team"]}) | Tipp: Über {(a["th"]+a["tg"])+0.5} Tore (Quote: {a["quote"]:.2f})[[/div]]'
        )
else:
    st.info(
        f"📡 Ganzspiel-Scanner aktiv: {len(live_raw)} Live-Spiele werden ab der {min_minute}. Minute geprüft."
    )

if analyzed:
    by_id = {g["id"]: g for g in analyzed}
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
        format_func=lambda i: f"{'🚨' if by_id[i]['alarm'] else ('🔴' if by_id[i]['state']=='in' else '⚪')} [{by_id[i]['ln']}] {by_id[i]['heim']} {by_id[i]['th']}:{by_id[i]['tg']} {by_id[i]['gast']} ({by_id[i]['det']}) — Druck: {by_id[i]['druck']} ({by_id[i]['trend']:+}%)",
    )
    st.session_state["sel_id"] = sel_id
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
        "alarm": True,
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
        html(
            f"[[b]]📈 Drucktrend[[/b]][[h2 style='color:{'#00e676' if g['trend'] > 0 else '#ff5252'};margin:0;']]{'Steigend' if g['trend'] > 0 else 'Fallend'}[[/h2]][[b]]{g['trend']:+} %[[/b]] (letzte 10 Min.)[[br]][[br]][[b]]🎯 Dominanz:[[/b]][[div style='color:#ffd54f;font-size:16px;font-weight:bold;margin-top:4px;']]{dom_txt}[[/div]]"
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
        st.info(
            "⏳ Spiel hat noch nicht begonnen – Live-Scan startet automatisch zum Anpfiff."
        )
    else:
        html(
            '[[div class="alarm-box"]]✅ Alarm AKTIV![[/div]]'
            if g["alarm"]
            else "[[p]]⏳ Warte auf erfüllte Kriterien...[[/p]]"
        )
        st.write(
            f"{'✅' if g['min'] >= min_minute else '❌'} Min. {min_minute}. Min. | {'✅' if g['druck'] >= min_druck else '❌'} Druck ≥ {min_druck} | {'✅' if g['trend'] > 0 else '❌'} Trend + | {'✅' if g['quote'] >= min_quote else '❌'} Quote ≥ {min_quote:.2f}"
        )
with ac2:
    if g["alarm"]:
        such_team = quote_plus(g["heim"])
        b_domain = ".".join(("https://www", "betano", "de"))
        b365_domain = ".".join(("https://www", "bet365", "de"))
        betano_url = f"{b_domain}/live/fussball/?q={such_team}"
        bet365_url = f"{b365_domain}/#/IP/B1"
        html(
            f'[[div class="bet-box"]][[div style="color:#ffd54f;"]]Empfehlung:[[/div]][[h2 style="color:#ffd54f;margin:5px 0;"]]Über {(g["th"]+g["tg"])+0.5} Tore[[/h2]][[b]]Quote: {g["quote"]:.2f} 📈[[/b]][[br]][[br]][[a href="{betano_url}" target="_blank" style="display:inline-block;background:#ff5722;color:#fff;padding:8px 14px;border-radius:6px;text-decoration:none;font-weight:bold;margin-right:8px;"]]🟠 Betano öffnen[[/a]][[a href="{bet365_url}" target="_blank" style="display:inline-block;background:#007b5e;color:#ffd54f;padding:8px 14px;border-radius:6px;text-decoration:none;font-weight:bold;"]]🟢 Bet365 öffnen[[/a]][[/div]]'
        )

st.divider()
l1, l2, l3 = st.columns((3, 1, 1))
with l1:
    st.subheader(f"📋 Alarm-Logbuch ({len(st.session_state['alarm_log'])})")

if st.session_state["alarm_log"]:
    clean_rows = [
        {k: v for k, v in row.items() if k != "_key"}
        for row in st.session_state["alarm_log"]
    ]
    header = ";".join(next(iter(clean_rows)).keys())
    lines = [";".join(str(v) for v in r.values()) for r in clean_rows]
    csv_data = ("\ufeff" + header + "\n" + "\n".join(lines)).encode("utf-8")

    with l2:
        st.download_button(
            "📥 CSV laden",
            data=csv_data,
            file_name=f"lategoal_alarme_{datetime.now().strftime('%Y-%m-%d')}.csv",
            mime="text/csv",
        )
    with l3:
        if st.button("🗑️ Leeren"):
            st.session_state["alarm_log"] = []
            st.rerun()

    st.dataframe(clean_rows, use_container_width=True, hide_index=True)
else:
    st.caption(
        "Noch keine Alarme in dieser Sitzung ausgelöst – sobald ein Spiel alle Kriterien erfüllt, erscheint es hier automatisch."
    )
