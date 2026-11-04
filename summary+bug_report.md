# ytplay-cli (yt-cli v0.5.0): Project, Security and Bug Report

**Repository:** github.com/naveen07-c/ytplay-cli  |  **Commit reviewed:** ad71b6c (19 Mar 2026, the only commit)  |  **License:** MIT  |  **Report date:** 4 Nov 2026

## 1. Executive summary

`ytplay-cli` (installed command: `yt`) is a small Python terminal app, about 1,700 lines across 9 modules. It searches YouTube through the `yt-dlp` library, shows results in an `fzf` picker with a live preview pane, and plays them with `mpv`. It also supports audio-only playback, downloads, playlists, a persistent queue, a search history and a disk cache. It has a dedicated Android/Termux path that extracts a direct stream URL and hands it to the mpv-android app.

The design is sensible and the code is readable. There is no `shell=True`, `eval`, `exec` or `pickle` anywhere, and there is no network service, credential handling or secret storage. The published PyPI package (0.5.0) is byte-identical to the repository source, which I verified by diffing the sdist against the clone.

The project is not release-ready, though. The review found **23 issues**: 10 security-relevant and 13 functional bugs (several of which are doc/metadata or minor UX issues). The ones that matter most:

| # | Finding | Severity |
| --- | --- | --- |
| B1 | Crashes on import on Python 3.8 and 3.9, which `pyproject.toml` declares as supported | High |
| B2 | The README's recommended install (`pipx`) leaves `yt-dlp` off PATH, breaking mpv playback and downloads | High |
| B3 | Subcommand words hijack searches (`yt history of rome` shows history, not a search) | High |
| S1 | macOS new-window mode builds an AppleScript/shell string with no escaping (command injection) | Medium |
| S2 | The Windows new-window fallback passes `& < >` through `cmd.exe` unescaped | Medium |
| S5 | Every launch may run `sudo apt install` and `pip install` unprompted, including for an unused dependency | Medium |
| S3 | Predictable files in `/tmp` plus an unrestricted `urlretrieve` for thumbnails | Medium |

No remote-code-execution path exists for an attacker who only controls YouTube content. The serious security issues all require the victim to pass a crafted argument or have a hostile local user on the same machine. The practical risk is therefore moderate, but these are textbook patterns that are cheap to fix.

## 2. Scope and method

- Cloned the repository and read every source file line by line (`cli.py`, `player.py`, `ui.py`, `deps.py`, `search.py`, `cache.py`, `queue.py`, `config.py`, `utils.py`), plus `README.md` and `pyproject.toml`.
- Compared the PyPI sdist `ytplay-cli 0.5.0` against the repo (identical).
- Ran targeted experiments for the claims marked **\[verified\]** below. Everything else is marked **\[from code\]**, meaning it is reasoned from reading the source.
- **Limits:** the sandbox cannot reach YouTube, and I had no mpv, fzf, Termux or Windows/macOS environment. Platform-specific behaviour (Android, macOS, Windows) is therefore analysed, not executed. Each such item says how confident I am. No dynamic or fuzz testing was done.

## 3. What the project does

### 3.1 User-facing behaviour

```
yt <query>                 search, pick in fzf, choose an action
yt <query> --audio         search and play audio only
yt <query> --download      search and download with yt-dlp
yt <query> --no-cache      bypass the search cache
yt playlist <url>          play a playlist in mpv
yt queue add|list|play|clear
yt history                 print past queries
yt cache clear             delete cached results
```

In the default flow, `yt <query>` searches (yt-dlp `ytsearchN:` in flat mode), opens fzf with a preview pane, then asks in a second fzf menu what to do: Play Video, Play Audio Only, Download Video, Open in Browser or Add to Queue. Play Video then asks for quality and speed through two more fzf menus.

### 3.2 Module map

