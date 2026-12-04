import base64
import json
import os
import requests
import streamlit as st

GITHUB_USER = "Nedzo1978"
GITHUB_REPO = "lategoal-radar"
REPO_BASE = f"https://github.com{GITHUB_USER}/{GITHUB_REPO}/contents"

ARCHIVE_FILE = "alarme_archiv.csv"
SETTINGS_FILE = "settings.json"

OLD_COLS_13 = (
    "Datum", "Uhrzeit", "Profil", "Liga", "Spiel", "Stand",
    "Min.", "Druck", "Trend", "Dominanz", "Tipp", "Quote", "Ergebnis"
)

CSV_COLS = (
    "Datum", "Uhrzeit", "Profil", "Liga", "Spiel", "Stand",
    "Min.", "Druck", "Druck H/G", "Trend", "Dominanz", "Tipp", "Quote", "Ergebnis"
)


def _get_token():
    try:
        tok = st.secrets.get("GH_TOKEN", "")
        if tok:
            return str(tok).strip()
    except Exception:
        pass
    return os.environ.get("GH_TOKEN", "").strip()


def _gh_headers():
    tok = _get_token()
    if not tok:
        return None
    return {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}


def _gh_get(filename):
    hdr = _gh_headers()
    if not hdr:
        return None, None
    try:
        r = requests.get(f"{REPO_BASE}/{filename}", headers=hdr, timeout=8)
        if r.status_code == 200:
            data = r.json()
            raw = base64.b64decode(data["content"]).decode("utf-8-sig")
            return raw, data.get("sha")
    except Exception:
        pass
    return None, None


def _gh_put(filename, text_content, sha, message):
    hdr = _gh_headers()
    if not hdr:
        return False
    payload = {
        "message": message,
        "content": base64.b64encode(text_content.encode("utf-8")).decode("ascii"),
    }
    if sha:
        payload["sha"] = sha
    try:
        r = requests.put(f"{REPO_BASE}/{filename}", headers=hdr, json=payload, timeout=10)
        return r.status_code in (200, 201)
    except Exception:
        return False


def load_archive_rows():
    raw, _ = _gh_get(ARCHIVE_FILE)
    if not raw:
        return []
    rows = []
    for i, line in enumerate(raw.splitlines()):
        line = line.strip()
        if not line:
            continue
        sep = ";" if ";" in line and line.count(";") >= 11 else ","
        parts = [p.strip() for p in line.split(sep)]
        if i == 0 and parts[0] == "Datum":
            continue
        if len(parts) == 13:
            row = dict(zip(OLD_COLS_13, parts))
            row["Druck H/G"] = ""
        elif len(parts) >= 14:
            row = dict(zip(CSV_COLS, parts[:14]))
        else:
            continue
        row["key"] = f"arch_{i}_{row.get('Datum', '')}_{row.get('Uhrzeit', '')}_{row.get('Spiel', '')}"
        rows.append(row)
    rows.reverse()
    return rows


def append_archive_rows(new_rows):
    if not new_rows:
        return False
    raw, sha = _gh_get(ARCHIVE_FILE)
    if raw:
        lines = [raw if raw.endswith("\n") else raw + "\n"]
    else:
        lines = [",".join(CSV_COLS) + "\n"]
    for item in new_rows:
        vals = [str(item.get(c, "")).replace(",", " ").replace(";", " ") for c in CSV_COLS]
        lines.append(",".join(vals) + "\n")
    return _gh_put(ARCHIVE_FILE, "".join(lines), sha, f"App-Archiv: +{len(new_rows)} Alarme")


def load_settings(defaults):
    raw, _ = _gh_get(SETTINGS_FILE)
    if not raw:
        return dict(defaults)
    try:
        loaded = json.loads(raw)
        merged = dict(defaults)
        merged.update(loaded)
        return merged
    except Exception:
        return dict(defaults)


def save_settings(cfg):
    _, sha = _gh_get(SETTINGS_FILE)
    return _gh_put(SETTINGS_FILE, json.dumps(cfg, ensure_ascii=False, indent=2), sha, "Settings Update")
