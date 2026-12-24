# SDGO to Capsule Arena Exporter

把本地《SD 敢达 Online》客户端里的贴图和音频转换成 Minecraft 资源包，也可以为 [Capsule Arena Combat Port](https://github.com/CrabMods/CapsuleArenaCombatPort) 打包已经整理好的外部内容。

《SD 敢达 Online》运营期间，玩家可以公开下载游戏客户端。本文以 B 站 UP 主屮仔丿发布的社区整合版 **SDGO Ultimate Repack v1.2** 为例。内置索引已经对此版本验证。其他版本能否直接使用，以工具的文件校验结果为准。[屮仔丿的 B 站主页](https://space.bilibili.com/1856817) · [版本介绍](https://www.bilibili.com/video/BV1Qa4y1z7eW/)

## 工具原理与素材权利

- `client` 和 `jukebox` 在本机读取客户端归档。工具用兼容索引定位未加密的贴图和音频，核验存储字节的哈希，再做普通解压或格式转换。
- `engine` 在本机只读检查客户端 EXE。它先核验文件版本，再读取资源名并校验引用，输出兼容表 JSON。输出包含资源名、引用位置和索引哈希。贴图和音频本身从前述归档读取。
- 这些入口在本地文件上工作，无需启动客户端、登录游戏或连接服务器。工具不修改 EXE，也不绕过加密、反作弊或访问控制。未通过校验的输入会被拒绝。

仓库提供工具代码、兼容索引和自制测试。客户端、游戏素材和导出成品由使用者在本机管理。可公开下载的客户端里仍有受版权保护的内容。使用、转换或分享导出素材时，请遵循素材原有授权。适用命令的 `--license` 参数记录输入资料的许可。

项目代码采用 [Apache-2.0](LICENSE)。来源见 [NOTICE](NOTICE)。

## 快速开始

只有 SDGO 客户端时，可以走媒体导出流程。要在 Minecraft 驾驶机体，需另外准备一套完整的 Capsule Arena 内容。

在导出器目录运行以下命令。需要 Python 3.11+。音频转换需要 PATH 中有带 libvorbis 的 FFmpeg。制作唱片还需要 FFprobe。

```powershell
python -m pip install -r requirements.txt
python -B -m capsulearena_export client --client ../sdgo-client --output ../sdgo-media.zip
```

将 `../sdgo-client` 换成含 `GPackData.zpk` 的客户端目录。把生成的 ZIP 放进 Minecraft 1.21.1 的 `resourcepacks`，然后在资源包菜单启用。省略 `--select` 时会导出兼容索引中全部受支持的媒体。用 `--select` 可以选择单项，可重复传入。Capsule Arena 的外部内容加载器也支持目录版媒体包。

```powershell
python -B -m capsulearena_export client --client ../sdgo-client --select texture:1870 --select audio:0006 --output ../media-sample.zip
python -B -m capsulearena_export engine --client ../sdgo-client --output ../engine-resources.json
```

媒体包提供贴图和声音。要在框架里装入可玩的机体，还需要配套的机体定义、模型、动作和技能数据。

## 机体物品的 2D 头像

`pack` 在校验前读取世界机库目录，用每台机体的正常显示帧生成扁平物品模型。头像引用现有资源包的图集区域，保留原色。原贴图仍由输入包提供。没有世界机库目录的内容包不需要这一步。

如果另有扩展包，按实际加载顺序传入各层目录，最后加载输出的资源包。替换旧版机体头像包时，移除会覆盖这些模型的旧图标层。输出目录必须是新目录。

```powershell
python -B -m capsulearena_export portraits --packs ../play-pack --packs ../extra-pack --output ../catalog-portraits
```

工具列出物品数量、引用的图集数量和使用机库默认图的机体编号。重复编号、缺图、无效坐标、尺寸或声明的贴图校验值不一致都会中止导出。再次导出只需原有内容包。

### Inventory portraits

The `pack` command adds flat, untinted inventory models before verification whenever the prepared world catalog has entries. For expansions, repeat `--packs` in load order and load the result last. Keep the source texture packs available. The output references their frame rectangles and contains no copied images. The report identifies shared default portraits. The exporter rejects duplicate IDs, missing textures, invalid spans, and mismatched dimensions or declared checksums.

## 打包准备好的内容

以下命令里的路径和许可标识都是示例。按自己的目录和素材许可替换。需要 `--framework` 时，使用 [Capsule Arena Combat Port](https://github.com/CrabMods/CapsuleArenaCombatPort) 的检出目录。打包命令需要 Java 21。可以用 `java -version` 检查版本。

| 命令 | 输入和结果 |
| --- | --- |
| `pack` | 校验含 `content-identity.json` 的资料树，生成框架协议包。 |
| `portraits` | 按加载顺序读取已生成的各层协议包，为机体物品统一生成机库 2D 头像引用。 |
| `audio` | 将本地 PCM 音频转成框架音频包。 |
| `ai` | 校验和打包已准备的 `combatcontent:script-ai/1` 文档，可附导航网格。 |
| `map-starts` | 打包已准备的地图落点、运输区、可破坏支撑、边界和危险区域协议。 |
| `jukebox` | 按播放清单从本地客户端选取音频，并生成 Minecraft 唱片包。 |
| `match-music` | 按[曲目对照表](docs/match-music.md)转换本地客户端里的 MP3，生成房间、战斗和结算音乐包。需要 Capsule Arena 房间模组 0.1.2 或更高版本。 |
| `collectibles` | 打包已准备的手办网格、贴图和 `capsulearena-collectibles.json`。 |

```powershell
python -B -m capsulearena_export pack --framework ../CapsuleArenaCombatPort --source ../prepared-content --output ../play-pack --license CC0-1.0
python -B -m capsulearena_export jukebox --client ../sdgo-client --playlist ../playlist.json --namespace demo --output ../jukebox-pack --license '<素材的实际许可>'
```

`pack` 默认打包整份资料树中受支持的内容。查看输出根的 `export-report.json`、`clips-export-report.json` 和 `models-export-report.json` 核对覆盖范围。装包时以 `play-pack` 为**内容根**，其下直接放含 `pack.json` 或 `pack.mcmeta` 的子目录。

1. 在 Minecraft 1.21.1 的 NeoForge 21.1.219 实例中使用 Java 21，安装对应框架 JAR 到 `mods/`。
2. 在实例内创建 UTF-8 的 `capsulearena/content-roots.txt`，写入 `play-pack` 的绝对路径。也可以使用默认目录，把 `play-pack` 的**内容**复制到实例的 `capsulearena/packs/`，保留根目录的 `content-identity.json`，让各个包的目录直接位于 `packs/` 下。
3. 重启实例，检查安装的机体是否出现在 Capsule Arena 创造模式物品栏。补充包还需要对应的基础集合和共享表。联机时，服务端和客户端需要同一套协议包。媒体 ZIP 若另外使用，仍放到 `resourcepacks/` 并在资源包菜单启用。

唱片播放清单每条填写 `id`、`audio` 和 `title`，可选 `comparator`。手办包可包含预渲染图标。将包放进客户端和服务端的 `capsulearena/collectibles/` 后重启。已写进存档的物品或实体 ID 变更时，需要同步迁移存档。

想查看某个命令的完整参数，在命令后加 `--help`。

## 输出协议与版本

Capsule Arena v0.1.24 接收自定义移动表中可选的近战追踪距离倍率。资料树打包时可保留这个字段，旧包仍使用基础距离。贴图、音频的客户端导出格式保持兼容。详见[框架内容规范](https://github.com/CrabMods/CapsuleArenaCombatPort/blob/v0.1.24/framework/content-protocol/SPEC.md#melee-tracking-distance-option)。

Capsule Arena v0.1.22 支持在资源包中提供狙击镜外框。贴图仍可从客户端媒体入口导出。外框模型、动作和绑定清单由内容包作者提供，格式见[框架的外框资源规范](https://github.com/CrabMods/CapsuleArenaCombatPort/blob/v0.1.22/framework/content-protocol/SPEC.md#scoped-camera-overlay)。旧版媒体包可继续使用。

首发配对版本的要求、安装步骤和验证范围见 [v0.1.1 版本说明](docs/releases/v0.1.1.md)，最近的变化见 [v0.1.2 版本说明](docs/releases/v0.1.2.md)。

普通贴图与声音 ZIP 遵循 Minecraft 资源包格式。EXE 资源索引用 `capsule-arena-engine-resources` v1。可玩内容包和地图、AI 等扩展使用 [Capsule Arena 内容协议](https://github.com/CrabMods/CapsuleArenaCombatPort/blob/main/framework/content-protocol/SPEC.md)。唱片与手办使用各自的清单。

新增一种输出时，在导出器和框架的说明中登记产物类型、格式名、协议版本、所需框架版本和安装位置。改动现有格式时也注明旧包是否可读。用同一份自制样例验证导出器写出、框架读入，再公布两边的兼容版本。

## 用 DeepSeek 或其他 AI 帮忙

选择一种任务，把相应的提示词复制给 AI。填写自己的路径和目标。

### 只导出资源

```text
请帮我用 SDGO to Capsule Arena Exporter 导出本地文件。
导出器：https://github.com/crabsatellite/SDGO-to-CapsuleArena-Exporter

我的系统：[填写操作系统]
SDGO 客户端目录：[填含 GPackData.zpk 的目录]
本地输出位置：[填一个未占用的 ZIP、目录或 JSON 路径]
导出目标：[贴图和音频 / 指定几项媒体 / EXE 资源索引]

先读 README 和对应命令的 --help，给出适合我系统的命令。
如果你能操作本机，就执行导出并核对输出结构。遇到版本或哈希不匹配，指出问题文件和报错。
```

### 直接配置到 Minecraft

```text
请帮我把 Capsule Arena 和配套内容配置到我指定的 Minecraft 游戏实例。
框架：https://github.com/CrabMods/CapsuleArenaCombatPort
导出器：https://github.com/crabsatellite/SDGO-to-CapsuleArena-Exporter

Minecraft 1.21.1 实例路径（必填）：[填写实际游戏目录，例如能找到 mods、resourcepacks 或 config 的实例根目录]
Capsule Arena JAR 或框架检出目录：[填写路径，如尚未准备请注明]
SDGO 客户端目录：[如需导出贴图和音频，填写含 GPackData.zpk 的目录]
已准备的 Capsule Arena 内容包或机体资料目录：[填写路径]
目标：[使用资源包 / 导入可玩机体、唱片或手办]

先校验实例是 Minecraft 1.21.1，使用兼容的 NeoForge 和 Java 21，然后核对手里的 JAR、协议包和资源。
如果你能操作本机，只在指定实例配置。按内容类型放入 mods、resourcepacks 或框架内容目录，
保留已有存档、配置和其他模组，并告诉我改动了哪些路径、怎样验证加载。
如果手里只有 SDGO 客户端，说明哪些媒体可直接导出，以及还缺哪些机体定义、模型、动作或技能资料。
如果你无法访问本机，就给出可复制的操作步骤。
```

## 开发验证

```powershell
python -B -m tests.smoke --framework ../CapsuleArenaCombatPort
```

测试在临时目录生成自制媒体和最小 PE 程序，检查输出、输入哈希、资源引用以及拒绝条件。运行 Minecraft 实机验收时，先用 `tests.minecraft.prepare` 生成独立测试输入，再从隔离测试实例运行 `tests/minecraft/accept.ps1`。不要把测试生成的游戏文件放进 Git。