| Module | Lines | Responsibility |
| --- | --- | --- |
| `cli.py` | 412 | Entry point, hand-rolled argv routing, fzf menus, search-then-act workflow, history file |
| `player.py` | 521 | Platform dispatch and mpv/yt-dlp launching: desktop, new-window spawning, Termux audio, Termux-X11, mpv-android Intent launch, download, browser open |
| `ui.py` | 255 | Writes metadata to a temp JSON and generates a temp Python preview script, runs fzf with `--preview`, optional thumbnails via chafa, timg or kitty |
| `deps.py` | 213 | Detects the OS and installs fzf and mpv with the system package manager, yt-dlp and emoji with pip, and checks for an mpv Android app |
| `search.py` | 56 | yt-dlp search plus the thumbnail URL fallback, wrapped by the cache |
| `cache.py` | 90 | JSON-on-disk TTL cache in `~/.cache/yt-cli/`, keyed by the SHA-1 of the query |
| `queue.py` | 89 | Persistent queue in `~/.local/share/yt-cli/queue.json` |
| `config.py` | 49 | Loads or creates `~/.config/yt-cli/config.json` and merges defaults |
| `utils.py` | 35 | Duration and view-count formatting |

### 3.3 Runtime flow

1. `main()` runs `check_dependencies()` first, before any argument handling, then loads the config.
2. It routes on `argv[0]` (history, cache, playlist, queue). Anything else is treated as a search query, with a custom flag parser that consumes known `--flags`.
3. Search: check the cache, otherwise call yt-dlp, then normalise the thumbnail URL and write to the cache.
4. The picker is fzf. The preview pane is a generated Python script that reads the metadata JSON, so no `jq` is needed. The selected line carries its list index as the last `|` field.
5. Playback by platform:
   - **Desktop:** `mpv --ytdl-format=bestvideo[height<=Q]+bestaudio/... <youtube url>`, so mpv's own ytdl hook calls yt-dlp.
   - **Termux:** Termux's mpv has no ytdl hook, so the code runs `yt-dlp --get-url` itself, then either sends a muxed stream to the mpv-android app through `am start`, uses Termux-X11 (x11egl, then software), or falls back to audio-only through OpenSL ES.

### 3.4 Dependencies and packaging

- Python deps: `yt-dlp` (unpinned) and `emoji` (unpinned). Build backend is setuptools 61 to 69. Console script `yt = ytcli.cli:main`.
- External tools: `mpv`, `fzf` (required), `chafa`/`timg`/`kitty` (optional), and on Android an mpv-android app.
- There are no tests, no CI, no lockfile, no `.gitignore`, no SECURITY.md and no CHANGELOG. History is a single squashed commit. The project is brand new (1 star, 0 forks).

## 4. Security findings

**Threat model.** Realistic attackers are (a) a hostile local user on a shared machine, (b) someone who gets the victim to run `yt` with a crafted argument (for example a pasted playlist URL), and (c) uploaders whose metadata (titles, channel names) is rendered in the terminal. There is no inbound network surface.

| ID | Finding | Severity | Location |
| --- | --- | --- | --- |
| S1 | macOS AppleScript/shell injection in new-window mode | Medium | player.py:374 |
| S2 | Windows `cmd.exe` metacharacter injection in new-window fallback | Medium | player.py:371 |
| S3 | Predictable temp files, symlink overwrite, unrestricted `urlretrieve` | Medium | ui.py:62-66, 85-91 |
| S4 | Unused mpv IPC socket at a predictable `/tmp` path | Medium to Low | player.py:404-405 |
| S5 | Unprompted `sudo` and unpinned `pip` installs on every launch; unused `emoji` dependency | Medium | deps.py:304-312, 413, 420 |
| S6 | Terminal escape-sequence injection from video titles | Low to Medium | cli.py:329, ui.py (preview) |
| S7 | Untrusted titles flow into a shell command line through fzf `{}` | Low (Unix), uncertain on Windows | ui.py:224-226 |
| S8 | No validation of playlist URLs, video IDs or config values | Low | cli.py:286-316, player.py |
| S9 | Non-atomic, unlocked state files; plaintext history and cache; stream URLs visible in `ps` | Low | queue.py, cache.py, cli.py |
| S10 | Runtime `pip` and `sudo` run before `--version` and help, so even harmless commands trigger installs | Low | cli.py:256 |

### S1. macOS command injection through new-window mode (Medium) \[verified construction\]

