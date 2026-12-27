# 声轨 Android

[下载 APK](https://github.com/C2O4N8/soundtrack-player/releases/latest/download/Soundtrack-Android.apk) · [查看实机截图](../README.md#android)

「声轨 · Soundtrack」源自 [CharlesPikachu 在 musicdl 中发布的 Web 播放器](https://github.com/CharlesPikachu/musicdl/tree/master/examples/claudeai-modern-web-music-player)。本仓库为扩展版另行开发了 Android 原生客户端。

支持 Android 8.0 及以上。APK 内含独立的 Java 搜索与播放解析器，直接访问所选站点，无需运行电脑端或安装 Python。

## 从发现页开始

1. 轻点搜索框下方的站点标签，横滑可查看更多。点「音源」或长按标签可同时勾选多个站点，应用会记住上次选择。首次安装仅启用 B 站。
2. 搜索关键词，或输入 BV 号、带 BV 号的视频链接查看分 P。也可以打开 B 站搜索结果旁的「⋯ → 查看分 P」。BV 查询单独使用 B 站，保留原来的多选偏好。
3. 点一行播放，点「＋」加歌单。在「⋯」菜单里可添加到队列、设为下一首，或为允许下载的内容保存离线副本。顶部下载按钮显示任务和重试入口。
4. 轻点底部播放条展开封面、进度、播放模式和队列。长按歌单可以上移或下移。系统媒体通知支持后台控制。

| 可选来源 | 适用内容 |
| --- | --- |
| B 站 | 视频检索、BV 号、分 P 和平台允许的音频 |
| 网易云音乐、酷狗音乐 | 公开可播曲目 |
| 喜马拉雅、苹果播客 | 免费声音和公开单集 |
| Apple Music、Deezer | 官方试听片段，仅在线播放 |
| 维基共享 | 开放音频和自然录音 |

索引和音频由不同服务提供。搜索到条目后，平台仍可能因授权、地区、网络或接口变化拒绝播放。出现 403 时请遵守平台限制，使用官方渠道。仅收听和保存经授权的内容。移动端不捆绑桌面版 musicdl，支持的来源范围与桌面版不同。

## 本地文件与隐私

「本地音乐」使用系统文件选择器导入音频或音乐子目录。虚拟文件夹只保存分类。移出曲库或删除分类会保留原文件。下载的副本保存在应用私有空间，删除副本会保留歌单中的在线条目。卸载应用或清除数据会清除应用内副本和歌单。

搜索词会发送给所选站点，封面和音频从相应内容服务器加载。搜索历史、最近播放、歌单与偏好保存在设备中，可从发现页清空历史。手机和电脑之间没有自动同步。

## 构建

在仓库根目录配置 JDK 17 的 `JAVA_HOME` 以及含 Platform 35、Build Tools 35.0.0 的 `ANDROID_HOME`。使用 Python 3.10 或更高版本运行 `python android/build.py` 构建调试包。也可以通过 `--tools` 指向 Build Tools 目录，通过 `--platform` 指向 android.jar。

正式构建使用 `python android/build.py --release`。通过本地环境传入 `SOUNDTRACK_KEYSTORE`、`SOUNDTRACK_STORE_PASS` 和可选的 `SOUNDTRACK_KEY_ALIAS`（默认 soundtrack）。密钥库保存在仓库外。构建脚本检查 APK 对齐和签名。升级需沿用签名，并递增清单中的版本号与 versionCode。

「设置 → 声轨软件更新」从 GitHub 获取正式版信息，使用官方摘要校验包。可开启 gh-proxy.com 加速下载。安装需要 Android 系统确认。
