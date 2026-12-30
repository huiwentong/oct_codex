# 十月文化 OCT Codex 0.0.1

## 启动

Windows x64 制作机需要 Rez 能解析 `python-3.10`、`PySide6`、`requests`、`oct`。请先完全退出原有的 Codex（含系统托盘），统一使用下列命令启动（入口为 `bin\oct-codex.cmd`）。

```bat
rez-env oct_codex-0.0.1 -- oct-codex
```

1. 启动器仅管理 %LOCALAPPDATA%\OCT-Codex\Program，不查询微软商店，不使用个人版或自定义程序目录。每次打开启动器和点击启动时，都会核对 Rez 包指定的发行版本与本地 8 个关键文件的 SHA-256。
2. 首次安装、缺少版本记录、发行版本不一致或关键文件损坏时，启动器在环境检测阶段自动安装或修复。请先退出旧实例并预留至少 6 GB 空间。校验或更新失败时不启动。若选择模型期间发行版本变化，请重开启动器。
3. 启动器自动按 Windows 用户名查询 ShotGrid 并获取可用模型。点击「刷新模型」可重新查询。网关地址为 http://192.168.16.66/v1/models，仅在可信内网使用。HTTP 不加密，密钥和业务数据可能被网络上的其他人读到。模型查询使用 requests 直接访问，超时 10 秒，不跟随重定向。
4. 选择接口返回的模型，再选 Light、Medium 或 High。优先恢复上次模型，其次是列表中的 TokenSwitch/gpt-6.3-astra。两者都不在时需手动选择。思考等级默认 Medium，三个档位分别写入 low、medium、high。实际能力和配额由网关决定。
5. 点击「应用配置并启动」。启动器会再次同步并校验全局规则、加密保存个人密钥、备份原配置并更新 config.toml 和模型目录。若有旧实例，请完全退出后再点启动。安装完成后仍应通过本包入口启动，直接运行应用 exe 会跳过上述步骤。

环境检测和启动前各同步一次企业知识库，仅写入企业版 home。启动前用离线 CLI 在空目录执行 `debug prompt-input`，确认公司规则已加载。失败时回退网关配置。直接运行桌面 EXE 会跳过启动器检查。

## 使用个人订阅

完全退出 OCT Codex（含托盘），在启动器中点击「清理公司网关配置」并确认。即使未获取到公司模型，也可以使用这个按钮。启动器会移除企业版 home 中的 OCT 提供商、网关地址、关联模型设置和活动密钥文件 `oct.key`，随后打开 Codex。按客户端提示使用自己的 ChatGPT 账户登录。登录需要网络可访问官方服务，使用前请确认公司允许将相关数据发送到外部服务。

清理操作保留 AGENTS.md、知识库、项目设置、会话、已有登录状态和以往的加密备份，不修改系统环境变量或 ShotGrid 中的密钥。启动器仍会在环境检测时正常同步知识库，并在启动前验证公司规则。配置验证或桌面启动交接失败时回退本次切换。

下次打开启动器后，点击「使用个人订阅启动」即可继续使用。个人模式不自动查询 ShotGrid。要恢复内网网关，请点击「获取公司模型」，选择模型后点击「应用配置并启动」。

## 配置与安全

- 企业版主目录为 %LOCALAPPDATA%\OCT-Codex\home。每次启动重新查询 ShotGrid 密钥，更新模型、网关配置和模型目录，关闭客户端更新检查及网页搜索。保留项目设置、会话、Profile 与 Work。
- 启动器通过 FastSg().client 按 USERNAME 匹配 HumanUser.login，读取 sg_api_key。刷新和启动时都会查询，不提供手填入口，也不会用旧密钥或环境变量替代查询结果。
- 用户不存在或密钥为空时，启动器停止启动，删除当前配置目录的 oct.key 并清理 config.toml 中的 OCT 认证设置。请联系管理员配置后点击「刷新模型」。ShotGrid 连接异常时会阻止启动并保留本地配置。
- 旧配置的加密快照位于 oct-gateway-history。桌面启动交接前校验失败时回滚本次修改。启动器不会自动结束原有 Codex 进程。
- 公司知识库维护见 [Knowledge/README.md](Knowledge/README.md)。不要在网络盘、I 盘或 W 盘设置写入目标。

## 管理员部署
发行版本由当前 Rez 包的 `installer/Codex-Win64.zip.sha256` 指定。更换 ZIP 时必须同步发布对应校验文件和启动器配置。启动器不会查询其他 Rez 版本。校验文件无效或不可读时禁止启动。相同版本不下载 ZIP。新装或更新时优先读取 `installer/Codex-Win64.zip`，缺失时只读访问 `Z:/pipeline_log/resource/codex_install/Codex-Win64.zip`。两种来源均须通过同一校验。已有 ZIP 校验失败时停止。

安装时在本地临时目录解压并逐文件对照 payload.sha256 校验，写入 Program/version.json 后切换目录。旧版没有记录时会重新安装一次。切换后校验失败时尝试还原旧目录。上一次安装保留在 Program.previous，更早的备份保留在 oct-backup-*。备份会占用额外空间，请按需清理。
在本目录运行 `rez-build -i --prefix "%CD%\dist\rez"` 可构建本地仓库。保留公司依赖仓库的搜索路径，将生成的 dist\rez 加入搜索路径。直接使用源码时将 oct_codex 的父目录加入搜索路径。
自检命令 `rez-env oct_codex-0.0.1 -- oct-codex -Check` 检查已安装的 Codex 核心是否加载公司规则，不发送模型请求。测试命令 `rez-env oct_codex-0.0.1 -- python -B tests/test_launch.py` 在源码目录运行，模拟模型接口和桌面交接。