```python
script = 'tell application \"Terminal\" to do script \"{}\"'.format(\" \".join(cmd))
subprocess.Popen([\"osascript\", \"-e\", script])
```

The command list is joined with spaces and embedded in an AppleScript string with no quoting. Two consequences:

- **Injection:** any element containing `\"` ends the AppleScript string, so arbitrary AppleScript runs, including `do shell script`. Because `do script` also feeds Terminal's shell, `;`, `&&` and backticks execute as well. The only attacker-influenced element is the playlist URL argument (`yt playlist <url> --new-window`). I confirmed the string it builds: `...do script \"mpv ... https://x.y/\"; do shell script \"id\"`.
- **It is also just broken:** the format string contains `[height<=1080]`, and in zsh/bash the unquoted `<` is a redirection, so even legitimate input fails.

**Fix:** build the shell command with `shlex.join(cmd)`, escape backslashes and double quotes for AppleScript, or avoid AppleScript string embedding with `open -a Terminal` plus a temporary launcher script.

### S2. Windows `cmd.exe` metacharacters (Medium) \[verified construction\]

When Windows Terminal (`wt`) is absent, the code runs `cmd /c start cmd /k <args>`. `subprocess.list2cmdline` does not quote `&`, `<` or `>`, and I confirmed `cmd /c start cmd /k mpv --ytdl-format=bestvideo[height<=1080]+bestaudio/best https://youtube.com/playlist?list=PLx&si=abc` comes out unquoted. `cmd.exe` therefore treats `<` as a redirect and `&` as a command separator. Real playlist URLs very often contain `&si=...`, so this breaks normal use. A crafted URL such as `...&calc` also runs a second command. **Fix:** do not route through `cmd`; use `subprocess.Popen(cmd, creationflags=CREATE_NEW_CONSOLE)`.

### S3. Predictable temp files and unrestricted download in the preview script (Medium) \[from code\]

The generated preview script (ui.py:59-95) downloads thumbnails to `<tmpdir>/yt-thumb-<id>.jpg` with `urllib.request.urlretrieve`:

- **Symlink attack:** on a multi-user Linux host, another user can pre-create `/tmp/yt-thumb-<id>.jpg` as a symlink to a file the victim can write. `urlretrieve` follows it and overwrites that file with image bytes. Video IDs are easy to predict, because the attacker can simply search the same terms.
- **Cache poisoning of the same file:** a failed or partial download leaves a bad file that is reused forever because the check is `os.path.exists`.
- **Unrestricted fetch:** `urlretrieve` honours `file://` and `ftp://`, has no timeout (a stalled server freezes the preview pane) and has no size cap. The URL normally comes from YouTube, but it is read from metadata that also passes through the user-writable cache.
- Thumbnails are never cleaned up, so files accumulate in `/tmp`.
- The downloaded bytes are then parsed by `chafa`/`kitty`, which exposes that image-decoder attack surface to remote image data.

**Fix:** use a private per-run directory from `tempfile.mkdtemp()` (mode 0700), restrict the scheme to `https` and the host to `i.ytimg.com`, add a timeout and size cap, and write to a temp name then rename.

### S4. Unused mpv IPC socket (Medium to Low) \[from code\]

`play_video` adds `--input-ipc-server=/tmp/mpvsocket-<pid>` (Windows: the fixed pipe `\\.\pipe\mpvsocket`), but nothing in the project ever connects to it. mpv's IPC protocol includes commands that run external programs, so any local process that can connect can run code as the user. The socket's protection depends on the umask and on mpv's behaviour, the name is predictable, and on Windows the fixed pipe name collides between simultaneous instances. **Fix:** delete the flag.

### S5. Unprompted installs and supply-chain surface (Medium) \[from code\]

