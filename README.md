# SDGO to Capsule Arena Exporter

把用户有权处理的本地原版 SD 资源转换为 Capsule Arena Combat Port 使用的 Minecraft 资源包。当前直接读取 SDGO Ultimate Repack v1.2。

## 从客户端直接生成资源包

安装 Python 3.11+、Pillow，以及带 libvorbis 的 FFmpeg。FFmpeg 须能从 PATH 调用。把含有 GPackData.zpk 的客户端目录传给导出器，输出可选 ZIP 或资源包文件夹。

```powershell
python -m pip install -r requirements.txt
python -B -m capsulearena_export client --client 'D:/Games/SDGO' --output 'D:/local/original-sd-resources.zip'
```

生成的 ZIP 根目录包含 pack.mcmeta 和 assets，可直接放入 Minecraft Java 1.21.1 的 resourcepacks 目录。由 Capsule Arena 的外部内容加载器管理时，将输出设为资源包文件夹，并把它放到该实例配置的内容根目录下。默认资源命名空间沿用兼容部署的 sdgocraft，媒体根为 sdgo。其他配置可用 --identity 指定框架的 content-identity.json。

支持导出贴图和音效。指定 --select texture:1870 或 --select audio:0006 可只生成所选资源；可重复指定。导出报告记录本次使用的兼容索引和输出数量。

## 输入边界

- 工具通过仓库自有的兼容索引定位媒体条目，核验每个条目的存储字节哈希后，对媒体封装做普通解压。兼容索引保存的是名称、位置、尺寸和哈希。
- 读取范围限于已核验的未加密贴图及 WAVE／MP3 音频。贴图输出为 PNG，音频输出为 Ogg Vorbis。加密 GDT、归档名称索引、脚本、客户端程序和服务端程序在此入口范围外。
- 直接导出的资源包提供贴图与声音。机体定义、技能数值、模型和动作属于框架内容协议。本地有权转换的资料可另用下面的资料树入口编译。
- 仓库交付工具、兼容元数据和自制测试。所有游戏资源由用户的本地客户端提供，输出写入用户指定的本机目录。转换后的资源仍按其原有授权使用。

随附的 v1.2 兼容索引覆盖 9,413 张贴图和 931 段音效。全量验证检查了成品 ZIP、资源目录和声音映射。

## 已准备好的资料树

如果已有按 Capsule Arena 协议整理的本地资料树，可以调用框架的受管编译器。工具以资料树中的 content-identity.json 选择目标，编译并校验后写出协议包。资料树中的原始 GDT、归档和程序文件会在编译前被拒绝。--license 填写适用于输入资料的授权声明。

```powershell
python -B -m capsulearena_export pack --framework 'D:/projects/CapsuleArenaCombatPort' --source 'D:/local/prepared-sd-content' --output 'D:/local/capsulearena-packs' --license '<实际授权声明>'
```

已有本地 PCM 文件时，audio 子命令也可通过框架编译器生成框架音频资源包。

## 验证

```powershell
python -B -m tests.smoke --framework 'D:/projects/CapsuleArenaCombatPort'
```

验证脚本在临时目录生成自制样例，核对输出结构、输入哈希及已有输出的保护。
