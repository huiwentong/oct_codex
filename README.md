# 十月文化 OCT Codex 0.0.1

## 启动

Windows x64 制作机需要 Rez 能解析 `python-3.10`、`PySide6`、`requests`、`oct`。请先完全退出原有的 Codex（含系统托盘），统一使用下列命令启动（入口为 `bin\oct-codex.cmd`）。

```bat
rez-env oct_codex-0.0.1 -- oct-codex
```

1. 启动器优先查找本机 OCT 离线版，随后检查 Windows 商店版。自定义目录可通过 OCT_CODEX_APP_ROOT 指向含 app 子目录的安装根目录。
2. 没找到程序时，Qt 窗口显示校验和解压进度。首次安装需要足够的本地空间（建议至少 6 GB）。后台安装器只在 %LOCALAPPDATA%\OCT-Codex\Program 部署 app 和 runtime，不显示安装向导，不创建额外快捷方式，也不安装系统服务。失败不会覆盖现有目录。
3. 启动器自动按 Windows 用户名查询 ShotGrid 并获取可用模型。点击「刷新模型」可重新查询。网关地址为 http://192.168.16.66/v1/models，仅在可信内网使用。HTTP 不加密，密钥和业务数据可能被网络上的其他人读到。模型查询使用 requests 直接访问，超时 10 秒，不跟随重定向。
4. 选择接口返回的模型，再选 Light、Medium 或 High。优先恢复上次模型，其次是列表中的 TokenSwitch/gpt-6.3-astra。两者都不在时需手动选择。思考等级默认 Medium，三个档位分别写入 low、medium、high。实际能力和配额由网关决定。
5. 点击「应用配置并启动」。启动器会再次同步并校验全局规则、加密保存个人密钥、备份原配置并更新 config.toml 和模型目录。若有旧实例，请完全退出后再点启动。安装完成后仍应通过本包入口启动，直接运行应用 exe 会跳过上述步骤。

启动器在完成安装检测后和启动前各同步一次。目标包括当前用户的离线版、个人版、选中的主目录，以及进程、用户和系统级 CODEX_HOME，重复路径只写一次。只同步公司 Markdown，认证和网关配置仅写入启动目标。同步完成后逐文件回读。启动前还会用当前版本的 CLI 在空目录执行 `debug prompt-input`，确认完整公司指令实际进入提示词，失败则回退网关配置并阻止启动。知识主题由模型按任务读取。系统商店入口和直接运行 EXE 会绕过这些检查。

## 配置与安全

- OCT 版的主目录为 %LOCALAPPDATA%\OCT-Codex\home。启动时从 ShotGrid 重新查询密钥并传给子进程。商店版使用其用户级或系统级 CODEX_HOME，未设置时为 %USERPROFILE%\.codex。商店版通过本机认证程序读取加密密钥。
- 启动器通过 FastSg().client 按 USERNAME 匹配 HumanUser.login，读取 sg_api_key。刷新和启动时都会查询，不提供手填入口，也不会用旧密钥或环境变量替代查询结果。
- 用户不存在或密钥为空时，启动器停止启动，删除当前配置目录的 oct.key 并清理 config.toml 中的 OCT 认证设置。请联系管理员配置后点击「刷新模型」。ShotGrid 连接异常时会阻止启动并保留本地配置。
- 旧配置的加密快照位于 oct-gateway-history。桌面启动交接前校验失败时回滚本次修改。启动器不会自动结束原有 Codex 进程。
- 公司知识库维护见 [Knowledge/README.md](Knowledge/README.md)。不要在网络盘、I 盘或 W 盘设置写入目标。

## 管理员部署

首次安装优先读取 `installer/Codex-Win64.zip`，本地缺失时只读访问 `Z:/pipeline_log/resource/codex_install/Codex-Win64.zip`。两处都找不到才报告缺包。两种来源均使用随版本分发的 `installer/Codex-Win64.zip.sha256` 校验，校验失败会停止安装。Git 和 Rez 部署可省略 ZIP，无法访问 Z 盘的机器需将 ZIP 放入 installer 目录。
在本目录运行 `rez-build -i --prefix "%CD%\dist\rez"` 可构建本地仓库。保留公司依赖仓库的搜索路径，将生成的 dist\rez 加入搜索路径。直接使用源码时将 oct_codex 的父目录加入搜索路径。
自检命令 `rez-env oct_codex-0.0.1 -- oct-codex -Check` 检查已安装的 Codex 核心是否加载公司规则，不发送模型请求。测试命令 `rez-env oct_codex-0.0.1 -- python -B tests/test_launch.py` 在源码目录运行，模拟模型接口和桌面交接。