`check_dependencies()` runs at the start of every invocation. If `fzf` or `mpv` is missing it runs `sudo apt|dnf|pacman|zypper|apk install -y ...` with no confirmation. If `yt-dlp` or `emoji` is missing it runs `python -m pip install` with unpinned names. The `emoji` package is never imported or used by the application (I grepped; the only match is a comment in ui.py), so it adds runtime-install and supply-chain exposure for nothing. Running package managers silently from a search tool is surprising, and it gives any compromise of those packages a path to run on the user's machine. **Fix:** remove `emoji`, and make dependency installation opt-in (a `yt doctor --install` command that asks first) or just print instructions. Declare `yt-dlp` as a proper dependency with a lower bound.

### S6. Terminal escape injection from titles (Low to Medium) \[from code\]

Video titles and channel names come from third parties and are printed raw: the queue list (cli.py:329), the fzf lines (fzf is run with `--ansi`, so SGR colour codes in titles are honoured) and the preview card. A malicious uploader can embed control characters or escape sequences. YouTube sanitises much of this, but the tool should not rely on it, and queued titles live in a local JSON file. **Fix:** strip C0/C1 control characters from displayed strings.

### S7. Titles reaching a shell command line through fzf (Low) \[from code\]

The preview command is `\"python\" \"script\" {}`, where fzf substitutes the whole selected line, including the attacker-controlled title. On Unix fzf single-quotes the substitution, which is safe. On Windows fzf runs the command through `cmd.exe`, where quoting is more fragile, and I could not test it. **Fix:** pass only the index (for example ` --delimiter '|'  ` with `{-1}`) so title text never reaches a shell.

### S8. Missing input validation (Low) \[from code\]

- `yt playlist <url>` accepts any string and passes it to mpv. mpv will play local paths and special schemes (`file://`, `edl://`, `av://`, ...), and the argument is not preceded by `--`. A one-line check for a `youtube.com`/`youtu.be` host fixes this.
- Video IDs read from `queue.json` or the cache are interpolated straight into `https://youtube.com/watch?v=<id>`. Anyone able to edit those files can already run code as you, so this is defence in depth.
- Config values (`default_quality`, `default_speed`, ...) are used unvalidated. They are not shell-injectable (every command is built as an argv list), but they cause crashes (see B11).

### S9. State files and privacy (Low) \[from code\]

- Queue, cache and config are written non-atomically (`open(path, \"w\")`) with no locking, so a crash or two concurrent `yt` processes can truncate or lose data.
- Search history and cache (which stores the raw query text) are plaintext, unbounded and use default permissions.
- On Termux, the stream URL (signed, time-limited) is passed as a command-line argument to `am` and mpv and is visible in the process list.
- `--save-position-on-quit=yes` adds files to mpv's `watch_later` directory. On Termux it is keyed by a one-off googlevideo URL, so it is both pointless and a slow leak.

### S10. Positive findings

- No `shell=True`, `eval`, `exec`, `pickle`, `os.system` or YAML loading anywhere (verified by grep).
- All subprocess calls use argv lists. Preview metadata goes through a JSON file rather than being interpolated into code.
- Temp files for metadata and the script are created with `NamedTemporaryFile` (mode 0600) and removed in a `finally` block.
- The SHA-1 in the cache is used only for file naming, not for security.
- The PyPI package matches the repository, and the license is a standard MIT.

## 5. Functional bugs

| ID | Bug | Severity | Confidence |
| --- | --- | --- | --- |
| B1 | `str \| None` annotations crash on Python 3.8 and 3.9 | High | Certain |
| B2 | `pipx` install leaves yt-dlp off PATH | High | High |
| B3 | Subcommand names hijack searches | High | Certain |
| B4 | Unknown flags drop the flag but keep its value in the query | Medium | Verified |
| B5 | New-window mode broken on macOS and on Windows without `wt` | Medium | High |
| B6 | Playlists on Termux play only the first video | Medium | High |
| B7 | Config and speed settings are partly ignored | Medium | Certain |
| B8 | Android 1080p claim is probably overstated | Medium | Medium (unverified) |
| B9 | Download feature has several gaps (no ffmpeg check, writes to cwd) | Medium | Certain |
| B10 | The queue is never consumed | Medium | Certain |
| B11 | Config robustness and wrong documented paths | Medium | Verified |
| B12 | No error handling around network, Ctrl-C and missing tools | Medium | Certain |
| B13 | Dependency checker reports success when installs fail | Medium | Certain |
| B14 | Cache and misc. logic issues (`--no-cache`, growth, `queue add` TTL) | Low | Certain |
| B15 | Metadata, docs and minor UX issues | Low | Certain |

