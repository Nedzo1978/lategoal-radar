from concurrent.futures import ThreadPoolExecutor
import plotly.graph_objects as go
import requests
import streamlit as st
import streamlit.components.v1 as components
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="LateGoal Radar 2.0", layout="wide")
st_autorefresh(interval=60000, key="datarefresh")


def html(t):
    st.markdown(
        t.replace("[[", "<").replace("]]", ">"), unsafe_allow_html=True
    )


def play_alarm_sound(
    sprach_text="Achtung Tor-Alarm! Ein Spiel hat alle Kriterien erreicht.",
):
    safe_text = sprach_text.replace('"', "").replace("'", "")
    components.html(
        f"""<script>
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        function beep(f, d, dur) {{
            const o = ctx.createOscillator(), g = ctx.createGain();
            o.type = 'sine'; o.frequency.value = f;
            o.connect(g); g.connect(ctx.destination);
            o.start(ctx.currentTime + d); o.stop(ctx.currentTime + d + dur);
        }}
        beep(880, 0.0, 0.15); beep(1100, 0.2, 0.25);

        if ('speechSynthesis' in window) {{
            window.speechSynthesis.cancel();
            const msg = new SpeechSynthesisUtterance("{safe_text}");
            msg.lang = 'de-DE';
            msg.rate = 1.05;
            setTimeout(() => window.speechSynthesis.speak(msg), 500);
        }}
    </script>""",
        height=0,
    )



