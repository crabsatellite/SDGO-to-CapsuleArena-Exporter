# SDGO to SD Craft Exporter

独立的原版 SD 内容导出工具。输入是用户有权处理的本地资料，输出面向 SD Craft 的 Minecraft 内容协议。工具按 SD Framework 确认兼容的 Ultimate Repack v1.2 资源布局开发。

需要 Python 3.11+ 和装有受管构建入口的 SD Craft 检出目录。`--license` 填写实际适用于输入的授权声明。输出选在工具和框架检出目录以外。

## PCM 音频

提供从本机准备好的 PCM WAVE 文件。保留 `.zsd` 扩展名的 WAVE 音效也可直接输入。重复 `--sample` 可批量生成资源包。声音 ID 由 SD Craft 的内容身份和文件名生成。

```powershell
python -B -m sdcraft_export audio --framework 'D:/projects/sdcraft' --identity 'D:/local/content-identity.json' --sample 'D:/local/sdrs/example.zsd' --output 'D:/local/sdcraft-audio' --license '<实际授权声明>'
```

把生成的资源包文件夹放到 SD Craft 的内容根目录下。框架转换器负责核对 WAVE 格式、采样参数和输入哈希。MP3 等压缩音频需要先准备为有权使用的 PCM WAVE 输入。

## 机体和配套资源

提供已经为框架整理好的原版 SD 资料树，包含 `content-identity.json`、机体定义、运行表和资源。工具先调用框架编译，再执行协议校验。校验通过后，包才会写入指定目录。

```powershell
python -B -m sdcraft_export pack --framework 'D:/projects/sdcraft' --source 'D:/local/prepared-sd-content' --output 'D:/local/sdcraft-packs' --license '<实际授权声明>'
```

这两个入口的起点都是本地已准备的文件。当前可用范围为资料树编译、协议校验和 PCM 音频转换。仓库随附自制测试资料的生成脚本。

## 本地验证

```powershell
python -B -m tests.smoke --framework 'D:/projects/sdcraft'
```
