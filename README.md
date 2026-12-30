# 《红楼梦：林黛玉与北静王》全屏补丁

让这款老游戏在现代宽屏上以 **4:3 原比例**全屏运行。补丁会根据屏幕大小缩放画面并居中显示，左右留黑，人物和场景不会被横向拉宽。

**[下载全屏补丁（ZIP）](https://github.com/yizhilks/HongLou-FullScreenPatch/archive/refs/heads/main.zip)**

> 补丁不含游戏本体。请先准备好能正常运行的游戏、Windows 10 或 11，以及 [Python 3](https://www.python.org/downloads/windows/)。安装 Python 时请勾选将 Python 添加到 PATH 的选项。

## 安装与启动

1. **找到游戏根目录。** 打开放有 `HongLou.exe` 的文件夹。如果是第一次运行游戏，建议先双击 `HongLou.exe`，进入游戏再正常退出，让游戏生成配置文件。
2. **解压补丁。** 打开 ZIP 里的 `HongLou-FullScreenPatch-main` 文件夹，把其中的 `全屏开始游戏.bat` 和 `fullscreen_launcher.py` 解压到游戏根目录。这两个文件要和 `HongLou.exe` 放在同一层。
3. **双击「全屏开始游戏.bat」** 即可开始游戏。游玩时请保留启动器的命令行窗口，退出游戏后它会自动关闭。

以后想全屏玩，直接双击 **全屏开始游戏.bat** 即可。想用原来的窗口模式，正常退出游戏后再运行 `HongLou.exe`。

## 常见问题

**为什么屏幕两边有黑边？**

原游戏的画面比例是 4:3。以 1920 × 1080 的显示器为例，游戏画面会居中显示为 1440 × 1080，左右各留 240 像素黑边。

**提示 `Python not found` 怎么办？**

打开命令提示符，输入 `python --version`。如果没有显示 Python 3 的版本号，请检查 Python 是否安装并已加入 PATH，然后重新打开启动器。

**提示找不到 `HongLou.exe` 怎么办？**

检查补丁是否多套了一层文件夹。打开 `全屏开始游戏.bat` 所在的文件夹，应该能同时看到 `HongLou.exe` 和 `fullscreen_launcher.py`。

**画面偏移或没有铺满屏幕高度怎么办？**

右键点击 `HongLou.exe`，依次选择「属性」→「兼容性」→「更改高 DPI 设置」。勾选「替代高 DPI 缩放行为」，将缩放执行方设为「应用程序」，保存后重新启动补丁。

## 配置与卸载

补丁不会替换或修改 `HongLou.exe`。启动器会在修改画面设置前将配置备份到 `fullscreen_backup\Config.TDF`，再临时调整 `Save\Config.TDF` 中的视频设置。正常退出后，启动器会将视频设置还原为 **800 × 600 窗口模式**，保留游戏本次写入的其他选项。

如需卸载，正常退出游戏后，删除 `全屏开始游戏.bat` 和 `fullscreen_launcher.py` 即可。请保留游戏的 `Save` 文件夹。