### B1. Import crash on Python 3.8 and 3.9 (High) \[from code, certain\]

`player.py` uses `-> str | None` on lines 113, 140 and 172 with no `from __future__ import annotations`. Evaluating `str | None` at function-definition time raises `TypeError` before Python 3.10. `cli.py` imports `player` at the top, so the entire CLI fails to start. `pyproject.toml` says `requires-python >= 3.8` and lists 3.8 and 3.9 in its classifiers (Ubuntu 20.04 ships 3.8). **Fix:** use `Optional[str]` or add the `__future__` import, or raise `requires-python` to 3.10.

### B2. The recommended `pipx` install likely breaks yt-dlp (High) \[from code, not run end-to-end\]

The README recommends `pipx install ytplay-cli`. pipx exposes only the installed package's own entry points on PATH, not those of its dependencies. So `yt-dlp` lives inside the pipx venv and is not on PATH. Consequences:

- `deps.py` checks `shutil.which(\"yt-dlp\")`, finds nothing and runs `pip install yt-dlp` on every launch (slow, noisy).
- On desktop, mpv's ytdl hook searches PATH for `yt-dlp`, so YouTube playback fails.
- `download_video` and the Termux paths call the `yt-dlp` binary and raise `FileNotFoundError` (the fallback is just the bare name).

Searching still works, since it uses the importable `yt_dlp` module, which hides the problem until you try to play something. **Fix:** invoke yt-dlp as `[sys.executable, \"-m\", \"yt_dlp\", ...]`, and either tell users to `pipx install --include-deps`/`pipx inject --include-apps`, or document a system-level yt-dlp.

### B3. Subcommand names hijack searches (High) \[verified\]

`main()` routes on `argv[0]`. `yt history of rome` prints search history, `yt queue music` prints usage, `yt cache ...` prints usage and `yt playlist ...` expects a URL. Any search starting with those four words is unreachable without quoting tricks. Also, `--version` anywhere in argv exits, even inside a query. **Fix:** use `argparse` with subparsers and a `--` separator, or require quoting and document it.

### B4. Unknown flags leave their value in the query (Medium) \[verified\]

Unknown `--flags` are silently dropped but the next token is kept as a query word. I ran `_parse_flags(['lofi','--quality','720','--audio'])` and got query words `['lofi','720']`. So `yt lofi --quality 720` searches for `lofi 720` (the search path has no `--quality` at all; only playlist and queue do). Typos such as `--audoi` are swallowed silently.

### B5. New-window mode is broken on macOS and on Windows without `wt` (Medium) \[from code\]

See S1 and S2: unquoted `<`, `&` and `[` break the command, so `--new-window` does not work as intended on those platforms even with benign input.

### B6. Termux playlists play one video (Medium) \[from code\]

`play_playlist` on Termux calls `_play_on_termux(playlist_url)`, which runs `yt-dlp --get-url --no-playlist <playlist_url>` and keeps only `urls[0]`. For a pure playlist URL (no `v=`), `--no-playlist` does not stop the playlist from being expanded, so the result is the first video only.

### B7. Settings that do nothing (Medium) \[from code\]

- `default_quality` and `default_speed` are applied to playlist and queue, but never to the normal search flow, which always asks through fzf.
- Speed is dropped entirely on Termux (`_play_on_termux` has no speed parameter), so the Speed menu has no effect there.
- `config.py` documents `termux_mode` values `auto|tct|x11|off`, the README documents only `auto|tct`, and the code only ever tests for `tct`.
- `result_limit` default is 30 in config but 15 in the `.get()` fallback; `search.py` has its own 30.

### B8. The Android '1080p' claim is probably overstated (Medium) \[unverified\]

