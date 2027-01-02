# Soundtrack · 声轨 — Community Edition

[中文首页](../README.md) · [Download for Windows or Android](https://github.com/C2O4N8/soundtrack-player/releases/latest)

[CharlesPikachu](https://github.com/CharlesPikachu) published the original [Soundtrack (声轨) web player](https://github.com/CharlesPikachu/musicdl/tree/master/examples/claudeai-modern-web-music-player) in [musicdl](https://github.com/CharlesPikachu/musicdl). This repository maintains an unofficial extension for Windows and a native Android client.

Both start with Bilibili enabled. Choose **＋ 选音源** on Windows or **音源** on Android to search other services.

## Soundtrack v0.3.0

**Windows.** Drag the handle to the left of a playlist to reorder it. Click it to see move commands, or focus it and use the arrow keys, Home or End. Hover or focus a downloaded track to queue it, play it next, add it to a playlist or organize it in a virtual folder. Folder membership stays local and the original files stay in place.

**Android 8.0+.** Install `Soundtrack-Android.apk`. The app includes a native search and playback resolver for Bilibili (including BV numbers and individual parts), NetEase, Kugou, Ximalaya, Apple Music, Deezer, Apple Podcasts and Wikimedia Commons. Apple Music and Deezer are preview-only. Search results can be unavailable for playback due to network conditions, rights or service restrictions. You can import your own audio, save permitted offline copies and mix online and local entries in one playlist. The app uses no desktop server. See the [Android guide](../android/README.md).

**Updates.** Soundtrack checks GitHub Releases and verifies the asset digest before installation. Windows applies a staged update on the next launch. Android prompts for system installation. Source checkouts use Git. The separate musicdl updater only updates the Windows Python dependency.

## Credits

The Soundtrack name, web interface, streaming search, player, synced lyrics, spectrum and downloads all appear in [CharlesPikachu’s original release](https://github.com/CharlesPikachu/musicdl/commit/7f7ec14f0b1a2360316721efd4ed0c2b1d30b072). Thanks to CharlesPikachu and the musicdl contributors.

This repository extends that web player with a Windows desktop window, playlist management, virtual folders and Bilibili multi-part playback. The native Android client and its source adapters were developed separately for this edition. The downloads linked here are published by this repository.

## Windows setup

1. Extract the entire archive into a writable local folder. Use 64-bit Python 3.13 and the Microsoft Edge WebView2 Runtime for desktop mode.
2. Run `setup.cmd` with internet access. It creates a local `.venv`, installs Python dependencies, restores the verified WebView2 SDK and builds the native host if missing.
3. Open `Soundtrack.exe` from the extracted Windows package, run `musicdl-desktop.cmd`, or use `musicdl-web.cmd` and open the local URL printed by the server.
4. Choose an existing folder in Settings to change the destination of new downloads. Existing files stay in place. The arrow next to an online playlist entry saves content you are authorized to download.

Initial setup installs musicdl 2.14.2, distributed under [PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/), Copyright (c) 2018–2026 CharlesPikachu. Automatic upstream updates can be turned off in Settings. Some sources require additional external tools. Keep the local settings, cookies, playlists and downloads private.

Use **+** next to a download to add it to an existing or new playlist. This leaves playback and the queue untouched. Playlists reference the selected file, skip missing files and keep the audio when you remove an entry or delete a playlist.

## Low-memory / low-render architecture

Zero-framework vanilla JS (no React/Vue/build chain); the desktop shell reuses system WebView2.

- Search results, the queue, library and playlist details use a sliding window with overscan. Scrolling releases offscreen elements while retaining the playback order. Search and resolution events share a frame budget.
- The spectrum stops on pause, when hidden or when reduced motion is enabled. Lyrics load when opened. The launcher defaults to software rendering to reduce GPU memory. Set `SOUNDTRACK_SOFTWARE_RENDERING=0` before launching to let WebView2 choose acceleration.
- **Bilibili parts on demand**: only **24 part cards** are rendered at once with a Load more button; collapse destroys card DOM; one panel open at a time; parts metadata cache capped at 6 videos and cleared on new searches.
- **Bounded caches**: search cache only records which sources participated; new searches release previous result tracks no longer referenced by queue/current track.
- **Color changes update CSS variables and application icons** (no re-render). Default `aurora` stays lightweight; only when the Glass effect is enabled does it use `backdrop-filter` blur on a few large panels.
- Active pages refresh track IDs every two minutes. The registry prunes unused entries after 45 minutes, or 12 minutes above 3,000 entries, on the next eligible registration or refresh. Resolving tracks are protected. A suspended page may need to repeat a search.
- Backend resolving uses background workers (`MUSICDL_RESOLVE_WORKERS`) plus a priority thread for playback; new searches drop stale queued background jobs.

## Desktop features

- **Index search + background resolving**: quick index metadata; SSE updates of format/size/state; clicking an unresolved track prioritises it; retries; auto-skip stops after 3 consecutive failures. Single-row play adds only that track to the queue; Play All / Shuffle are bulk actions.
- **Multiple sources**: toggle musicdl sources in settings; only Bilibili enabled by default. Index-capable sources are marked in settings and controlled by the global “use index search” switch; one unified per-source limit slider (5–200).
- **Filter memory**: active source chips persist in localStorage.
- **Appearance** offers six palettes (Aurora, Noir, Ivory, Ocean, Forest and Sunset). On Windows, Glass blurs the desktop behind the player. Adjust transparency, text color and panel effects in Appearance. Energy Saver, high contrast and disabled transparency switch back to the palette background without erasing preferences. Browsers keep the in-page effect. The old Glass preset migrates to Ivory with Glass enabled. Press `/` to focus search.
- **Optional account login / Cookie manager**: sidebar **Account management** or Settings → Cookie lists every available source. **By default no cookies are stored and only musicdl's public interfaces are used.** You may open a source's official login page and save your own lawfully obtained cookies per source (Cookie header, JSON object or Netscape cookies.txt). Full values are never echoed back (only names/count/update time) and can be cleared anytime. See [SECURITY.md](../SECURITY.md).
- **Player**: queue, prev/next, order/list-loop/loop-one/shuffle, seeking, volume, spectrum, lyrics, MediaSession, shortcuts.
- **Bilibili multi-part**: chevron only on true multi-P videos; parent shows total duration and `N P`; horizontal (dark scrollbar, wheel + drag), grid and vertical layouts, remembered. Each part is independent (play / add to playlist / play next / download / loop), with action buttons on hover.
- **Downloads & library**, **tool status check**, **musicdl package updater** (validates import and rolls back on failure; never overwrites this front-end).

## Cookie security & privacy

Read the full [SECURITY.md](../SECURITY.md) before using cookies. Key points:

- **Cookies are equivalent to passwords.** Leakage can cause account takeover, data exposure or platform restrictions. Use only on a trusted local machine and prefer a dedicated throwaway/low-privilege account; never save cookies on shared computers.
- Cookies are stored as **plaintext JSON** at local `webplayer/cookies.json`; only the matching source's musicdl requests carry them. The app never uploads them, never logs them, and never returns full values in the UI/API (only cookie names, count and update time).
- `cookies.json`, `settings.json`, `webview_data/`, logs and downloads are in `.gitignore`. Never force-add them to Git, and never share cookies in screenshots, issues or chat.
- Clear a source from the **🔑 Cookie** page, or delete `webplayer/cookies.json` to remove all. Re-acquire cookies after expiry/logout/password change.
- Automated requests may trigger platform verification or rate limits; comply with each platform's terms and local laws. The feature is as-is for personal study; users bear all account/data/platform risks.

## Scope, fair use & acknowledgements

- **No paywall/DRM circumvention**: this project respects copyright and platform authorisation, and provides no capability to bypass paywalls or digital rights management. Login cookies only let you use musicdl-supported interfaces with your own lawful account; what a source can search or play is determined by platform authorisation and musicdl's upstream implementation. For example, without member cookies musicdl's public Apple Music interface only returns official preview clips; for full tracks please use the official app or an authorised account. Please support legitimate music.
- **Upstream changes**: platform APIs and musicdl integrations are maintained upstream. Some sources or tracks may become unavailable due to platform changes, region or account restrictions. This project makes no guarantee about source availability.
- **Attribution and licensing** · Please retain the original credits, copyright notices and source links for Soundtrack’s web player and musicdl. Read and follow the upstream license before modifying or distributing the code.
- **Personal study only**: do not use for commercial infringement, bulk scraping or violating platform rules.

## Structure

```
app.py              Flask routes, search SSE, media proxy, downloads, parts & cookie APIs
desktop.py          desktop launcher (starts the native host and local service)
native/             C# host, audio session integration and build tools (source archive)
search_engine.py    client manager, track registry, index search stream (based on musicdl)
resolver.py         background resolve queue, priority, SSE, stale-job clearing
bili_index.py       Bilibili index / part resolution / parent total duration
source_index.py / source_generic.py
cookie_store.py     local cookie parsing/storage/status (never echoes values)
settings_store.py / local_library.py / playlists.py / updater.py / deps.py
static/app.js       shell, filter memory, search
static/results.js   data-driven results / virtual scrolling / event delegation
static/events.js    SSE updates, resolve wait/retry
static/player.js    playback, queue, loops, shortcuts
static/parts.js     parts panel, 24-card chunks, horizontal wheel/drag
static/theme.js     six palettes and a glass switch, static/theme-boot.js first-paint theme restore
static/cookies.js   Cookie management page
static/desktop.js   frameless titlebar and window buttons (chrome.webview.postMessage)
static/contrast.css high-contrast overrides for light themes
static/themes.css / cookies.css / desktop.css
SECURITY.md         Cookie usage risks & privacy
```

With sincere thanks to [CharlesPikachu/musicdl](https://github.com/CharlesPikachu/musicdl) and all contributors. For personal study and research only.
