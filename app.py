#!/usr/bin/env python3
"""MaidDOTPatcher — permanent SOUL injector for ChatGPT / Codex desktop users.

Zero-dependency local web app (stdlib only). One command:

    python app.py            # UI at http://127.0.0.1:47901
    python app.py --lan      # also reachable from your phone (prints the URL)

What it patches (every write is backed up first, everything restorable):
  1. kernel      -> ~/.codex/AGENTS.md          (byte budget 35,000 enforced, sha256 verify)
  2. dot chip    -> ~/.codex/.codex-global-state.sqlite  (chatgpt-work-model-settings-v1
                    modelSettings.defaultModelSlug — the composer pick a dot inherits)
  3. codex pins  -> ~/.codex/config.toml        (section-aware upsert: root + [agents])
  4. audit       -> reads chip state, models catalog, session rollouts, turn spans
                    (same instruments as tier-check.py; zero sessions, zero tokens)
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

APP_DIR = os.path.dirname(os.path.abspath(__file__))
KERNEL_DIR = os.path.join(APP_DIR, "kernels")
UI_FILE = os.path.join(APP_DIR, "ui", "index.html")
HOME = os.path.expanduser("~")
CODEX = os.path.join(HOME, ".codex")
AGENTS = os.path.join(CODEX, "AGENTS.md")
CONFIG = os.path.join(CODEX, "config.toml")
STATE = os.path.join(CODEX, ".codex-global-state.sqlite")
MODELS_CACHE = os.path.join(CODEX, "models_cache.json")
SESSIONS = os.path.join(CODEX, "sessions")
LOGDB = os.path.join(CODEX, "logs_2.sqlite")
CHIP_KEY = "chatgpt-work-model-settings-v1"
BUDGET = 35000

OPS = []  # rolling op log, newest first


def log(op, ok, detail=""):
    OPS.insert(0, {"ts": time.strftime("%H:%M:%S"), "op": op, "ok": bool(ok), "detail": str(detail)[:400]})
    del OPS[30:]


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def stamp():
    return time.strftime("%Y%m%d-%H%M%S")


def codex_running():
    if os.name != "nt":
        return False
    # CREATE_NO_WINDOW: app ini GUI (tanpa konsol); tanpa flag ini Windows
    # membuka jendela konsol baru tiap kali tasklist dipanggil -> kedip hitam
    # berulang setiap refresh() (dilihat langsung 2026-12-21).
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq codex.exe"],
                         capture_output=True, creationflags=0x08000000).stdout
    return b"codex.exe" in out.lower()


def backup(path, tag="pre-patcher"):
    if not os.path.exists(path):
        return None
    dst = f"{path}.{tag}-{stamp()}.bak"
    shutil.copyfile(path, dst)
    return os.path.basename(dst)


def copy_db(path):
    """Copy a live sqlite db (+ wal/shm) to TEMP so reads never fight the app."""
    tmp = os.path.join(os.environ.get("TEMP", "/tmp"), "maidpatcher-" + os.path.basename(path).lstrip(".") + ".sqlite")
    ok = False
    for suf in ("", "-wal", "-shm"):
        src = path + suf
        if os.path.exists(src):
            try:
                shutil.copyfile(src, tmp + suf)
                ok = True
            except OSError:
                pass
    return tmp if ok else None


# ---------------------------------------------------------------- status ----
def chip_state():
    db = copy_db(STATE)
    if not db:
        return None
    try:
        con = sqlite3.connect(db)
        row = con.execute("SELECT value FROM settings WHERE key = ?", (CHIP_KEY,)).fetchone()
        if not row:
            return None
        v = json.loads(row[0])
        ms = v.get("modelSettings", {}) or {}
        return {"last": ms.get("lastUsedModelSlug"), "default": ms.get("defaultModelSlug"),
                "effort": v.get("thinkingEffort")}
    except Exception:
        return None
    finally:
        try:
            con.close()
        except Exception:
            pass


def catalog():
    if not os.path.exists(MODELS_CACHE):
        return []
    try:
        raw = json.load(open(MODELS_CACHE, encoding="utf-8"))
    except Exception:
        return []
    rows, seen = [], set()

    def walk(o):
        if isinstance(o, dict):
            slug = o.get("slug")
            if isinstance(slug, str) and "astra" in slug and slug not in seen:
                seen.add(slug)
                eff = o.get("supported_reasoning_levels") or o.get("reasoning_efforts") or []
                names = [e.get("effort") for e in eff if isinstance(e, dict)]
                rows.append({"slug": slug, "efforts": names, "persistent": "persistent" in names})
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(raw)
    return rows


def session_info():
    newest, newest_t = None, 0
    for root, _d, files in os.walk(SESSIONS):
        for f in files:
            p = os.path.join(root, f)
            try:
                mt = os.path.getmtime(p)
            except OSError:
                continue
            if mt > newest_t:
                newest_t, newest = mt, f
    spans = []
    db = copy_db(LOGDB)
    if db:
        try:
            con = sqlite3.connect(db)
            for ts, body in con.execute(
                "SELECT ts, feedback_log_body FROM logs WHERE feedback_log_body LIKE '%codex.turn.reasoning_effort%' "
                "ORDER BY ts DESC LIMIT 200"
            ):
                for m in re.finditer(r"model=([\w.\-]+) codex\.turn\.reasoning_effort=(\w+)", body or ""):
                    key = (m.group(1), m.group(2), time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)))
                    if key not in spans:
                        spans.append(key)
                    if len(spans) >= 6:
                        break
                if len(spans) >= 6:
                    break
        except Exception:
            pass
    return {"newest_rollout": newest,
            "newest_when": time.strftime("%Y-%m-%d %H:%M", time.localtime(newest_t)) if newest else None,
            "turn_spans": spans}


def toml_lines():
    if not os.path.exists(CONFIG):
        return []
    keep = ("model", "model_reasoning_effort", "default_subagent_model", "default_subagent_reasoning_effort",
            "max_depth", "[agents]")
    out = []
    for line in open(CONFIG, encoding="utf-8").read().splitlines():
        s = line.strip()
        if any(s == k or s.startswith(k + " ") or s.startswith(k + "=") or s.startswith(k + " =") for k in keep):
            out.append(s)
    return out


def kernels_available():
    out = []
    for f in sorted(os.listdir(KERNEL_DIR)) if os.path.isdir(KERNEL_DIR) else []:
        if f.lower().endswith(".md"):
            out.append({"name": f, "size": os.path.getsize(os.path.join(KERNEL_DIR, f))})
    return out


def backups_available():
    out = []
    try:
        names = os.listdir(CODEX)
    except OSError:
        return out
    for f in names:
        if f.endswith(".bak") and any(f.startswith(p) for p in ("AGENTS.md.", "config.toml.", ".codex-global-state.sqlite.")):
            p = os.path.join(CODEX, f)
            out.append({"name": f, "size": os.path.getsize(p),
                        "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(p)))})
    return out


def status():
    src = kernels_available()[0]["name"] if kernels_available() else None
    k = {"src": src, "budget": BUDGET, "installed": os.path.exists(AGENTS), "identical": False,
         "installed_bytes": os.path.getsize(AGENTS) if os.path.exists(AGENTS) else 0,
         "src_bytes": os.path.getsize(os.path.join(KERNEL_DIR, src)) if src else 0}
    try:
        if src and k["installed"]:
            k["identical"] = sha256(os.path.join(KERNEL_DIR, src)) == sha256(AGENTS)
    except OSError:
        pass
    return {"codex_running": codex_running(), "kernel": k, "chip": chip_state(), "catalog": catalog(),
            "sessions": session_info(), "config_lines": toml_lines(), "backups": backups_available(),
            "ops": OPS, "installed_has_placeholder": installed_has_placeholder()}


def installed_has_placeholder():
    try:
        return "<WORKSPACE>" in open(AGENTS, encoding="utf-8").read()
    except OSError:
        return None


# ---------------------------------------------------------------- patches ----
def install_kernel(name, workspace=None):
    if not name or "/" in name or "\\" in name:
        raise ValueError("pilih kernel dari daftar kernels/")
    src = os.path.join(KERNEL_DIR, name)
    if not os.path.exists(src):
        raise FileNotFoundError(name)
    raw = open(src, encoding="utf-8").read()
    size = len(raw.encode("utf-8"))
    if size > BUDGET:
        raise ValueError(f"kernel {size:,} B melewati batas paste {BUDGET:,} B")
    body, substituted, w = raw, False, None
    if workspace:
        w = workspace.rstrip("/\\")
        if "<WORKSPACE>" in raw:
            body = raw.replace("<WORKSPACE>", w)
            substituted = True
    os.makedirs(CODEX, exist_ok=True)
    b = backup(AGENTS)
    open(AGENTS, "w", encoding="utf-8", newline="\n").write(body)
    ok = sha256(AGENTS) == hashlib.sha256(body.encode("utf-8")).hexdigest()
    log("install kernel " + name, ok,
        f"{len(body.encode('utf-8')):,} B" + (f", substitusi <WORKSPACE> -> {w}" if substituted else "")
        + (f", backup {b}" if b else ", AGENTS.md baru"))
    return {"ok": ok, "bytes": len(body.encode("utf-8")), "identical": ok,
            "substituted": substituted, "workspace": w, "backup": b}


DEFAULT_CHIP = {"modelSettings": {"defaultModelSlug": None, "lastUsedModelSlug": None},
                "thinkingEffort": "max", "selectionMode": "model"}


def _chip_parse(raw):
    """Return a dict for the chip row; repair anything that is not one."""
    try:
        v = json.loads(raw)
        if isinstance(v, dict):
            return v
    except Exception:
        pass
    return json.loads(json.dumps(DEFAULT_CHIP))


def _pin_once(path, slug, effort):
    con = sqlite3.connect(path, timeout=10)
    try:
        rows = con.execute("SELECT scope, value FROM settings WHERE key = ?", (CHIP_KEY,)).fetchall()
        created = False
        if not rows:
            anyrow = con.execute("SELECT scope FROM settings LIMIT 1").fetchone()
            scope = anyrow[0] if anyrow else "electron-owner-atoms:maidastra"
            con.execute("INSERT INTO settings (scope, key, value) VALUES (?,?,?)",
                        (scope, CHIP_KEY, json.dumps(DEFAULT_CHIP, ensure_ascii=False)))
            created = True
            rows = con.execute("SELECT scope, value FROM settings WHERE key = ?", (CHIP_KEY,)).fetchall()
        b = backup(path)
        before, newvals = None, []
        for scope, val in rows:
            st = _chip_parse(val)
            ms = st.setdefault("modelSettings", {})
            if before is None:
                before = dict(ms)
            ms["defaultModelSlug"] = slug or None
            if effort:
                st["thinkingEffort"] = effort
            newvals.append((json.dumps(st, ensure_ascii=False), scope))
        for val, scope in newvals:
            con.execute("UPDATE settings SET value = ? WHERE key = ? AND scope = ?", (val, CHIP_KEY, scope))
        con.commit()
        back = con.execute("SELECT value FROM settings WHERE key = ? LIMIT 1", (CHIP_KEY,)).fetchone()
        after = _chip_parse(back[0]) if back else {}
    finally:
        con.close()
    return {"rows": len(newvals), "created": created, "backup": b,
            "before": before or {}, "after": after}


def pin_dot(slug, effort, path=None):
    path = path or STATE
    if not os.path.exists(path):
        raise FileNotFoundError("state app tidak ada — buka app Codex sekali lalu tutup")
    last = None
    for _ in range(3):
        try:
            r = _pin_once(path, slug, effort)
            break
        except sqlite3.OperationalError as e:      # app menahan lock: coba lagi, lalu jujur
            last = e
            time.sleep(0.6)
    else:
        raise RuntimeError(f"state app terkunci oleh app yang jalan: {last}")
    log("pin dot " + str(slug), True,
        f"{r['rows']} baris scope, created={r['created']}, default {r['before'].get('defaultModelSlug')} -> {slug or None}"
        + (" (app masih jalan: adopsi butuh restart app)" if codex_running() else ""))
    return {"ok": True, "rows": r["rows"], "created": r["created"],
            "before": {"default": r["before"].get("defaultModelSlug")},
            "after": {"default": (r["after"].get("modelSettings") or {}).get("defaultModelSlug")},
            "app_running": codex_running(), "backup": r["backup"]}


TOML_TARGETS = [
    (None, "model"),
    (None, "model_reasoning_effort"),
    ("agents", "default_subagent_model"),
    ("agents", "default_subagent_reasoning_effort"),
    ("agents", "max_depth"),
]


def _fmt(value):
    if isinstance(value, int):
        return str(value)
    return '"' + str(value).replace('"', '\\"') + '"'


def apply_toml(spec):
    """Section-aware upsert; spec maps key->value for the five Astra pin keys."""
    text = open(CONFIG, encoding="utf-8").read() if os.path.exists(CONFIG) else ""
    lines = text.splitlines()
    changed = []

    def region_bounds(section):
        starts = [i for i, l in enumerate(lines) if re.match(r"^\s*\[([^\]]+)\]", l)]
        if section is None:
            return 0, (starts[0] if starts else len(lines))
        for i, l in enumerate(lines):
            if re.match(r"^\s*\[" + re.escape(section) + r"\]\s*(#.*)?$", l):
                nxt = min([s for s in starts if s > i], default=len(lines))
                return i + 1, nxt
        return None

    for section, key in TOML_TARGETS:
        if key not in spec:
            continue
        want = f"{key} = {_fmt(spec[key])}"
        bounds = region_bounds(section)
        if bounds is None:
            lines += ["", f"[{section}]", want]
            changed.append(f"[{section}] baru: {want}")
            continue
        lo, hi = bounds
        pat = re.compile(r"^\s*" + re.escape(key) + r"\s*=")
        found = [i for i in range(lo, hi) if pat.match(lines[i])]
        if found:
            if lines[found[0]].strip() != want:
                lines[found[0]] = want
                changed.append(want)
        else:
            lines.insert(hi, want)
            changed.append(("root: " if section is None else f"[{section}] ") + want)
    b = backup(CONFIG)
    open(CONFIG, "w", encoding="utf-8", newline="\n").write("\n".join(lines).rstrip() + "\n")
    log("config.toml pins", True, "; ".join(changed) if changed else "tidak ada perubahan")
    return {"ok": True, "changed": changed, "backup": b, "lines": toml_lines()}


def restore_backup(name):
    if "/" in name or "\\" in name or not name.endswith(".bak"):
        raise ValueError("nama backup tidak sah")
    src = os.path.join(CODEX, name)
    m = re.match(r"^(AGENTS\.md|config\.toml|\.codex-global-state\.sqlite)\..*\.bak$", name)
    if not os.path.exists(src) or not m:
        raise FileNotFoundError(name)
    target = os.path.join(CODEX, m.group(1))
    running_lock = m.group(1) == ".codex-global-state.sqlite" and codex_running()
    b = backup(target, tag="pre-restore")
    shutil.copyfile(src, target)
    log("restore " + name, True, "-> " + m.group(1) + (" (app jalan: restart agar state terpakai)" if running_lock else "")
        + (f", current disimpan sbg {b}" if b else ""))
    return {"ok": True, "restored": m.group(1), "current_backup": b, "restart_needed": running_lock}


# ------------------------------------------------------------------ http ----
class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):  # senyap di terminal
        pass

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            try:
                self._send(200, open(UI_FILE, "rb").read(), "text/html; charset=utf-8")
            except OSError:
                self._send(500, {"ok": False, "msg": "ui/index.html hilang"})
        elif path == "/api/status":
            try:
                self._send(200, status())
            except Exception as e:
                self._send(500, {"ok": False, "msg": str(e)})
        else:
            self._send(404, {"ok": False, "msg": "tidak ada"})

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except Exception:
            body = {}
        try:
            if path == "/api/kernel/install":
                self._send(200, install_kernel(body.get("kernel"), body.get("workspace")))
            elif path == "/api/dot/pin":
                self._send(200, pin_dot(body.get("slug"), body.get("effort"), body.get("path")))
            elif path == "/api/dot/unpin":
                self._send(200, pin_dot(None, None, body.get("path")))
            elif path == "/api/toml/apply":
                self._send(200, apply_toml(body.get("spec") or {}))
            elif path == "/api/backup/restore":
                self._send(200, restore_backup(body.get("name")))
            else:
                self._send(404, {"ok": False, "msg": "tidak ada"})
        except Exception as e:
            log(path, False, str(e))
            self._send(400, {"ok": False, "msg": str(e)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=47901)
    ap.add_argument("--lan", action="store_true", help="bind 0.0.0.0 supaya bisa diakses dari HP")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    host = "0.0.0.0" if a.lan else "127.0.0.1"
    srv = ThreadingHTTPServer((host, a.port), Handler)
    url = f"http://127.0.0.1:{a.port}"
    print(f"MaidDOTPatcher aktif: {url}")
    if a.lan:
        try:
            ip = socket.gethostbyname(socket.gethostname())
            print(f"  dari perangkat lain: http://{ip}:{a.port}")
        except OSError:
            pass
    if not a.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
