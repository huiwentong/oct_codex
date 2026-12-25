# Maya

根据项目版本选用对应的 Rez 环境，保留指定的插件加载参数。后台批处理前先在同一环境中确认对应版本的批处理入口和脚本依赖。

## Maya 2017
```bat
rez-env maya-2017 oct_maya maya_plugins -- maya
```

## Maya 2019
```bat
rez-env maya-2019 oct_maya maya_plugins -- maya -noAutoloadPlugins
```

## Maya 2024
```bat
rez-env maya-2024 oct_maya oct_maya_toolbox -- maya -noAutoloadPlugins
```
