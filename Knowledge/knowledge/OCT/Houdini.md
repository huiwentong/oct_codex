# Houdini

保留各版本对应的 oct_houdini 包约束。普通任务使用下列环境。

```bat
rez-env oct_houdini-0.0.268 houdini-18.5 -- houdini
rez-env oct_houdini-0.0.268 houdini-20.0 -- houdini
rez-env oct_houdini houdini-20.5 -- houdini
```

## Arnold 材质

制作、修改或检查 Arnold 材质时，在双横线前额外加入 `htoa`。保留目标 Houdini 和 oct_houdini 版本。普通任务无需额外加载 HtoA。

```bat
rez-env oct_houdini-0.0.268 houdini-18.5 htoa -- houdini
rez-env oct_houdini-0.0.268 houdini-20.0 htoa -- houdini
rez-env oct_houdini houdini-20.5 htoa -- houdini
```

后台执行示例（Houdini 20.5，Arnold 材质）。先核对环境，再使用同一包组合运行脚本。其他版本按上述包组合替换。

```bat
rez-env oct_houdini houdini-20.5 htoa -- hython -c "import hou; print(hou.applicationVersionString())"
```

导入 hou 只验证 Houdini Python，还应按任务检查实际需要的 Arnold 节点和插件是否已加载。
