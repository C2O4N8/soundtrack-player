"""Allowlist exports. Run from webplayer or use the same script in a source checkout."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

APP = Path(__file__).resolve().parent
ROOT = APP.parent
OUT = APP / "dist"
ROOT_FILES = "musicdl-desktop.cmd musicdl-web.cmd".split()
DOCS = "setup.cmd README.md README.zh-CN.md SECURITY.md".split()
RUNTIME = """
app.py app_update.py bili_index.py cookie_store.py deps.py desktop.py download_paths.py local_library.py
playlists.py requirements.txt resolver.py search_engine.py settings_store.py source_generic.py
source_index.py sources_config.py updater.py native/restore_sdk.py
""".split()
ASSETS = """
index.html app.js cookies.js desktop.js dialogs.js events.js folders.js panels.js parts.js player.js playlists.js
results.js settings.js tasks.js theme-boot.js theme.js contrast.css cookies.css desktop.css
mobile.css panels.css parts.css settings.css style.css themes.css
""".split()
ASSETS += ["soundtrack" + suffix + ext
           for suffix in ("", "-noir", "-ivory", "-ocean", "-forest", "-sunset")
           for ext in (".svg", ".ico")]
BUILD = "native/SoundtrackHost.cs native/AudioSessions.cs native/DesktopGlass.cs native/build.ps1".split()
DEV = BUILD + """
launcher/SoundtrackLauncher.cs launcher/build.ps1
native/build_icon.py export_release.py tests/ui_smoke.py tests/glass_ui.py tests/test_playlist_ui.py
tests/test_playlist_token.py tests/test_track_cache.py tests/test_download_dir.py
""".split()


def doc(name):
    # Local tree keeps docs with the app. Source archives present them at the repository root.
    return APP / name if (APP / name).is_file() else ROOT / name


def export(name, files):
    out = OUT / ("Soundtrack-" + name + ".zip")
    with tempfile.NamedTemporaryFile(dir=OUT, suffix=".tmp", delete=False) as fp:
        temp = Path(fp.name)
    try:
        with ZipFile(temp, "w", ZIP_DEFLATED, compresslevel=9) as z:
            for arc, path in sorted(files.items()):
                if path.is_symlink() or not path.is_file():
                    raise ValueError(f"Missing or linked file: {path}")
                if arc == "README.md":
                    # Keep the Windows package small and compatible with older updaters.
                    # The screenshots and mobile guide live in the full GitHub repository.
                    repo = "C2O4N8/soundtrack-player"
                    page = path.read_text(encoding="utf-8").replace(
                        "docs/images/", f"https://raw.githubusercontent.com/{repo}/main/docs/images/")
                    for guide in ("docs/README.en.md", "android/README.md"):
                        page = page.replace(f'href="{guide}"', f'href="https://github.com/{repo}/blob/main/{guide}"')
                    z.writestr(arc, page.encode("utf-8"))
                else:
                    z.write(path, arc)
        with ZipFile(temp) as z:
            assert not z.testzip() and sorted(z.namelist()) == sorted(files)
        temp.replace(out)
        print(out, len(files), "files", out.stat().st_size, "bytes", sha256(out.read_bytes()).hexdigest())
    finally:
        temp.unlink(missing_ok=True)


def main():
    OUT.mkdir(exist_ok=True)
    common = {name: ROOT / name for name in ROOT_FILES}
    common.update({name: doc(name) for name in DOCS})
    common.update({"webplayer/" + name: APP / name for name in RUNTIME})
    common.update({"webplayer/static/" + name: APP / "static" / name for name in ASSETS})
    source = dict(common)
    source.update({name: doc(name) for name in [".gitignore", "DISTRIBUTION.md"]})
    source.update({"webplayer/" + name: APP / name for name in DEV})
    export("source", source)

    # Compile only the allowlisted sources, never ship a stale host from a running player.
    with tempfile.TemporaryDirectory(dir=OUT) as folder:
        base = Path(folder)
        native = base / "native"
        launcher = base / "launcher"
        native.mkdir()
        launcher.mkdir()
        (base / "static").mkdir()
        for name in BUILD + ["static/" + file for file in ASSETS if file.endswith(".ico")]:
            shutil.copyfile(APP / name, base / name)
        for name in ["Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll"]:
            shutil.copyfile(APP / "native" / name, native / name)
        subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", "build.ps1"], cwd=native, check=True)
        common["webplayer/native/SoundtrackHost.exe"] = native / "SoundtrackHost.exe"
        for name in ["SoundtrackLauncher.cs", "build.ps1"]:
            shutil.copyfile(APP / "launcher" / name, launcher / name)
        shutil.copyfile(APP / "static" / "soundtrack.ico", base / "static" / "soundtrack.ico")
        subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", "build.ps1"], cwd=launcher, check=True)
        common["Soundtrack.exe"] = launcher / "Soundtrack.exe"
        export("Windows-x64", common)


if __name__ == "__main__":
    main()