The Android path asks for a single pre-muxed file (`best[height<=Q][ext=mp4]`). My understanding is that YouTube now serves very few progressive (video plus audio) formats, typically only 360p, so users picking 1080p will likely get far less. I could not reach YouTube to confirm; please test on a device. Related: the code comments and README say `--input-media-keys=yes` registers an Android MediaSession so volume keys work. As I understand mpv's manual, that option controls OS media-key handling (macOS-centric) and is not an Android MediaSession mechanism, so the 'audio volume fix' claim should be re-tested.

### B9. Download feature gaps (Medium) \[from code\]

- Requests `bestvideo+bestaudio` with `--merge-output-format mp4`, which needs **ffmpeg**, and ffmpeg is never checked or installed (grep confirms). Without it, yt-dlp fails or leaves separate files.
- Output goes to the current directory with no `-o` template, no download folder setting and no `--no-playlist`.
- The quality setting is ignored, the exit status is not checked, and `--audio` silently wins over `--download` when both are given.

### B10. Queue is never consumed (Medium) \[from code\]

`queue play` replays the full queue every time, and `queue.pop()` is dead code (the only match for `pop` is its definition). There is no `queue remove`. The README says 'play them in order', which holds, but the queue only ever grows until `queue clear`. On Termux each track waits for an Enter keypress.

### B11. Config and path robustness (Medium) \[partly verified\]

- A string where a number is expected (`\"cache_ttl_minutes\": \"30\"`) crashes with `TypeError: '>' not supported between instances of 'float' and 'str'`, which I reproduced against `cache.get`.
- The first-run `open(CONFIG_FILE, \"w\")` is outside the try/except, so a read-only home directory crashes the program.
- Config ignores `XDG_CONFIG_HOME` while cache and queue honour `XDG_CACHE_HOME`/`XDG_DATA_HOME`.
- On Windows the code uses `~/.cache/yt-cli`, but the README tells users to delete `$env:LOCALAPPDATA\\yt-cli\\cache`. That path is wrong, so the documented manual cleanup does nothing.
- A queue entry lacking an `id` key raises `KeyError` in `add`, and a cache envelope that is not a dict raises `AttributeError`.

### B12. Missing error handling (Medium) \[from code\]

There is no top-level handler. An offline machine, a yt-dlp extraction error, an `info` of `None` or a `None` entry in results produces a raw traceback. Ctrl-C during the search prints a traceback. If `fzf` is missing (for example after a failed install), `subprocess.Popen` raises `FileNotFoundError`.

### B13. The dependency checker over-reports success (Medium) \[from code\]

`ensure_tool` returns False on failure, but the caller ignores it and always prints 'All dependencies satisfied'. Other problems: `pip install` fails on modern Linux because of PEP 668 (externally managed environments); `apt install` is run without `apt update`; and I believe the Windows winget IDs are wrong (`fzf` and `mpv` are not valid winget package IDs; the real IDs are publisher-qualified), though I did not check winget. The checker also prints to stdout on every run, which pollutes pipelines such as `yt history | grep ...`. On Android the check uses plain `pm list packages`, while the player uses the Android 11+ aware `-U 0` variant, so it may wrongly warn that no mpv app is installed.

### B14. Cache and queue logic (Low) \[from code\]

- `--no-cache` skips both reading and writing, so it never refreshes the stale entry it was bypassing.
- Expired entries are only deleted when read, so the cache directory grows without bound for unique queries.
- `queue add` ignores the configured TTL and `result_limit`, and uses a different cache key (`limit=1`).
- The preview shows 'Uploaded' only when yt-dlp provides a timestamp or `upload_date`. With flat extraction these fields are often missing, so the date shown in the README may rarely appear (unverified).

### B15. Metadata, docs and minor UX (Low) \[from code\]

- README and `pyproject.toml` links point to `github.com/naveen07-c/yt-cli`, but the repository is named `ytplay-cli`. The 'from source' instructions clone a different name.
- The version is duplicated in `__init__.py` and `pyproject.toml`.
- No `--help`/`-h` (the usage text appears only by accident when no query words remain).
- The fzf lines show a trailing `| <index>` column to the user.
- `format_views(999950)` renders `1000.0K`.
- On every cursor movement the preview spawns a new Python interpreter and, with chafa, downloads the thumbnail synchronously, so it lags on slow networks.
- `_mpv_binary()` prefers `$PREFIX/bin/mpv` even on non-Termux systems, and `PREFIX` is a common build-tool variable.

