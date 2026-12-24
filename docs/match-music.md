# Match music / 对战音乐

`match-music` 把本地客户端里的 MP3 或 WAV 转成 Ogg，并写出 Capsule Arena 房间模组读取的对战演出文件。转换在本机完成，导出的音乐由使用者自行保管。

```powershell
python -B -m capsulearena_export match-music --client ../sdgo-client --plan ../music-plan.json --output ../match-music
```

需要 PATH 中有带 libvorbis 的 FFmpeg。对照表示例：

```json
{
  "schemaVersion": 1,
  "room": "BGM/lobby.mp3",
  "result": "BGM/result.mp3",
  "battle": "default",
  "fadeInMs": 1000,
  "fadeOutMs": 1000,
  "maps": {
    "default": {"main": "BGM/field.mp3"},
    "harbour": {"main": "BGM/harbour.mp3", "ambient": "BGM/waves.mp3"}
  },
  "placements": {"minecraft:overworld": "harbour"}
}
```

| 字段 | 含义 |
| --- | --- |
| `room`、`result` | 房间和结算时循环播放的曲目，路径相对于 `--client` |
| `maps` | 每张地图的战斗曲目，`ambient` 是同时播放的环境声，可省略 |
| `battle` | 未指定地图的维度使用的默认地图 |
| `placements` | 维度对应的地图，可省略 |
| `fadeInMs`、`fadeOutMs` | 淡入和淡出时间，单位毫秒，省略时为 0 |

把输出目录所在的文件夹加入 `capsulearena/content-roots.txt`，或放进 `capsulearena/packs/`。文件只在客户端使用，服务端不需要安装。命名空间默认与 `client` 命令相同，可用 `--identity` 更换。

产物格式是 `capsule-arena-match-presentation` 1。完整字段见房间模组的 [MATCH_PRESENTATION.md](https://github.com/CrabMods/CapsuleArena/blob/main/docs/MATCH_PRESENTATION.md)。旧版房间模组会忽略这些文件。

The command converts local MP3 or WAVE tracks into a client-side resource folder for the Capsule Arena room mod 0.1.2 or later. The plan above assigns tracks to the room, the result screen and each map. Exported music stays with you and follows its original licence.
