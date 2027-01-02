<p align="center">
  <img src="webplayer/static/soundtrack.svg" width="88" height="88" alt="声轨图标">
</p>

<h1 align="center">声轨 · Soundtrack 扩展版</h1>

<p align="center">
  原作者 <a href="https://github.com/CharlesPikachu"><strong>CharlesPikachu</strong></a>
  &nbsp; · &nbsp; <a href="https://github.com/CharlesPikachu/musicdl/tree/master/examples/claudeai-modern-web-music-player">声轨 Web 原版</a>
  &nbsp; · &nbsp; <a href="https://github.com/CharlesPikachu/musicdl">musicdl 原仓库</a>
</p>

<p align="center">在电脑和手机上搜索声音，把在线收藏和本地音乐放进同一张歌单。</p>

<p align="center">
  <a href="https://github.com/C2O4N8/soundtrack-player/releases/latest/download/Soundtrack-Windows-x64.zip"><strong>下载 Windows x64</strong></a>
  &nbsp; · &nbsp;
  <a href="https://github.com/C2O4N8/soundtrack-player/releases/latest/download/Soundtrack-Android.apk"><strong>下载 Android APK</strong></a>
  &nbsp; · &nbsp;
  <a href="https://github.com/C2O4N8/soundtrack-player/releases/latest">更新记录</a>
</p>
<p align="center">
  <a href="README.zh-CN.md">使用指南</a>　<a href="android/README.md">Android 构建</a>　<a href="docs/README.en.md">English</a>
</p>

![Windows 桌面版，多音源搜索、曲目操作与底部播放栏](docs/images/windows-search.png)

## Windows

按 <kbd>/</kbd> 开始搜索。第一次打开时只启用 B 站，点搜索框下的 **＋ 选音源**，按名称查找其他站点，勾选后保存。点播只把选中的一首放进队列，多 P 视频还可以展开单独选集。

| 想做什么 | 怎么操作 |
| --- | --- |
| 调整歌单次序 | 在「播放列表」拖动左侧三横线，松开保存。单击可选上移、下移或移到两端。 |
| 用键盘排序 | 聚焦三横线后按 <kbd>↑</kbd>、<kbd>↓</kbd>、<kbd>Home</kbd> 或 <kbd>End</kbd>。拖动中按 <kbd>Esc</kbd> 取消。 |
| 安排下一首 | 在搜索结果或「已下载」悬停曲目，选择下一首播放、加入队列或加歌单。 |
| 整理下载 | 在「已下载」新建虚拟文件夹，按场景分类，原文件留在原处。 |
| 换个样子 | 在「外观」挑选六套配色。Windows 源码版的「磨砂玻璃」可透出后方窗口，支持调节背景透明度和文字明暗。 |

<details>
<summary>查看拖动歌单时的界面</summary>

![拖动沿海公路歌单的三横线调整位置](docs/images/windows-playlists.png)

</details>

## Android

<p align="center">
  <img src="docs/images/android-home.png" width="32%" alt="发现页与本地曲库">
  <img src="docs/images/android-sources.png" width="32%" alt="同时勾选多个音源">
  <img src="docs/images/android-player.png" width="32%" alt="展开播放器与播放队列">
</p>

**发现**　轻点标签切换站点，点「音源」可以多选。输入 BV 号查看分 P，点曲目播放，点 ＋ 加入歌单。APK 内置原生搜索和播放解析器，手机可以独立使用。

**本地音乐**　导入文件或音乐目录，用虚拟文件夹整理。保存获授权的离线副本后，可以从下载任务查看进度。长按歌单可调顺序，轻点底部播放条可展开封面、进度和播放模式。

**八个可选来源**　B 站、网易云音乐、酷狗音乐、喜马拉雅、苹果播客、维基共享、Apple Music 和 Deezer。后两者只提供官方试听。站点能返回搜索结果时，音频仍可能因授权、地区、网络或服务变化无法播放。

<sub>以上为实际界面截图，使用演示曲库和测试数据。两端的歌单和播放记录分别保存在本机。</sub>

## 安装与更新

| 平台 | 第一次使用 | 后续升级 |
| --- | --- | --- |
| Windows x64 | 准备 Python 3.13 x64 和 WebView2，完整解压 ZIP，联网运行 `setup.cmd`，完成后打开 `Soundtrack.exe`。 | 在「设置 → 声轨软件更新」下载并校验，重启应用更新。源码目录用 Git 更新。 |
| Android 8.0 及以上 | 下载并安装 `Soundtrack-Android.apk`，按系统提示确认。 | 在「设置 → 声轨软件更新」检查新版，确认覆盖安装即可。 |

软件更新使用 GitHub Releases，下载可选 gh-proxy.com 加速。Windows 里的「musicdl 解析组件」只更新底层 Python 依赖。

## 原作与本仓库的改动

**CharlesPikachu** 在 musicdl 仓库中发布了[「声轨 · Soundtrack」Web 播放器](https://github.com/CharlesPikachu/musicdl/tree/master/examples/claudeai-modern-web-music-player)。[原版](https://github.com/CharlesPikachu/musicdl/commit/7f7ec14f0b1a2360316721efd4ed0c2b1d30b072)就已提供多音源搜索、在线播放、同步歌词、频谱和下载功能。感谢原作者和 musicdl 贡献者。

本仓库维护非官方扩展版。Windows 版沿用原作名称和 Web 播放器，在此基础上增加桌面窗口、歌单管理、虚拟文件夹和 B 站分 P 等功能。Android 原生客户端及其音源适配器由本仓库另行实现。上方下载链接指向本仓库的发行包。

## 使用与隐私

请遵守[上游使用说明](https://pypi.org/project/musicdl/2.14.2/)和各平台规则，仅收听和保存获授权的内容。

Windows 的登录 Cookie 可选，启用后以明文保存在本机。请勿分享使用过的安装目录。详见[安全与隐私说明](SECURITY.md)。
