"""Restore the pinned x64 WebView2 SDK files from NuGet or a local .nupkg."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile
import sys

NATIVE = Path(__file__).resolve().parent
VERSION = "1.0.3856.49"
URL = (f"https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/{VERSION}/"
       f"microsoft.web.webview2.{VERSION}.nupkg")
PACKAGE_HASH = "bc0f76eb911b569838dc4aa8f8d325269b966bedb592863d26211aef3a099f1a"
FILES = {
    "lib/net462/Microsoft.Web.WebView2.Core.dll":
        "8219a3135436c147f8eb02fb831e99596103eebc18b6d7b794ca93f4c67018a2",
    "lib/net462/Microsoft.Web.WebView2.WinForms.dll":
        "c48f8d729dc531288d2c53a6241effe7922ed1b947850b2442008a945c098c48",
    "runtimes/win-x64/native/WebView2Loader.dll":
        "eb5335edeaa6f2122c044e82aab2351dc8c9b4e0fe5e578c71922fb61be285e7",
    "LICENSE.txt": "0af8f1b807512aae39c2ac1aa4d0cae65cabecb6fd554b8439a5162a0d6eca55",
    "NOTICE.txt": "106423785c5b7eba0a8e61d1837f2132e9c828e20ad530f565d981c1df60dd90",
}


def restore(package=None):
    missing = {}
    for member, digest in FILES.items():
        name = "WebView2-" + member if member.endswith(".txt") else Path(member).name
        target = NATIVE / name
        if not target.is_file() or sha256(target.read_bytes()).hexdigest() != digest:
            missing[member] = target
    if not missing:
        return

    if package:
        data = Path(package).read_bytes()
    else:
        print(f"正在从 NuGet 下载 Microsoft.Web.WebView2 {VERSION}...", flush=True)
        with urlopen(URL, timeout=90) as response:
            data = response.read(16 * 1024 * 1024)
    if sha256(data).hexdigest() != PACKAGE_HASH:
        raise ValueError("NuGet 包 SHA256 不匹配，已停止安装。")

    with ZipFile(BytesIO(data)) as archive:
        for member, target in missing.items():
            content = archive.read(member)
            if sha256(content).hexdigest() != FILES[member]:
                raise ValueError(f"{target.name} SHA256 不匹配。")
            temp = NamedTemporaryFile(dir=NATIVE, suffix=".tmp", delete=False)
            try:
                with temp:
                    temp.write(content)
                Path(temp.name).replace(target)
            finally:
                Path(temp.name).unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        restore(*sys.argv[1:])
    except (OSError, ValueError, BadZipFile) as exc:
        sys.exit(f"WebView2 SDK 安装失败。{exc}")
    print(f"WebView2 SDK {VERSION} 文件校验通过。")
