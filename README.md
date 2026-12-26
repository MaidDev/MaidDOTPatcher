# MaidDOTPatcher

**The dot is the conductor. This installs the score.**

ChatGPT/Codex desktop hides a cloud agent — a "dot" that spawns subagents — and
hides even harder *how* it picks them. MaidDOTPatcher is a small local server
with a glass UI that writes the measured facts of that venue into the places the
app actually reads: the kernel file, the composer chip, the CLI pins. One exe, or
`python app.py`. No telemetry, no cloud sync, no installer ceremony.

```
double-click ──▶ local server ──▶ glass UI ──▶ ~/.codex
                     │                          (AGENTS.md · state · config)
                     └── every write backed up as *.bak, restorable in one click
```

## What it patches, and why those knobs

| Target | File written | Knob | Why (all measured, not guessed) |
| :--- | :--- | :--- | :--- |
| Kernel | `~/.codex/AGENTS.md` | doctrine the CLI obeys | 35,000 B paste budget enforced; sha256 source ≡ target |
| Chip | `.codex-global-state.sqlite` | composer default the dot inherits | a *named* model request is refused by the server gate on ChatGPT accounts, so inheritance is the venue's only tier path |
| Pins | `~/.codex/config.toml` | CLI venue model + subagents | section-aware upsert; your other lines stay byte-identical |
| Audit | *(read-only)* | chip · catalog · rollouts · turn spans | the same instruments the doctrine cites; zero sessions, zero tokens |
| Rollback | `*.bak` | everything above | every write names its backup first |

## Venue facts, baked into the copy

- **Naming is verdict.** Send a model name you don't need and the server refuses;
  inheritance never gets asked. The UI therefore pins defaults, never overrides.
- **Six threads per wave.** The dispatch ceiling is server policy (`agent thread
  limit reached`, seven slots = root + six leaf). The seventh agent queues; the
  doctrine plans in waves of six.
- **A thread's model is fixed at birth.** Pin the chip, then open a *new* chat.
  Old chats keep the effort they were born with.
- **The venue is blind to itself.** Its system prompt says `not exposed`; the
  witness is the operator's chip. The UI says so out loud instead of pretending.
- **The spawn namespace is Codex slugs.** `spawn_agent` accepts `gpt-6.3-astra`
  and friends, never the composer's `-wm` names; and the gate refuses `6.3` by
  name on ChatGPT accounts — so an old thread caps at 6.2, a post-pin thread
  yields 6.3 by inheritance.

## Dot venue carrier

The dot reads its doctrine from the **account custom instruction**, not from the
workspace `AGENTS.md`. `CUSTOM-INSTRUCTION-DOT-V12.5.md` is that text, ready to
paste over the old SOUL.md block: inheritance-only spawns, the effort-only
override chain (`persistent` → `ultra` → inheritance) with `EFFORT_OVERRIDE` in
the ledger, the six-thread ceiling with queueing, nesting allowed and
Ledger-governed, the retired `[Astra-Persistent]` alias, and `<WORKSPACE>` for
playbooks. `PROMPT-CEPAT.txt` is the one-paragraph contract for casual prompts:
dispatch receipts or an honest `solo, tanpa dispatch`, same effort chain.

## Run

```bash
python app.py          # http://127.0.0.1:47901
python app.py --lan    # same server, reachable from your phone
```

## Build the exe

```powershell
powershell -File build.ps1     # dist\MaidDOTPatcher.exe, onefile, ~50 MB
```

Native WebView2 window when the Edge Chromium runtime exists; the browser when it
doesn't; `--browser` forces the browser. Ports 47901–47920 are probed in order, so
two instances never fight.

## Selftest

```bash
python app.py --port 47913 --no-browser &   # then:
python selftest.py
```

It drives the live server: UI served, kernel installed hash-identical, chip
re-pinned as a safe no-op, TOML spec applied with a zero-byte diff when already
matching, `<WORKSPACE>` substitution proven with a fake root and restored plain,
backups listed, and two synthetic state cases (missing chip key, corrupted value)
run through the real HTTP path. Green means the patch path works on *this*
machine — which is the only machine that matters.

## Workspace placeholder

The doctrine kernel ships with `<WORKSPACE>` instead of anybody's absolute path.
The kernel card carries a `workspace root` field: type your own drive root and the
installed `AGENTS.md` gets the placeholder substituted (the repo kernel keeps the
placeholder); leave it empty and the placeholder installs as-is.

## Edge cases the pin now survives

- **Fresh state, no chip key** (an app that never opened its model picker): the pin
  *creates* the row instead of crashing with the raw key name.
- **Several scopes holding the same key**: every matching row is updated and the
  response reports how many.
- **Malformed or non-JSON value**: repaired to the default shape before writing.
- **State locked by a running app**: three retries with backoff, then an honest
  `terkunci` message instead of a stack trace.
- **Read-back**: the reported `after` value is re-read from the database, not remembered.

## What it deliberately does not do

- It does not patch the server. The gate and the six-thread ceiling stay theirs.
- It does not attest tiers by itself; it records the operator's chip as witness
  and leaves `persistent` alone until a system-prompt readout proves otherwise.
- It does not sync, phone home, or cache anything outside your disk.
- It does not guess. Every read names its instrument; every write names its backup.

## Security posture

The exe bundles server code, the UI, the doctrine kernel and the Python runtime.
It bundles **none** of your config, chip state, logs, git history or keys — those
are read at runtime, on the machine that runs it. Share it freely: on someone
else's machine it patches *their* environment. Grep the source before taking my
word for it; the audit is one command and the answer is zero hits.

## Layout

```
app.py            stdlib HTTP server + the six patch endpoints
desktop.py        standalone launcher: WebView2 window, browser fallback
build.ps1         PyInstaller onefile recipe
selftest.py       live-machine proof of the patch path
ui/index.html     Liquid Glass × neumorphic UI, responsive to a watch face
kernels/          the doctrine kernel it installs (34,982 B of 35,000)
CUSTOM-INSTRUCTION-DOT-V12.5.md   the dot venue's carrier text
PROMPT-CEPAT.txt                  the one-paragraph contract for casual prompts
```

## License

Code: MIT. The doctrine text in `kernels/`: yours — share it, argue with it,
fork it. Attribution appreciated, not required.
