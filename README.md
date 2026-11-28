# SDGO to Capsule Arena Exporter

把本地《SD 敢达 Online》客户端里的贴图和音频转换成 Minecraft 资源包，也可以为 [Capsule Arena Combat Port](https://github.com/crabsatellite/CapsuleArenaCombatPort) 打包已经整理好的外部内容。

《SD 敢达 Online》运营期间，玩家可以公开下载游戏客户端。本文以 B 站 UP 主屮仔丿发布的社区整合版 **SDGO Ultimate Repack v1.2** 为例。内置索引已经对此版本验证。其他版本能否直接使用，以工具的文件校验结果为准。[屮仔丿的 B 站主页](https://space.bilibili.com/1856817) · [版本介绍](https://www.bilibili.com/video/BV1Qa4y1z7eW/)

## 工具原理与素材权利

- `client` 和 `jukebox` 在本机读取客户端归档。工具用兼容索引定位未加密的贴图和音频，核验存储字节的哈希，再做普通解压或格式转换。
- `engine` 在本机只读检查客户端 EXE。它先核验文件版本，再读取资源名并校验引用，输出兼容表 JSON。输出包含资源名、引用位置和索引哈希。贴图和音频本身从前述归档读取。
- 这些入口在本地文件上工作，无需启动客户端、登录游戏或连接服务器。工具不修改 EXE，也不绕过加密、反作弊或访问控制。未通过校验的输入会被拒绝。

仓库提供工具代码、兼容索引和自制测试。客户端、游戏素材和导出成品由使用者在本机管理。可公开下载的客户端里仍有受版权保护的内容。使用、转换或分享导出素材时，请遵循素材原有授权。适用命令的 `--license` 参数记录输入资料的许可。

## 快速开始

在导出器目录运行以下命令。需要 Python 3.11+。音频转换需要 PATH 中有带 libvorbis 的 FFmpeg。制作唱片还需要 FFprobe。

```powershell
python -m pip install -r requirements.txt
python -B -m capsulearena_export client --client ../sdgo-client --output ../sdgo-media.zip
```

将 `../sdgo-client` 换成含 `GPackData.zpk` 的客户端目录。把生成的 ZIP 放进 Minecraft 1.21.1 的 `resourcepacks`，然后在资源包菜单启用。Capsule Arena 的外部内容加载器也可使用目录输出。选择单个条目时用 `--select`，可以重复传入。

```powershell
python -B -m capsulearena_export client --client ../sdgo-client --select texture:1870 --select audio:0006 --output ../media-sample.zip
python -B -m capsulearena_export engine --client ../sdgo-client --output ../engine-resources.json
```

媒体包提供贴图和声音。要在框架里装入可玩的机体，还需要配套的机体定义、模型、动作和技能数据。

## 打包准备好的内容

以下命令里的路径和许可标识都是示例。按自己的目录和素材许可替换。需要 `--framework` 时，使用 [Capsule Arena Combat Port](https://github.com/crabsatellite/CapsuleArenaCombatPort) 的检出目录。打包命令需要 Java 21。可以用 `java -version` 检查版本。

| 命令 | 输入和结果 |
| --- | --- |
| `pack` | 校验含 `content-identity.json` 的资料树，生成框架协议包。 |
| `audio` | 将本地 PCM 音频转成框架音频包。 |
| `ai` | 校验和打包已准备的 `combatcontent:script-ai/1` 文档，可附导航网格。 |
| `map-starts` | 打包已准备的地图落点、运输区、可破坏支撑、边界和危险区域协议。 |
| `jukebox` | 按播放清单从本地客户端选取音频，并生成 Minecraft 唱片包。 |
| `collectibles` | 打包已准备的手办网格、贴图和 `capsulearena-collectibles.json`。 |

```powershell
python -B -m capsulearena_export pack --framework ../CapsuleArenaCombatPort --source ../prepared-content --output ../play-pack --license CC0-1.0
python -B -m capsulearena_export jukebox --client ../sdgo-client --playlist ../playlist.json --namespace demo --output ../jukebox-pack --license '<素材的实际许可>'
```

唱片播放清单每条填写 `id`、`audio` 和 `title`，可选 `comparator`。手办包可包含预渲染图标。将包放进客户端和服务端的 `capsulearena/collectibles/` 后重启。已写进存档的物品或实体 ID 变更时，需要同步迁移存档。

想查看某个命令的完整参数，在命令后加 `--help`。

## 用 DeepSeek 或其他 AI 帮忙

把下面这段复制给 AI，再填上你手里的客户端目录和想做的事。

```text
我想用 SDGO to Capsule Arena Exporter 为 Minecraft 1.21.1 准备资源。
导出器仓库：https://github.com/crabsatellite/SDGO-to-CapsuleArena-Exporter
框架仓库：https://github.com/crabsatellite/CapsuleArenaCombatPort

我的系统：[Windows / Linux / macOS]
本地客户端目录：[填写含 GPackData.zpk 的目录，或者填占位符]
我想做：[导出贴图和声音 / 生成 EXE 资源索引 / 打包已准备的机体或手办内容]
报错输出：[如有，粘贴相关几行]

请先按 README 和命令的 --help 核对参数，再给出可以复制的命令。
说明输出会写到哪里，应该放到 Minecraft 资源包目录，还是 Capsule Arena 的内容目录。
如果手里只有原版客户端，请明确说明哪些命令能直接完成，哪些机体数据还需要另备。
只使用我的本地文件。遇到版本或哈希不匹配，请帮我辨认版本和报错。
```

## 开发验证

```powershell
python -B -m tests.smoke --framework ../CapsuleArenaCombatPort
```

测试在临时目录生成自制媒体和最小 PE 程序，检查输出、输入哈希、资源引用以及拒绝条件。运行 Minecraft 实机验收时，先用 `tests.minecraft.prepare` 生成独立测试输入，再从隔离测试实例运行 `tests/minecraft/accept.ps1`。不要把测试生成的游戏文件放进 Git。
