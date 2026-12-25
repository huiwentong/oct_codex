# Katana 和 Nuke

## Katana

按项目版本选择命令。Katana 4.5v4 和 7.5v2 分别使用指定的 KtoA 版本。

```bat
rez-env katana-3.5v2 oct_katana -- katanaBin
rez-env katana-4.0v5 oct_katana -- katanaBin
rez-env katana-4.5v4 ktoa-4.1.1.0 oct_katana -- katanaBin
rez-env katana-7.5v2 ktoa-4.3.7.1 oct_katana -- katanaBin
```

## Nuke

保留各版本的插件包顺序和 nukex 入口。

```bat
rez-env nuke-12.2v2 oct_nuke nuke_plugins -- nukex
rez-env nuke-14.1v8 oct_nuke nuke_plugins -- nukex
rez-env nuke-16.1v1 nuke_plugins oct_nuke -- nukex
```
