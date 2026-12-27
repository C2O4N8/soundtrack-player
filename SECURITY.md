# Cookie 使用风险与隐私说明 / Cookie Security & Privacy

「声轨 · Soundtrack」原版 Web 播放器由 CharlesPikachu 发布在 [musicdl 仓库](https://github.com/CharlesPikachu/musicdl/tree/master/examples/claudeai-modern-web-music-player)。以下说明适用于本仓库维护的非官方扩展版中的 Windows 桌面和浏览器界面。

桌面端默认只调用 musicdl 提供的公开接口，**不内置、不要求任何账号 Cookie**。Cookie 登录是可选功能，仅用于让你以自己的合法账号使用上游已支持的接口。使用前请确认你已阅读并遵守 musicdl 上游说明、各平台服务条款与当地法律。

## 中文说明

### 1. Cookie 等同于账号登录凭证

- Cookie 可以让持有者以你的账号身份访问平台，**敏感程度等同于密码**。
- 把 Cookie 粘贴到第三方工具、截图、聊天软件、Issue、网盘或公开仓库，都可能导致账号被他人登录、资料被查看或账号被滥用。
- 请只在**本机可信环境**使用；建议使用**专门的小号或低权限账号**，不要在保存重要资料、付费订阅或与其它账号共用密码的主账号上使用。

### 2. 本程序如何保存和使用 Cookie

- Cookie 以**明文 JSON**保存在本机 `webplayer/cookies.json`，由 `cookie_store.py` 管理；程序会尽力收紧文件权限，但并非在所有系统上都加密。
- 保存后，只有对应源的 musicdl 客户端在发起搜索、解析或下载请求时会携带这份 Cookie，以便该源识别你的登录状态。Cookie 会经由本机网络发送给对应平台，这是使用该功能的必要条件。
- 程序**不会**把 Cookie 上传到本项目作者的服务器、不会写入日志、不会放进播放列表/曲库/搜索历史，也不会通过接口回显完整值；管理页只显示名称、数量和更新时间。
- `cookies.json`、`webview_data/`、`settings.json`、日志等运行期文件已写入 `.gitignore`；打包/上传 GitHub 前请自行确认它们没有被强制加入版本控制。

### 3. 使用风险与边界

- **账号安全**：Cookie 泄露可能造成账号被盗、资料泄露或财产损失。
- **平台风控**：自动化请求、异常 IP 或频繁访问可能触发验证码、限流或账号限制；请遵守对应平台规则。
- **有效性**：Cookie 会过期或在退出登录/改密后失效，需重新获取；各源能访问哪些内容取决于平台授权和 musicdl 上游实现。
- **不绕过授权**：本功能不用于、也不提供绕过付费墙、会员权限或数字版权保护（DRM）的能力。请通过官方客户端或已授权账号收听完整内容，支持正版音乐。
- **使用范围**：仅供个人学习研究，不得用于商业侵权、批量爬取或违反平台规则的行为。

### 4. 如何降低风险 / 清理 Cookie

- 优先使用小号；只在需要时临时保存，用完即清。
- 打开顶部 **🔑 Cookie** 页面（或 设置 → 账号登录 / Cookie → 打开 Cookie 管理页），点「清除」删除对应源 Cookie；也可以关闭程序后直接删除 `webplayer/cookies.json`（清空所有源）。
- 在公共电脑或共享环境中**不要保存 Cookie**；离开前清除并退出平台登录。
- 定期检查账号登录设备；发现异常立即在平台端退出所有设备并修改密码。
- 发布截图、日志或 Issue 前检查是否包含 Cookie、个人信息或 `cookies.json` 内容。

### 5. 免责声明

Cookie 功能按「现状」提供，不保证任何源长期可用或账号绝对安全。使用即表示你理解并自行承担上述风险；因泄露、账号限制、数据丢失或平台纠纷造成的损失由使用者自行负责。

## English summary

- CharlesPikachu published the [original Soundtrack web player](https://github.com/CharlesPikachu/musicdl/tree/master/examples/claudeai-modern-web-music-player) in musicdl. This notice covers the Windows and browser interfaces of this repository’s unofficial extension. Please respect upstream documentation and platform terms.
- Cookies are **login credentials**. Never share them, post screenshots of them, or commit `webplayer/cookies.json` to GitHub.
- Cookies are stored locally in **plaintext JSON** at `webplayer/cookies.json` and only sent to the matching platform through musicdl requests. The UI never echoes full cookie values.
- Use a throwaway/low-privilege account. Automated requests may trigger verification or limits. This project does not bypass paywalls, membership entitlements or DRM; use official apps or authorised accounts for full content and support legitimate music.
- Clear cookies from the **🔑 Cookie** page or delete `webplayer/cookies.json`. Runtime files are excluded by `.gitignore`.
- Provided as-is for personal study; you bear all risk of account compromise, restrictions or data loss.
