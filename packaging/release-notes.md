## v1.2.1 更新

macOS 系统离线版新增「准备 CC Switch 接入」。在面板准备入口后，到 CC Switch 的「设置 → 本地路由 → 连接地址」填 `::1` 并保存。等当前任务结束后重开 Claude Desktop，即可通过本机翻译入口使用中文思考。CC Switch 管理桌面端的网关地址和供应商，地址一致后黄条消失。[设置与恢复直连说明](https://github.com/fanyb/claude-thinking-translation#在-macos-保留翻译并消除-cc-switch-地址告警)

支持提供「连接地址」设置的 CC Switch，路由监听使用默认的 `127.0.0.1:15721`。该连接地址对所有接入 CC Switch 本地路由的应用生效，桌面请求走翻译，其他请求交给 CC Switch。卸载前请先清空连接地址并退出使用翻译的会话。

保留 v1.2.0 的通用思考翻译、Orca 与 cmux 支持。Windows 和 Linux 继续使用原有翻译入口，本次地址告警修复适用于 macOS 系统离线版。

新入口的隔离测试覆盖地址检查、供应商切换时的协议回放、中文流输出与工具回传。此前同一接法在本机消除了 CC Switch 黄条，用 Claude Desktop 自带的引擎通过真实火山 GLM-5.3 验证了中文思考、工具调用和后续回复。尚未完成新入口下的桌面界面与第二家真实供应商验证。

## 选电脑对应的安装包

四个安装包都自带运行环境。安装时用图形界面操作，完成后自动打开「Claude 思考翻译」面板。面板里可以分别开启 Desktop 和 CLI 的翻译、恢复英文或恢复直连。

| 电脑 | 下载文件 | 怎么装 |
| --- | --- | --- |
| Apple 芯片 Mac，macOS 26+ | `Claude-Thinking-Translation-macOS-Apple-Silicon.dmg` | 双击磁盘映像，再打开里面的「安装 Claude 思考翻译」。首次使用请在系统设置的「翻译语言」下载英语（美国）和简体中文。 |
| Windows 10 / 11，x64 | `Claude-Thinking-Translation-Windows-x64-Setup.exe` | 双击安装，保留完成页打开面板的选项。以后从开始菜单搜索 `Claude Thinking Translation`。 |
| Linux，Intel / AMD 64 位 | `Claude-Thinking-Translation-Linux-x86_64.tar.gz` | 解压后打开「安装 Claude 思考翻译」。如果 GNOME 双击未执行，右键选「作为程序运行」。 |
| Linux，ARM64 | `Claude-Thinking-Translation-Linux-aarch64.tar.gz` | 同上。以后从应用菜单搜索「Claude 思考翻译」。 |

macOS 安装包暂无 Apple 公证，Windows 安装包暂无发布者签名。首次打开可能需要确认。Windows 在缺少 Visual C++ 运行库时会从 Microsoft 下载并校验签名。Linux 需要使用 glibc 2.35 或更新版本的桌面发行版。Windows 和 Linux 的中文面板在浏览器中显示，翻译在本机执行。

安装时保留现有 CC Switch 供应商、Claude 官方更新和开发者模式设置。已有旧版需要先从原面板恢复直连、退出相关会话，再卸载后安装新版。

[完整安装与使用说明](https://github.com/fanyb/claude-thinking-translation#下载图形安装包)
