# 声轨 · Soundtrack 扩展版使用指南

[返回首页](README.md) · [下载正式版](https://github.com/C2O4N8/soundtrack-player/releases/latest) · [Android 使用与构建](https://github.com/C2O4N8/soundtrack-player/blob/main/android/README.md)

「声轨 · Soundtrack」的原作者是 [CharlesPikachu](https://github.com/CharlesPikachu)。[musicdl](https://github.com/CharlesPikachu/musicdl) 中的[原版 Web 播放器](https://github.com/CharlesPikachu/musicdl/tree/master/examples/claudeai-modern-web-music-player)已支持多音源搜索、播放、同步歌词、频谱和下载。可查阅[原始提交](https://github.com/CharlesPikachu/musicdl/commit/7f7ec14f0b1a2360316721efd4ed0c2b1d30b072)。

本指南介绍本仓库维护的非官方扩展版。Windows 版在原有 Web 播放器上增加了桌面窗口、歌单管理、虚拟文件夹和 B 站分 P 等功能，仍可用浏览器打开。Android 原生客户端及其音源适配器由本仓库另行实现。

## 声轨 v0.3.0

- **选音源**　新安装默认仅开启 B 站。Windows 点搜索框下方的「＋ 选音源」，按名称查找并启用其他来源。Android 点标签切换单站，点「音源」勾选多站，点「应用」保存。
- **排歌单**　Windows 在「播放列表」拖动歌单左侧的三横线，松开保存，拖动中按 Esc 取消。也可单击三横线选择移动位置，或聚焦后按 ↑、↓、Home、End。手机长按歌单调整位置。
- **整理文件**　Windows 悬停或聚焦已下载曲目，选择添加至播放列表、加入队列、下一首播放或放入虚拟文件夹。分类记录保存在本机，原文件位置保持不变。
- **手机播放**　Android 8.0 以上可安装 `Soundtrack-Android.apk`，在「发现」搜索或输入 BV 号查看分 P。应用支持导入音频或文件夹、最近播放、后台播放、离线任务、队列和六套配色。两端曲库分别保存在各自设备。
- **软件更新**　「声轨软件更新」从 GitHub 检查新版，可选 gh-proxy.com 加速下载。Windows 安装版校验通过后，下次启动覆盖程序文件，保留用户数据。源码目录使用 Git 更新，Android 需在系统安装界面确认。「musicdl 解析组件」单独更新桌面 Python 依赖。

以下安装、性能和账号管理说明适用于 Windows。

## Windows 安装与启动

1. 完整解压到可写的本机目录。建议使用 Python 3.13 x64。桌面窗口使用系统的 Microsoft Edge WebView2 Runtime。
2. 首次联网运行 `setup.cmd`，等待安装完成。它会建立项目专用的 `.venv`、安装 Python 依赖并核验 WebView2 SDK。源码版还会编译原生窗口。
3. 安装包用户双击根目录的 `Soundtrack.exe`。也可运行 `musicdl-desktop.cmd`，或用 `musicdl-web.cmd` 在浏览器访问控制台打印的地址。不要直接运行 `SoundtrackHost.exe`。
4. 在「设置 → 下载位置」选已有文件夹，保存后新任务按来源分目录保存。也可在「已下载 → 更改位置」进入。歌单在线条目右侧的向下箭头可保存有权下载的内容。修改位置不会搬动旧文件。

安装时采用 musicdl 2.14.2，上游包随附的许可为 [PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/)，Copyright (c) 2018–2026 CharlesPikachu。启动后的上游自动更新可在设置中关闭。部分功能另需外部工具，可在设置中查看依赖状态。

服务只监听本机。默认曲库位于 `webplayer/downloads/`，曲库元数据、歌单、设置和可选 Cookie 保存在 `webplayer/` 中的 `library_meta.json`、`playlists.json`、`settings.json` 和 `cookies.json`。不要分享用过的目录。

在「已下载」点曲目旁边的 ＋，选择已有播放列表，或新建列表并加入。加入不会切歌，也不会复制文件。相同的文件不能重复加入同一个列表。移出曲目或删除歌单会保留本地文件。手动删除原文件后，歌单会标为「文件缺失」，整单播放时自动跳过。

## 低内存 / 低渲染压力架构

前端保持**零框架原生 JS**（无 React/Vue、无构建链）；桌面端只复用系统 WebView2。针对渲染和内存做了分片与裁剪：

- 搜索结果、队列、已下载和歌单详情仅渲染视区附近的行。滚动时释放远处节点，播放顺序和完整筛选数据保留。搜索和解析消息按帧合并。
- 暂停、页面隐藏或启用减少动态效果时，频谱停止绘制。打开歌词面板时才加载歌词。桌面启动器默认使用软件渲染来降低 GPU 内存开销。如需由 WebView2 选择硬件加速，可在启动前设置环境变量 `SOUNDTRACK_SOFTWARE_RENDERING=0`。
- **B 站分 P 按需渲染**：每次只渲染 **24 张分 P 卡片**，「加载更多分P」按需追加；收起面板直接销毁卡片 DOM；同一时间只保留一个展开面板；分 P 数据缓存最多 6 个视频，新搜索清空。
- **缓存有界**：搜索缓存只记录参与过本次搜索的源（不再保留第二份 payload 数组）；新搜索会释放上一轮未被队列/当前曲目引用的 `catalog` 曲目。
- **配色同步更新 CSS 变量、侧栏标识、标签页和桌面窗口图标**，不重新渲染组件；默认 `aurora` 保持轻量外观，只有开启「磨砂玻璃效果」时会在几个大面板上使用 `backdrop-filter` 模糊，GPU 占用会略高。
- 页面每两分钟刷新当前结果、分 P 和播放队列的曲目标识。注册或刷新时，服务端每分钟至多清理一次，回收 45 分钟未访问的条目。超过 3,000 条时缩短到 12 分钟，正在解析的条目保留。页面长时间冻结后可能需要重新搜索。
- 后端解析使用后台工作线程（环境变量 `MUSICDL_RESOLVE_WORKERS` 可调）与用户点播优先线程；新搜索会丢弃旧的后台待解析队列。

## 主要功能

- **索引搜索 + 后台动态解析**：搜索只取索引元数据、快速返回；后台持续解析并通过 SSE 实时同步格式/大小/状态。点播未解析曲目会优先解析，失败可重试；连续失败自动跳最多 3 首；单首点播只把这一首加入队列，不再把整页结果塞入队列。
- **多音乐源**：可在设置中启用 / 停用 musicdl 提供的音乐源；默认只启用 B 站音频。支持索引模式的源会在设置里带「索引」标记，并受统一的「默认使用索引搜索」开关控制；每源结果数 / 索引条数由一个滑块统一设置（5–200）。
- **筛选记忆**：顶部源筛选芯片开关保存在 localStorage，刷新或重开窗口后保留。
- **外观**提供星夜紫、经典黑、经典白、深海蓝、森野绿和落日橙六套配色。打开「磨砂玻璃」可保留配色并透出桌面和其他窗口。拖动「背景透明度」（20% 至 100%）即时预览，100% 会去掉主背景的着色层，控件仍有底色。文字可随配色或固定为深色、浅色。原磨砂玻璃预设会自动转为经典白并开启磨砂。按 `/` 可聚焦搜索框。
  - 「玻璃参数（高级）」提供着色深度、亮度层、面板饱和度、高光边强度、阴影强度和加强模糊。可逐项重置或恢复全部玻璃默认值。额外模糊和饱和度只处理抽屉、歌词与弹窗中的应用画面，窗口背后的模糊由 Windows 负责。
  - Windows 11 使用亚克力背景，Windows 10 尝试系统模糊。节能、关闭透明效果、高对比度或远程桌面下自动改用主题背景，保留偏好。若一直看不到桌面，请检查「设置 → 系统 → 电源和电池 → 节能模式 → 始终使用节能模式」和「设置 → 辅助功能 → 视觉效果 → 透明效果」。播放器不会改动系统开关。浏览器版保留页内磨砂。
- **账号登录 / Cookie 管理（可选）**：侧栏 **账号管理** 或 设置 → 账号登录 / Cookie 打开管理页，列出所有可用源。**默认不保存任何 Cookie，仅使用 musicdl 公开提供的接口**；需要时可由你为单个源打开官网登录并保存自己的合法 Cookie（支持浏览器请求头、JSON 对象、Netscape cookies.txt 格式）。保存后不回显完整值（仅显示名称、数量、更新时间），可随时清除。详细风险见 [SECURITY.md](SECURITY.md)。
- **播放器**：点单首（▶ 或双击）只加入这一首；「播放全部 / 随机播放」批量入队。支持队列、上一首/下一首、顺序/列表循环/单曲循环/随机、进度、音量、频谱、歌词、MediaSession、快捷键。
- **B 站分 P**：仅真正的多 P 视频显示下拉箭头；父行显示全部分 P 总时长与 `N P`；面板支持横排（深色细滚动条 + 滚轮横滚 + 按住拖动）、网格、竖排并记住布局；每个分 P 是可单独播放、加入播放列表、下一首播放、下载、单曲循环的独立曲目；分 P 操作按钮悬停显示。
- **下载与曲库**：后台分块下载与实时进度；本地曲库播放、删除。
- **依赖自检与更新**：设置里展示 musicdl 可能用到的外部工具是否就绪；「musicdl 解析组件」只处理 musicdl 包本身，不覆盖本项目的前端修改，并在安装后验证导入、失败自动回滚。

## Cookie 使用风险与隐私说明

启用 Cookie 功能前请阅读完整 [SECURITY.md](SECURITY.md)，要点：

- **Cookie 等同于账号登录凭证**：泄露可能导致账号被他人登录、资料泄露或被平台风控/限制。请只在**本机可信环境**使用，优先使用专门的小号或低权限账号，不要在公共电脑保存。
- Cookie 以**明文 JSON** 保存在本机 `webplayer/cookies.json`；只有对应源的 musicdl 请求会携带它。程序不会上传、不写入日志、不在页面/接口回显完整值（只显示名称、数量与更新时间）。
- `cookies.json`、`settings.json`、`webview_data/`、日志、下载等运行期文件已加入 `.gitignore`；**不要**强制加入 Git，也不要在截图、Issue 或聊天中分享 Cookie 内容。
- 用完后在 **🔑 Cookie** 页面点「清除」，或关闭程序后删除 `webplayer/cookies.json`（清空全部源）。Cookie 过期、退出登录或改密后需要重新获取。
- 自动化请求可能触发平台验证或限流，请遵守各平台服务条款与当地法律；本功能按「现状」提供，仅供个人学习研究，因使用造成的账号、数据或平台风险由使用者自行承担。

## 使用边界与致谢

- **不绕过付费 / 会员 / DRM**：本项目尊重版权与平台授权机制，不提供绕过付费墙或数字版权保护的能力。登录 Cookie 仅用于让你以自己合法账号的身份使用 musicdl 已支持的接口；各源能搜索或播放什么内容，完全由平台授权与 musicdl 上游实现决定。以 Apple Music 为例，未配置会员 Cookie 时 musicdl 公开接口只返回官方 preview 试听片段；完整曲目请使用官方客户端或已授权的会员账号收听。请支持正版音乐。
- **上游接口变动**：各平台接口与 musicdl 的适配由上游维护，部分源或曲目可能因平台调整、地区或账号权限而暂时不可用；本项目不保证所有源始终可用，也不对上游接口的可用性作任何承诺。
- **署名与许可**　原版声轨 Web 播放器和 musicdl 的上游代码保留原作者及贡献者的版权声明。修改或分发前请阅读并遵守上游许可证，保留原作者署名及原版链接。
- **仅供个人学习研究**：请勿将本项目用于商业侵权、批量抓取或违反平台规则的行为。

## 桌面端目录结构（webplayer）

```
app.py              Flask 路由 / 搜索 SSE / 播放代理 / 下载 / 分P与Cookie API
desktop.py          独立桌面窗口启动器（拉起原生宿主 SoundtrackHost.exe 与本地服务）
native/             C# 宿主与音频会话、SDK 恢复和编译脚本（源码版）
search_engine.py    客户端管理、曲目注册表、索引搜索流（基于 musicdl）
resolver.py         后台解析队列、优先级、SSE、清空旧任务
bili_index.py       B 站索引 / 分P解析 / 父行总时长
source_index.py     索引桩与解析顺序
source_generic.py   通用单曲源元数据提取
cookie_store.py     本地 Cookie 解析/保存/状态（不回显值）
settings_store.py / local_library.py / playlists.py / updater.py / deps.py
static/app.js       应用壳、筛选记忆、搜索
static/results.js   数据驱动结果列表 / 虚拟滚动 / 事件委托
static/events.js    SSE 更新、解析等待与重试
static/player.js    队列、播放、循环、快捷键
static/parts.js     分P面板、24 张分片、横排滚轮/拖动
native/DesktopGlass.cs  桌面模糊、节能通知与主题背景回退
static/theme.js     六套配色和独立磨砂开关，static/theme-boot.js 首屏主题恢复
static/cookies.js   Cookie 管理页
static/desktop.js   桌面窗口无边框标题栏与窗口按钮（chrome.webview.postMessage）
static/contrast.css 经典白和控件对比度适配
static/themes.css / cookies.css / desktop.css
SECURITY.md         Cookie 使用风险与隐私说明
```

再次感谢 [CharlesPikachu/musicdl](https://github.com/CharlesPikachu/musicdl) 及所有贡献者。本项目仅供个人学习研究使用。
