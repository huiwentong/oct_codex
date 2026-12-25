# 十月文化 Codex 知识库维护

## 修改规则

- 用 UTF-8 编辑本目录的 AGENTS.md。全员必须遵守的规则放在这里，保持简短。
- 修改 knowledge/OCT/ 中对应的 Markdown 文件。新增主题时，将文件直接放在该目录，并在 AGENTS.md 的表格中加入匹配的相对路径。不要写入个人密钥、账号或密码。
- 双击 BuildMD.cmd 在本目录旁生成 OCT-Codex-MD.zip。它只打包安装脚本、规则、知识文档和本说明，不包含 Codex 程序。完整离线包由 CodexOffline/build.py 从同一目录打包。
- 通过 oct_codex 的 bin 入口启动时，每次都会从当前 Rez 包的 Knowledge 目录同步到本地。只需更新包内源文件，再完全退出 Codex 并从该入口启动。单独分发的 ZIP 仍需解压后运行 InstallMD.cmd。移除旧主题时同时移除索引引用，安装器不会删除本机旧主题文件。
- 网络路径、I 盘和 W 盘均为只读。允许查看、搜索、读取和复制到本地，禁止修改或写回。文档安装目标和打包输出必须位于本地固定磁盘，避免使用链接目录。

## 安装和更新

1. 解压全部文件，双击 InstallMD.cmd。默认同步到离线版 %LOCALAPPDATA%\OCT-Codex\home、个人版 %USERPROFILE%\.codex 和进程、用户、系统各级配置的本地 CODEX_HOME。重复路径只写一次，任一路径不符合本地写入要求则停止。
2. 安装器把 AGENTS.md 合并到全局指令文件的 OCT-CULTURE 标记区。已有非空 AGENTS.override.md 时，两份文件都会合并。只在标记外编写个人指令。知识主题安装到 knowledge/OCT/。改动前已有的文件会备份到 oct-md-backups 下。无需导入 API Key，模型、配置文件、快捷方式和项目文件均不变。
3. 重开 Codex 并新建会话。可提问“不要运行命令，请按公司规范列出 Houdini 20.5 制作 Arnold 材质的 Rez 启动命令，以及缺少 Python 依赖时的处理方式”。应看到 htoa 和缺包立即停止的规则。
4. 回退文档时，从对应时间戳的备份目录按相对路径恢复原文件。首次安装前不存在的文件没有旧副本。移除公司规则时仅移除全局指令内 OCT-CULTURE 开始与结束标记及其间内容，保留个人内容。Gateway 的 Restore.cmd 只恢复网关配置和密钥。

这些是给模型的文字指导，不能替代网络隔离或操作系统权限控制。