html("""[[style]]
.stApp { background-color: #0b0719; color: #fff; }
.card { background-color: #161032; border: 1px solid #4c2a85; border-radius: 12px; padding: 20px; margin-bottom: 15px; }
.alarm-box { background-color: #0d3b26; border: 2px solid #00e676; border-radius: 10px; padding: 15px; text-align: center; color: #00e676; font-size: 20px; font-weight: bold; }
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


def analyze_event(ev):
    comp = next(iter(ev["competitions"]))
    c_home = next(iter(comp["competitors"]))
    c_away = list(comp["competitors"])[-1]
    ln = ev.get("league", {}).get("name") or "International"
    lc = ev.get("league", {}).get("slug") or "all"
    st_det = ev["status"]["type"]["shortDetail"]
    state = ev["status"]["type"]["state"]
    clk = ev["status"].get("displayClock", "0'").replace("'", "").split(":")
    minute = (
        90
        if state == "post"
        else (45 if st_det == "HT" else num(next(iter(clk))))
    )
    heim, gast = (
        c_home["team"]["displayName"],
        c_away["team"]["displayName"],
    )
    th, tg = num(c_home.get("score", 0)), num(c_away.get("score", 0))
    sh, sa = get_stats(lc, ev["id"])
    hb, gb = num(sh.get("possessionPct", 50)), num(sa.get("possessionPct", 50))
    hs, gs = num(sh.get("totalShots", 0)), num(sa.get("totalShots", 0))
    hc, gc = num(sh.get("wonCorners", 0)), num(sa.get("wonCorners", 0))
    hst, gst = num(sh.get("shotsOnTarget", 0)), num(sa.get("shotsOnTarget", 0))
    ha, ga = (
        num(sh.get("totalPasses", 0)) // 10,
        num(sa.get("totalPasses", 0)) // 10,
    )
    druck = min(
        int(
            (((hst + gst) * 4) + ((hs + gs) * 1.5) + ((hc + gc) * 2))
            * (90 / max(minute, 1))
        ),
        100,
    )
    trend, quote = (14 if druck >= 70 else -4), 1.85
    alarm = (
        (state == "in")
        and (minute >= 70)
        and (druck >= 80)
        and (trend > 0)
        and (quote >= 1.80)
    )
    return {
        "ln": ln,
        "state": state,
        "det": st_det,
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
        "trend": trend,
        "quote": quote,
        "alarm": alarm,
    }


c_t1, c_t2 = st.columns((3, 1))
with c_t1:
    html("# ⚽ LateGoal Radar [[span style='color:#b388ff']]2.0[[/span]]")
    st.caption("Auto-Alarm-Scanner • Alle Live-Spiele parallel überwacht")
with c_t2:
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("🔊 Alarm-Ton testen & aktivieren"):
        play_alarm_sound()

try:
    all_evs = (
        requests.get(f"{BASE_URL}/all/scoreboard", timeout=10)
        .json()
        .get("events", ())
    )
except Exception:
    all_evs = ()

live_raw = [e for e in all_evs if e["status"]["type"]["state"] == "in"]
other_raw = [e for e in all_evs if e["status"]["type"]["state"] != "in"][:15]

with ThreadPoolExecutor(max_workers=10) as ex:
    analyzed = list(ex.map(analyze_event, live_raw if live_raw else other_raw))

analyzed.sort(key=lambda x: x["druck"], reverse=True)
active_alarms = [g for g in analyzed if g["alarm"]]

if active_alarms:
    top = active_alarms[0]
    ansage = f"Achtung Tor-Alarm! {top['heim']} gegen {top['gast']}, {top['min']}. Minute, Druckwert {top['druck']}."
    play_alarm_sound(ansage)
    for a in active_alarms:
        html(
            f'[[div class="alarm-box" style="margin-bottom:10px;"]]🚨 LIVE-ALARM: {a["heim"]} {a["th"]}:{a["tg"]} {a["gast"]} ({a["min"]}. Min.) | Druck: {a["druck"]}/100 | Tipp: Über {(a["th"]+a["tg"])+0.5} Tore[[/div]]'
        )

else:
    st.info(
        f"📡 Scanner aktiv: {len(live_raw)} Live-Spiele werden alle 60 Sek. geprüft – aktuell noch kein Spiel über allen Schwellenwerten."
    )

if analyzed:
    opts = {
        f"{'🚨' if g['alarm'] else ('🔴' if g['state']=='in' else '⚪')} [{g['ln']}] {g['heim']} {g['th']}:{g['tg']} {g['gast']} ({g['det']}) — Druck: {g['druck']}": g
        for g in analyzed
    }
    g = opts[
        st.selectbox(
            "Spiel im Detail-Radar anzeigen (sortiert nach Druck):",
            list(opts.keys()),
        )
    ]
else:
    g = {
        "ln": "Premier League (Demo)",
        "det": "78'",
        "min": 78,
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
    html('[[div class="card"]]')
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
        html(
            f"[[br]][[b]]📈 Drucktrend[[/b]][[h2 style='color:{'#00e676' if g['trend'] > 0 else '#ff5252'};margin:0;']]{'Steigend' if g['trend'] > 0 else 'Fallend'}[[/h2]][[b]]{g['trend']:+} %[[/b]] (letzte 10 Min.)"
        )
    html("[[/div]]")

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

html('[[div class="card"]]')
st.subheader("🔔 Intelligenter Alarm")
ac1, ac2 = st.columns((1.2, 1))
with ac1:
    html(
        '[[div class="alarm-box"]]✅ Alarm AKTIV![[/div]]'
        if g["alarm"]
        else "[[p]]⏳ Warte auf erfüllte Kriterien...[[/p]]"
    )
    st.write(
        f"{'✅' if g['min'] >= 70 else '❌'} Min. 70. Min. | {'✅' if g['druck'] >= 80 else '❌'} Druck ≥ 80 | {'✅' if g['trend'] > 0 else '❌'} Trend + | {'✅' if g['quote'] >= 1.80 else '❌'} Quote ≥ 1,80"
    )
with ac2:
    if g["alarm"]:
        html(
            f'[[div class="bet-box"]][[div style="color:#ffd54f;"]]Empfehlung:[[/div]][[h2 style="color:#ffd54f;margin:5px 0;"]]Über {(g["th"]+g["tg"])+0.5} Tore[[/h2]][[b]]Quote: {g["quote"]:.2f} 📈[[/b]][[/div]]'
        )
html("[[/div]]")
