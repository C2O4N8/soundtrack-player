# 声轨 Android

Android 8.0+，使用系统文件选择器、MediaPlayer、MediaSession 与原生对话框。选择文件夹时请授权音乐子目录。移出曲库或虚拟文件夹会保留原始文件。默认在线入口为 B 站官方搜索。手机本地播放不需要电脑。桌面端的 Python 解析和在线下载功能没有打入 APK。

在仓库根目录配置 JDK 17 的 `JAVA_HOME` 以及含 Platform 35、Build Tools 35.0.0 的 `ANDROID_HOME`。使用 Python 3.10 或更高版本运行 `python android/build.py` 构建调试包。也可以通过 `--tools` 指向 Build Tools 目录，通过 `--platform` 指向 android.jar。

正式构建使用 `python android/build.py --release`。通过本地环境传入 `SOUNDTRACK_KEYSTORE`、`SOUNDTRACK_STORE_PASS` 和可选的 `SOUNDTRACK_KEY_ALIAS`（默认 soundtrack）。密钥库保存在仓库外。构建脚本检查 APK 对齐和签名。升级需沿用签名，并递增清单中的版本号与 versionCode。

「设置 → 声轨软件更新」从 GitHub 获取正式版信息，使用官方摘要校验包。可开启 gh-proxy.com 加速下载。安装需要 Android 系统确认。
