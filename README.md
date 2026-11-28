# SDGO to Capsule Arena Exporter

把用户有权处理的本地《SD 敢达 Online》媒体转换为 Capsule Arena Combat Port 使用的 Minecraft 资源包。当前兼容 B 站 UP 主屮仔丿发布的社区整合版 SDGO Ultimate Repack v1.2。感谢整合与发布。[屮仔丿的 B 站主页](https://space.bilibili.com/1856817) · [兼容版本介绍](https://www.bilibili.com/video/BV1Qa4y1z7eW/)。

## 从客户端直接生成资源包

安装 Python 3.11+、Pillow，以及带 libvorbis 的 FFmpeg。FFmpeg 须能从 PATH 调用。把含有 GPackData.zpk 的客户端目录传给导出器，输出可选 ZIP 或资源包文件夹。

```powershell
python -m pip install -r requirements.txt
python -B -m capsulearena_export client --client 'D:/Games/SDGO' --output 'D:/local/original-sd-resources.zip'
```

生成的 ZIP 根目录包含 pack.mcmeta 和 assets。把 ZIP 放入 Minecraft Java 1.21.1 的 resourcepacks 目录，然后在「选项 → 资源包」启用。需要覆盖同名资源时，把导出的包移到已选列表顶部。由 Capsule Arena 的外部内容加载器管理时，将输出设为资源包文件夹，并把它放到该实例配置的内容根目录下。默认资源命名空间沿用兼容部署的 sdgocraft，媒体根为 sdgo。其他配置可用 --identity 指定框架的 content-identity.json。

支持导出贴图和音效。指定 --select texture:1870 或 --select audio:0006 可只生成所选资源；可重复指定。导出报告记录本次使用的兼容索引和输出数量。

## 本地读取原理与使用范围

- `client` 和 `jukebox` 只读取本机客户端归档里列入兼容索引的未加密媒体。索引记录条目的位置、尺寸、格式和哈希。工具先核验存储字节，再做普通解压或格式转换，生成 PNG、Ogg Vorbis 等本地文件。索引、格式或哈希不匹配时拒绝该输入。
- 工具的客户端直读入口不解密 GDT 或归档名称索引，也不绕过加密、登录、反作弊或其他访问控制。读取在本地文件上进行，不连接游戏服务器，不执行或修改客户端。
- 媒体资源包提供贴图和音频。机体定义、技能数值、模型和动作由 Capsule Arena 内容协议管理。用户可把自己有权转换的资料另行编成协议包。

随附的 v1.2 兼容索引覆盖 9,413 张贴图和 931 段音效。全量验证检查了成品 ZIP、资源目录和声音映射。

## 素材权利

仓库提供工具代码、兼容元数据和自制测试。客户端、原作素材及导出成品均由使用者在本机管理。转换格式不会改变原有权利。使用者需确认自己有权读取、转换及使用输入，并在分享或发布输出前取得适用许可。命令的 `--license` 参数记录使用者对输入许可的声明。兼容版本署名用于说明来源。

## 引擎资源表

`engine` 以只读方式检查本机客户端 EXE，读取引擎事件、后备模型和界面的资源名，并生成兼容索引 JSON。资源名和引用位置来自 EXE。媒体数据由前述本地归档入口读取。

```powershell
python -B -m capsulearena_export engine --client 'D:/Games/SDGO' --output 'D:/local/engine-resources.json'
```

- 兼容索引 `profiles/ultimate-repack-1.2-engine.json` 先核对客户端程序的长度和 SHA-256，再为每个角色记录资源名字符串的虚拟地址和读取它的指令地址。
- 导出器从用户自己的客户端程序读出每个资源名，并确认每条登记的指令都引用该字符串。资源名必须符合所在组的文件夹和扩展名，否则导出失败。客户端以 UTF-16 存放这些资源名，导出器也接受单字节名。
- 每个界面图集的像素尺寸取自客户端归档中经过哈希核验的贴图。
- 输出包含 `sounds`、`effects`、`models`、`textures`、`panels`、`textureSizes`，以及每个角色的来源地址 `sources`、客户端程序和两个兼容索引的哈希。输出不含 EXE、机器指令字节或原作媒体。

角色名或输出格式变化时，按下文协议同步的要求，在同一批次更新框架和私有发行版。

## 已准备好的资料树

### 唱片与手办内容包

`jukebox` 从兼容客户端导出选好的未加密音频，并生成 Minecraft 唱片、曲目定义和流式音频。播放清单是 JSON 数组，每条含 `id`、`audio`（例如 `audio:0006`）和 `title`，可选 `comparator`。该命令使用 FFprobe 测量时长。

```powershell
python -B -m capsulearena_export jukebox --client 'D:/Games/SDGO' --playlist 'D:/local/playlist.json' --namespace example_collection --license '<实际授权声明>' --output 'D:/local/example_collection'
python -B -m capsulearena_export collectibles --prepared 'D:/local/prepared_figures' --license '<实际授权声明>' --output 'D:/local/figure_collection'
```

`collectibles` 封装已经准备好的手办网格、贴图与 `capsulearena-collectibles.json`。手办物品可以使用预渲染图标，摆放后由框架加载 3D 网格。把输出目录放到服务端和客户端的 `capsulearena/collectibles/` 并重启。服务端可只安装相同的清单与数据文件。更改已经写入存档的物品或实体 ID 时，需要同步迁移存档。

如果已有按 Capsule Arena 协议整理的本地资料树，可以调用框架的受管编译器。工具以资料树中的 content-identity.json 选择目标，编译并校验后写出协议包。资料树中的原始 GDT、归档和程序文件会在编译前被拒绝。--license 填写适用于输入资料的授权声明。

```powershell
python -B -m capsulearena_export pack --framework 'D:/projects/CapsuleArenaCombatPort' --source 'D:/local/prepared-sd-content' --output 'D:/local/capsulearena-packs' --license '<实际授权声明>'
```

已有本地 PCM 文件时，audio 子命令也可通过框架编译器生成框架音频资源包。

已有 `combatcontent:script-ai/1` 文档时，`ai` 子命令通过框架校验脚本成员的
哈希和协议字段，并原样写入协议包。对局开始前，服务器会按已注册的接口再次校验。
文档可以用 `actorProfiles` 声明脚本角色、机体编号和脚本使用的攻击距离。声明
`actor.setsuccessionattackflg` 时，每个角色都需提供 `attackCadence`，以来源
更新次数表示连击和单次攻击的停顿。使用这类包开房前，服务端必须已有对应机体及形态的数据。
调用 `scene.searchlockplayer` 的脚本还需要为每个角色声明 `targetScanMode`。
普通 AI 房的原版扫描配置使用值 2。

```powershell
python -B -m capsulearena_export ai --framework 'D:/projects/CapsuleArenaCombatPort' --program 'D:/local/prepared-ai/program.json' --output 'D:/local/ai-pack' --id 'demo:ai/practice' --license '<实际授权声明>'
```

可用 `--navigation-mesh` 附带已准备的 `combatcontent:navigation-mesh/1`
文档。框架校验区域、矩阵和可选的有序邻接表，并将导航文档加入同一包的哈希清单。对局需要
把导航坐标系绑定到实际场地。
调用 `actor.setmoveshotpos` 的脚本需要在已绑定的导航文档里声明
`firingPositions`。该字段保留地图的射击候选点，以及每个目标区域的点索引顺序。
导出器校验并按原字节打包已准备好的文档。

已有 `combatcontent:map-start-poses/1` 资料时，可以用 `map-starts`
校验并打包。每张地图的资料提供 0 至 11 的落点坐标和方向。可在同一目录另放
`combatcontent:map-start-placement/1`，将某组点绑定到实际 Minecraft 维度、
场地原点和单位比例。导出器会拒绝重复维度、缺失槽位和无法解析的引用。

同一命令也接收已准备好的 `combatcontent:map-transports/1` 和
`combatcontent:map-transport-placement/1` 文档。前者保留每张地图的定向触发区、
推进方向、速度和持续时间。后者指定这张地图对应的 Minecraft 维度、原点和单位比例。

已准备的 `combatcontent:map-supports/1` 可用同一命令打包。文档列出可破坏平台的
实例标识，以及相对地图原点的碰撞方块坐标和预期方块类型。平台绑定由场地作者提供，
框架验证重复绑定并在实际接触时核对方块。

同一命令接受 `combatcontent:map-space/1` 与
`combatcontent:map-space-placement/1`。前者携带活动边界、死亡平面及
原始 little-endian 地形格，后者声明运行地图的维度、原点与比例。

同一命令接收 `combatcontent:map-hazards/1` 和
`combatcontent:map-hazards-placement/1`。死亡区文档使用已解析的三轴碰撞
边界，摆放记录指定维度、原点、比例以及同包的死亡区文档 ID。

```powershell
python -B -m capsulearena_export map-starts --framework 'D:/projects/CapsuleArenaCombatPort' --documents 'D:/local/prepared-maps' --output 'D:/local/arena-map-pack' --id 'demo:maps/starts' --license '<实际授权声明>'
```

## 机体展示和协议同步

客户端直出入口生成媒体资源包。机体名称来自框架机体目录，物品图标由框架从已配置的模型图标资源加载。机体头部预览由内容准备流程批量渲染并随内容根加载。新机体或模型发生变化时，需要重新生成对应的预览资源。模型无独立头部时，发行流程记录实际使用的视图。

导出格式、命名规则、资源 ID 或导入协议有改动时，在同一批次更新本导出器、Capsule Arena Combat Port 框架，以及相应的私有发行版。先用自制样例验证新导出与框架读取，核对旧包兼容性或迁移路径，再在隔离客户端验证私有发行版的实际资源加载。交付记录应能对应三个提交和实际验证的包版本。

## 验证

```powershell
python -B -m tests.smoke --framework 'D:/projects/CapsuleArenaCombatPort'
```

验证脚本在临时目录生成自制样例，核对输出结构、输入哈希及已有输出的保护。引擎资源部分用自制的最小 PE 程序核对资源名读取、指令引用、贴图尺寸，以及程序哈希不符或引用不符时的拒绝。

### Minecraft 客户端验收

在本机选定客户端目录，用下面的命令生成独立测试输入。测试目录放在测试用框架检出所在的同一磁盘，供测试脚本建立 ZIP 硬链接。该目录包含本地游戏资源，应留在 Git 仓库外。

```powershell
python -B -m tests.minecraft.prepare --client 'D:/Games/SDGO' --stage 'D:/local/exporter-acceptance'
```

在 Capsule Arena 的隔离测试检出中，先通过受管构建校验，再通过框架的 invoke_single_session.ps1 调用本仓库的 tests/minecraft/accept.ps1。传入测试输入目录、全新的证据目录和该实例自己的内容根列表。场景通过 Minecraft 的常规资源包选择读取 ZIP，也通过 Capsule Arena 的内容配置读取文件夹。它校验加载资源的来源和 SHA-256、GPU 贴图像素，以及已转换声音启动的 OpenAL 声道。
