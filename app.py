import base64
from datetime import datetime
import json
from zoneinfo import ZoneInfo
import requests
import streamlit as st

API_URL = (
    "https://"
    + ".".join(("api", "github", "com"))
    + "/repos/Nedzo1978/lategoal-radar/contents/alarme_archiv.csv"
)
BANKROLL_URL = (
    "https://"
    + ".".join(("api", "github", "com"))
    + "/repos/Nedzo1978/lategoal-radar/contents/bankroll.json"
)
SETTINGS_URL = (
    "https://"
    + ".".join(("api", "github", "com"))
    + "/repos/Nedzo1978/lategoal-radar/contents/settings.json"
)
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


def load_bankroll(default=40.0):
    headers = _gh_headers()
    if not headers:
        return default
    try:
        r = requests.get(BANKROLL_URL, headers=headers, timeout=6)
        if r.status_code == 200 and r.text.strip():
            raw = base64.b64decode(r.json()["content"]).decode("utf-8")
            return float(json.loads(raw).get("bankroll", default))
    except Exception:
        pass
    return default


def save_bankroll(val):
    headers = _gh_headers()
    if not headers:
        return
    try:
        r = requests.get(BANKROLL_URL, headers=headers, timeout=6)
        sha = r.json().get("sha") if r.status_code == 200 else None
        payload = {
            "message": f"Update Bankroll: {val:.2f} EUR",
            "content": base64.b64encode(
                json.dumps({"bankroll": float(val)}).encode("utf-8")
            ).decode("ascii"),
        }
        if sha:
            payload["sha"] = sha
        requests.put(BANKROLL_URL, headers=headers, json=payload, timeout=6)
    except Exception:
        pass


def load_settings(defaults):
    headers = _gh_headers()
    if not headers:
        return dict(defaults)
    try:
        r = requests.get(SETTINGS_URL, headers=headers, timeout=6)
        if r.status_code == 200 and r.text.strip():
            raw = base64.b64decode(r.json()["content"]).decode("utf-8")
            saved = json.loads(raw)
            merged = dict(defaults)
            merged.update(saved)
            return merged
    except Exception:
        pass
    return dict(defaults)


def save_settings(cfg):
    headers = _gh_headers()
    if not headers:
        return
    try:
        r = requests.get(SETTINGS_URL, headers=headers, timeout=6)
        sha = r.json().get("sha") if r.status_code == 200 else None
        payload = {
            "message": "Update Radar-Settings",
            "content": base64.b64encode(
                json.dumps(cfg, ensure_ascii=False).encode("utf-8")
            ).decode("ascii"),
        }
        if sha:
            payload["sha"] = sha
        requests.put(SETTINGS_URL, headers=headers, json=payload, timeout=6)
    except Exception:
        pass


def _read_github_csv(headers):
    try:
        r = requests.get(API_URL, headers=headers, timeout=8)
        if r.status_code == 200 and r.text.strip():
            data = r.json()
            raw = base64.b64decode(data["content"]).decode("utf-8-sig")
            return raw, data.get("sha")
        if r.status_code == 404:
            return ",".join(CSV_COLS) + "\n", None
        st.warning(f"GitHub-Lesen ({r.status_code}): {r.text[:160]}")
    except Exception as e:
        st.warning(f"GitHub-Verbindung: {e}")
    return None, None


def load_archive_rows():
    headers = _gh_headers()
    if not headers:
        return []
    raw, _ = _read_github_csv(headers)
    if not raw:
        return []
    lines = [ln.strip() for ln in raw.lstrip("\ufeff").splitlines() if ln.strip()]
    if len(lines) <= 1:
        return []
    sep = "," if "," in lines[0] else ";"
    hdr = lines[0].split(sep)
    rows = []
    for ln in reversed(lines[1:]):
        vals = ln.split(sep)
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
    has_semicolon = ";" in raw.splitlines()[0] if raw.strip() else False
    if not to_save and sha is not None and not has_semicolon:
        return

    clean_raw = raw.lstrip("\ufeff").replace(";", ",")
    today_str = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d")
    new_lines = []
    for r in to_save:
        r.setdefault("Datum", today_str)
        vals = [str(r.get(c, "")).replace(",", " ").replace(";", " ") for c in CSV_COLS]
        new_lines.append(",".join(vals))

    updated_text = clean_raw if clean_raw.endswith("\n") else clean_raw + "\n"
    if new_lines:
        updated_text += "\n".join(new_lines) + "\n"

    msg = (
        f"Auto-Archiv: +{len(to_save)} abgeschlossene Alarme"
        if to_save
        else "Auto-Archiv: CSV-Trennzeichen auf Komma umgestellt"
    )
    payload = {
        "message": msg,
        "content": base64.b64encode(updated_text.encode("utf-8")).decode("ascii"),
    }
    if sha:
        payload["sha"] = sha

    try:
        resp = requests.put(API_URL, headers=headers, json=payload, timeout=10)
        if resp.status_code in (200, 201):
            for r in to_save:
                r["_archived"] = True
    except Exception:
        pass