## 6. Code quality assessment

**Strengths:** clear module boundaries, informative docstrings, consistent style, thoughtful Termux handling, a sensible Esc-key fallback in menus, explicit UTF-8 handling for Windows, and a clean packaging layout.

**Weaknesses:** no automated tests and no CI; platform logic (Termux, macOS, Windows) is untested and uncommitted-to-docs; hand-rolled argument parsing duplicated in three places (search, playlist, queue play); repeated URL-building and environment-detection helpers (`_is_termux` and `_system` exist in both `player.py` and `deps.py`); a generated-code-in-a-string preview script that is hard to test or lint; and several comments that describe fixes ('BUG-08', 'FINAL BUG FIX NOTES') rather than current behaviour.

## 7. Recommended remediation plan

### Do first (small changes, high value)

1. **B1:** add `from __future__ import annotations` to `player.py` (or use `Optional`) and add Python 3.8/3.9 to a CI matrix.
2. **B2:** run yt-dlp as `sys.executable -m yt_dlp`, and fix the pipx instructions.
3. **S4:** delete `--input-ipc-server`.
4. **S1/S2/B5:** replace both new-window implementations (see snippet below).
5. **S5:** remove the unused `emoji` dependency, and make installs opt-in with a confirmation.
6. **B3/B4:** move to `argparse` (subparsers plus `--`).

### Next

7. **S3:** private temp dir, https-only and host-restricted thumbnails, timeout and size cap.
8. **S6/S7:** strip control characters and pass only the index to the preview command.
9. **B9:** detect ffmpeg, add a download directory and `-o` template, add `--no-playlist`.
10. **B11/B12:** validate config types, wrap network calls and `main()` with friendly errors.
11. **S9/B14:** atomic writes (write to a temp file then `os.replace`), a simple file lock for the queue, a cache size or age cap.

### Then

12. Add `pytest` tests for `_parse_flags`, `cache`, `queue`, `utils` and for command construction (mock `subprocess`).
13. Add GitHub Actions (lint, tests, `pip-audit`), a SECURITY.md and a `.gitignore`.
14. Fix the README (repo name, Windows cache path, config options, a note on Android quality limits) and keep the version in one place.

### Example fixes

**Safe new-window spawn (replaces S1, S2):**

```python
import shlex, subprocess, sys

def _spawn_in_new_window(cmd):
    name = _system()
    if name == 'Windows':
        subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_CONSOLE)
    elif name == 'Darwin':
        inner = shlex.join(cmd).replace('\\', '\\\\').replace('\"', '\\\"')
        subprocess.Popen(['osascript', '-e',
            f'tell application \"Terminal\" to do script \"{inner}\"'])
    else:
        ...  # existing Linux terminal loop, unchanged
```

**Python 3.8/3.9 compatibility (B1):** put `from __future__ import annotations` as the first import in `player.py`.

**Run yt-dlp without relying on PATH (B2):**

```python
def _ytdlp_cmd():
    return [sys.executable, '-m', 'yt_dlp']
```

**Atomic JSON write (S9):**

```python
import os, tempfile, json

def atomic_write_json(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
```

## 8. Overall assessment

For a v0.5 hobby project, the idea and structure are good, the dependency footprint is small, and the author clearly iterates on real-device problems (the Termux notes are genuinely useful). The weak spots are cross-platform command construction, runtime self-installation, argument parsing, and the absence of tests. Fixing the six 'do first' items would remove all three high-severity bugs and the most serious security patterns in roughly a day of work.

## 9. Limitations of this review

Static review plus targeted experiments in a Linux sandbox without access to YouTube, mpv, fzf, Termux, macOS or Windows. Findings marked 'from code' are reasoned rather than executed; B2, B6, B8 and the Windows items (S7, winget IDs) in particular should be confirmed on real systems. The repository has a single commit, so there is no history to examine for leaked secrets, and no secrets were found in the current tree.
