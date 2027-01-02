# 声轨的架构与交付清单

## 一次启动经过哪些模块

| 层 | 文件 | 负责的工作 |
| --- | --- | --- |
| 启动 | `musicdl-desktop.cmd` → `webplayer/desktop.py` 或 `musicdl-web.cmd` → `webplayer/app.py` | 使用项目的 Python 虚拟环境。桌面启动器检查服务，必要时启动，退出时回收自己启动的进程。浏览器版独立运行。 |
| 原生窗口 | `native/SoundtrackHost.cs`、`AudioSessions.cs` | Windows x64 WinForms 承载系统 WebView2，处理窗口控制、选择文件夹、主题图标和音频会话名称。 |
| 界面 | `static/index.html`、CSS、原生 JS | 搜索、筛选、虚拟列表、播放队列、歌词和歌单。HTML Audio 与 Web Audio 在本机播放。页面通过 HTTP 调用后端，SSE 接收搜索结果、解析状态和下载进度。 |
| 本机服务 | `app.py`、`search_engine.py`、`resolver.py` | Flask 只监听 127.0.0.1。端口按 PORT、port.txt 和首次随机选择的顺序确定。维护临时曲目标识和解析队列。 |
| 上游与适配 | `musicdl`、`sources_config.py`、`source_index.py`、`source_generic.py`、`bili_index.py` | 音源配置、索引、详情、分 P。能使用的内容取决于平台授权和上游支持。 |
| 文件与偏好 | `download_paths.py`、`local_library.py`、`playlists.py`、`settings_store.py`、`cookie_store.py` | 保存文件、元数据、歌单、下载目录与可选登录凭证。`deps.py` 检查外部工具，`updater.py` 处理上游版本更新。 |

搜索先返回轻量结果。点击播放或下载时，后端按曲目标识取得可用信息。持久化歌单用保存的条目重建临时标识，单曲下载保持播放队列不变。下载任务创建时固定目标文件夹，同名文件追加序号。默认 `webplayer/downloads/` 会扫描已有音频。自定义目录只登记本应用保存的文件。切换目录不搬动历史文件。

外观、筛选等偏好在当前本机地址的 localStorage 中，换端口会使用另一份偏好。六套配色共用同一图形。磨砂是独立开关。Windows 宿主通过 `native/DesktopGlass.cs` 应用桌面模糊，监听节能和视觉设置变化，前端收到成功消息后才移除不透明背景。EXE 的静态文件图标是星夜紫，运行中的窗口与音频会话采用选定配色。系统固定快捷方式或部分音量面板可能沿用缓存。

## Windows 试用

只发 `Soundtrack-Windows-x64.zip`。它包含根目录 `Soundtrack.exe`、启动脚本、在线安装脚本、Python 业务代码、网页与图标、已编译的原生窗口和说明。首次使用仍需先运行 `setup.cmd` 安装依赖，不能只取其中的 EXE。

1. 在 Windows x64 安装 Python 3.13 x64，确认安装了 Microsoft Edge WebView2 Runtime。完整解压到本人可写的文件夹，建议使用较短路径。
2. 双击 `setup.cmd`。脚本在当前目录建立 `.venv`，从 Python 包索引安装依赖，从 NuGet 下载并核验固定版本的 WebView2 SDK，提取三个 DLL 和对应说明。若桌面组件准备失败，按提示启动浏览器版。
3. 安装完成后可直接双击根目录 `Soundtrack.exe` 打开桌面版，也可双击 `musicdl-desktop.cmd`。浏览器版用 `musicdl-web.cmd`，在浏览器访问控制台打印的地址。可在设置查看缺少的外部工具。两包都没有捆绑 FFmpeg 等第三方工具。
4. 仅使用自己获授权的音频和账号。若要再转发，请发原始压缩包，使用过的目录可能含明文 Cookie、歌单和本地路径。

## GitHub 源码

完整源码由 GitHub 按版本标签提供，包含 `webplayer/`、`android/` 和 `docs/`。桌面导出脚本生成的 `Soundtrack-source.zip` 仅用于 Windows 源码交付，其中包含原生窗口和启动器源码、构建脚本、图标及测试。`setup.cmd` 会在本地编译原生窗口。两份桌面 ZIP 内的首页截图和移动端文档链接指向 GitHub，图片文件只提交到完整源码仓库。

## Android 发布

按仓库的 `android/README.md` 构建签名 APK，沿用旧版签名，递增 versionCode。仅上传校验通过的 `Soundtrack-Android.apk` 和 `Soundtrack-Windows-x64.zip`。密钥、密码文件、测试音频和本地构建目录留在仓库外。APK 内含独立的 Java 解析器，不打包桌面 Python 依赖。

首次公开前逐项检查待提交清单、署名、素材来源和项目自己的 LICENSE。当前没有为本项目代选许可证。安装基线为 musicdl 2.14.2，其随包声明为 Copyright (c) 2018–2026 CharlesPikachu，许可为 [PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/)。保留上游说明，另行核对拟发布代码的授权范围。若后续新增 LICENSE 等文件，请同步加入导出清单。

## 不能随包发送的内容

- `.venv/`、`webview_data/`、`downloads/`、自定义音频目录、`musicdl_outputs/`、`tools/`、旧版 `gui/`、缓存和日志。
- `cookies.json`、`playlists.json`、`library_meta.json`、`settings.json`、`port.txt`、`window_bounds.txt`、临时文件及备份。
- 本机交接记录、私人截图、调试配置、个人路径和凭据。白名单不能识别写进源码的私人信息，发布前仍需复核。

## 后续重新生成

先在 Windows 完成安装。在 `webplayer` 目录运行 `python export_release.py`，两个压缩包会写入该目录的 `dist/`。脚本按固定清单导出，在临时目录重新构建宿主并检查 ZIP 完整性。不会上传、提交或启动播放器。

后端测试在项目虚拟环境中逐个运行 `tests/test_track_cache.py`、`tests/test_download_dir.py` 和 `tests/test_playlist_token.py`。离线界面测试 `tests/ui_smoke.py`、`tests/glass_ui.py`、`tests/test_playlist_ui.py` 和图标生成器 `native/build_icon.py` 还需要开发环境安装 Playwright 及 Chromium。更新图标后运行 `native/build.ps1` 重建。设置 `MUSICDL_AUTO_UPDATE=0` 可在验证时关闭自动更新。
