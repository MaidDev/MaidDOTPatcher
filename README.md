# MaidDOTPatcher

Injektor permanen **SOUL Astra** untuk pengguna aplikasi desktop **ChatGPT / Codex** (dot).
Satu file Python standar + satu halaman web — tanpa dependensi, tanpa node_modules, tanpa internet.

## Jalankan

```powershell
python app.py            # http://127.0.0.1:47901
python app.py --lan      # + akses dari HP (URL LAN tercetak)
```

## Yang dipatch (semua tulis selalu ber-backup `*.bak`, bisa dipulihkan dari UI)

| Operasi | Target | Jaminan |
| :--- | :--- | :--- |
| **Pasang kernel** | `~/.codex/AGENTS.md` | batas paste `35.000 B` ditegakkan; verifikasi sha256 sumber ≡ target |
| **Pin dot** | `.codex-global-state.sqlite` → `chatgpt-work-model-settings-v1.modelSettings.defaultModelSlug` | chip composer yang diwarisi anak `spawn_agent`; app berjalan = tulis `--force`, sesi venue membacanya saat restart |
| **Pin Codex CLI** | `~/.codex/config.toml` | upsert sadar-section (root + `[agents]`), baris pengguna lain tidak disentuh |
| **Audit** | baca saja | chip state, katalog effort per model, rollout sesi, span turn — instrumen `tier-check.py`, nol token |
| **Rollback** | `*.bak` | pulihkan AGENTS.md / config.toml / state dari daftar di UI |

## Aturan doktrin yang dibenamkan

- Nama yang dikirim ke server = vonis gate; karena itu patcher **tidak pernah** menulis nama ke jalur dot — yang ditulis hanya *default composer* (jalur inheritance, `playbooks/07 §4(5)`).
- Tier anak dot = chip orang tuanya. Setelah pin: **New chat** (model thread terkunci saat chat lahir).
- Effort: the composer's vocabulary includes `ultra` (proven by the app's own
  recent-configurations store); `max` was only a default, not a ceiling. `persistent` has
  never been observed at composer level -> CLI-only until a system-prompt readout proves otherwise.
- Klaim tier ditulis sebagai `inherited-by-pinned-chip` oleh operator — bukan oleh venue.

## Berkas

```text
app.py              server + API (stdlib saja)
desktop.py          launcher standalone (jendela WebView2 / fallback browser)
build.ps1           PyInstaller onefile -> dist\MaidDOTPatcher.exe
ui/index.html       UI iOS 27 Liquid Glass × Neumorphic, responsif semua perangkat
kernels/SOUL-V12.1.md  kernel terpasang (34.989 B, headroom 11 B)
```

## Standalone: satu exe

```powershell
powershell -File build.ps1        # hasil: dist\MaidDOTPatcher.exe (~50 MB, onefile)
.\dist\MaidDOTPatcher.exe         # jendela native (WebView2); tanpa Python terinstal
.\dist\MaidDOTPatcher.exe --browser   # paksa browser, server tetap hidup di tray-less mode
```

The exe bundles the server, the UI and `kernels/` (PyInstaller `--add-data`); `desktop.py`
picks a free port 47901-47920, serves, then opens a native WebView2 window — falling back
to the default browser when the Edge Chromium runtime is missing. Two instances never fight
over a port.

## API

API: `GET /api/status` · `POST /api/kernel/install` · `POST /api/dot/pin` · `POST /api/dot/unpin`
`POST /api/toml/apply` · `POST /api/backup/restore`

**Workspace placeholder.** The doctrine kernel ships with `<WORKSPACE>` instead of
anybody's absolute path. The kernel card carries a `workspace root` field: type your
own drive root and the installed `AGENTS.md` gets the placeholder substituted (the
repo kernel keeps the placeholder); leave it empty and the placeholder installs as-is.

## Edge cases the pin now survives

- **Fresh state, no chip key** (an app that never opened its model picker): the pin
  *creates* the row instead of crashing with the raw key name.
- **Several scopes holding the same key**: every matching row is updated and the
  response reports how many.
- **Malformed or non-JSON value**: repaired to the default shape before writing.
- **State locked by a running app**: three retries with backoff, then an honest
  `terkunci` message instead of a stack trace.
- **Read-back**: the reported `after` value is re-read from the database, not remembered.

## UI notes

No native leftovers: scrollbars are glass gradients (`::-webkit-scrollbar` + `scrollbar-color`),
the three pickers are custom glass dropdowns (`.dd` — blurred popover list, neumorphic hover,
caret spring), focus rings and `::selection` are tinted, and every control keeps a >=44px touch
target. The layout is `auto-fit minmax(min(100%,340px),1fr)`: phone, tablet, ultrawide.

