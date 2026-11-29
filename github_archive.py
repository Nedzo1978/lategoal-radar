import base64
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
import streamlit as st

REPO = "Nedzo1978/lategoal-radar"
FILE_PATH = "alarme_archiv.csv"
API_URL = f"https://github.com{REPO}/contents/{FILE_PATH}"
CSV_COLS = (
    "Datum", "Uhrzeit", "Profil", "Liga", "Spiel", "Stand",
    "Min.", "Druck", "Trend", "Dominanz", "Tipp", "Quote", "Ergebnis"
)


def _gh_headers():
    try:
        tok = st.secrets.get("GITHUB_TOKEN", "").strip()
    except Exception:
        tok = ""
    if not tok:
        return None
    return {
        "Authorization": f"Bearer {tok}",
        "Accept": "application/vnd.github+json",
    }


def _read_github_csv(headers):
    try:
        r = requests.get(API_URL, headers=headers, timeout=8)
        if r.status_code == 200:
            data = r.json()
            raw = base64.b64decode(data["content"]).decode("utf-8-sig")
            return raw, data.get("sha")
        if r.status_code == 404:
            return "\ufeff" + ";".join(CSV_COLS) + "\n", None
        st.warning(f"GitHub-Lesen ({r.status_code}): {r.json().get('message', '')}")
    except Exception as e:
        st.warning(f"GitHub-Verbindung: {e}")
    return None, None


def load_archive_rows():
    headers = _gh_headers()
    if not headers:
        st.warning("⚠️ GITHUB_TOKEN wurde in Streamlit Secrets noch nicht gefunden.")
        return []
    raw, _ = _read_github_csv(headers)
    if not raw:
        return []
    lines = [ln.strip() for ln in raw.lstrip("\ufeff").splitlines() if ln.strip()]
    if len(lines) <= 1:
        return []
    hdr = lines.split(";")
    rows = []
    for ln in reversed(lines[1:]):
        vals = ln.split(";")
        if len(vals) == len(hdr):
            item = dict(zip(hdr, vals))
            item["_key"] = f"arch_{item.get('Datum','')}_{item.get('Uhrzeit','')}_{item.get('Spiel','')}_{item.get('Tipp','')}"
            item["_locked"] = True
            item["_archived"] = True
            rows.append(item)
    return rows


def sync_completed_alarms(alarm_log):
    headers = _gh_headers()
    if not headers:
        return
    to_save = [
        r for r in alarm_log
        if not r.get("_archived")
        and ("Treffer" in r.get("Ergebnis", "") or "Daneben" in r.get("Ergebnis", ""))
    ]

    raw, sha = _read_github_csv(headers)
    if raw is None:
        return
    if not to_save and sha is not None:
        return

    today_str = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d")
    new_lines = []
    for r in to_save:
        r.setdefault("Datum", today_str)
        vals = [str(r.get(c, "")).replace(";", ",") for c in CSV_COLS]
        new_lines.append(";".join(vals))

    updated_text = raw if raw.endswith("\n") else raw + "\n"
    if new_lines:
        updated_text += "\n".join(new_lines) + "\n"

    msg = (
        f"Auto-Archiv: +{len(to_save)} abgeschlossene Alarme"
        if to_save
        else "Auto-Archiv: alarme_archiv.csv initialisiert"
    )
    payload = {
        "message": msg,
        "content": base64.b64encode(updated_text.encode("utf-8-sig")).decode("ascii"),
    }
    if sha:
        payload["sha"] = sha

    try:
        resp = requests.put(API_URL, headers=headers, json=payload, timeout=10)
        if resp.status_code in (200, 201):
            for r in to_save:
                r["_archived"] = True
            st.toast("✅ alarme_archiv.csv auf GitHub aktualisiert!")
        else:
            st.warning(f"GitHub-Archiv Hinweis ({resp.status_code}): {resp.json().get('message', '')}")
    except Exception as e:
        st.warning(f"GitHub-Archiv Fehler: {e}")
