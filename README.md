# OW 英雄音乐播放器

在《守望先锋》里**换了英雄，就自动播放这个英雄的音乐**。

音乐文件用英雄名字命名，想换歌只要把文件改名或替换——程序不用改一行代码。

> Windows 10 / 11 · Python 3.9+ · 不需要显卡加速、不需要 OpenCV

![主界面](docs/screenshot-main.png)

---

## 目录

- [它到底能做什么](#它到底能做什么)
- [运行要求](#运行要求)
- [安装（第一次用，约 5 分钟）](#安装第一次用约-5-分钟)
- [第一次使用](#第一次使用)
- [让程序自动认英雄（可选）](#让程序自动认英雄可选)
- [快捷键](#快捷键)
- [常见问题](#常见问题)
- [项目结构](#项目结构)
- [声明](#声明)

---

## 它到底能做什么

| 功能 | 说明 |
| --- | --- |
| 自动跟英雄换歌 | 识别到你在用哪个英雄，就播这个英雄的音乐 |
| 手动切歌 | 不想用识别？双击列表 / 按热键，一样能切 |
| 零依赖播放 | 用 Windows 自带播放组件，不用装播放器 |
| 独立音量 | 只调本程序的音量，不动你系统的音量条 |
| 换歌=改名 | 音乐文件叫 `源氏.mp3` 就归源氏，改名即换歌 |

**它不会做什么**（重要）：

- 不读取、不修改游戏文件或游戏内存
- 不注入 DLL、不改画面、不影响对战
- 只是**截取屏幕上一小块**（你自己框的英雄头像位置）和本地图片比对

换句话说：它就是"看屏幕认人"，和你用截图工具看画面是一个性质。

---

## 运行要求

| 项目 | 要求 |
| --- | --- |
| 操作系统 | Windows 10 或 Windows 11（64 位） |
| Python | **3.9 或更高**（推荐 3.10 / 3.11 / 3.12） |
| 磁盘 | 约 50 MB（含 numpy） |
| 其他 | 无。不需要安装播放器、不需要 OpenCV、不需要显卡 |

> macOS / Linux 用不了：程序用了 Windows 的截屏、音频和热键接口。

---

## 安装（第一次用，约 5 分钟）

### 第 1 步：安装 Python

1. 打开 <https://www.python.org/downloads/>，点黄色的 **Download Python 3.x.x** 按钮
2. 双击下载好的安装包
3. **关键一步**：在安装界面底部勾选 **`Add python.exe to PATH`**（不勾后面会很麻烦）
4. 点 **Install Now**，等它装完，点 Close

**验证是否装好**：按 `Win + R`，输入 `cmd` 回车，在黑色窗口里输入：

```bat
python --version
```

看到 `Python 3.x.x` 就成功了。如果提示"不是内部或外部命令"，说明第 3 步没勾——重装一遍 Python，记得勾上。

### 第 2 步：下载本项目

**方式 A：不装 git 的下载法（推荐）**

1. 打开本项目的 GitHub 页面
2. 点绿色的 **`Code`** 按钮 → **`Download ZIP`**
3. 把下载的 zip **解压**到任意位置，例如 `D:\OWHeroMusic`

**方式 B：用 git**

```bat
git clone https://github.com/你的用户名/OWHeroMusic.git
```

> 注意：解压后请保持文件夹完整。**不要**只把 `main.py` 单独拖出来放到桌面，那样找不到 `music` 和 `templates`。

### 第 3 步：双击启动

进入解压出来的文件夹，双击 **`启动.bat`**。

- 第一次启动会自动装 numpy（约 15 MB），**黑框会停留十几秒**，正常现象
- 装完会弹出程序窗口，黑框自动消失
- 之后每次启动都是"黑框闪一下"就出窗口

也可以不用 bat，在文件夹里开 cmd 手动启动：

```bat
python main.py
```

---

## 第一次使用

### 放音乐（核心：文件名 = 英雄名）

把音乐文件丢进 **`music`** 文件夹，文件名用英雄名：

| 写法 | 说明 |
| --- | --- |
| `music\源氏.mp3` | 最常用，一个英雄一首 |
| `music\Genji.mp3` | 用英文名也行 |
| `music\源氏@战斗BGM.mp3` | 同一英雄多首：`@` 后面随便写，每局随机挑一首 |
| `music\源氏\主题曲.mp3` | 也可以建同名文件夹归类，里面的文件随便命名 |

想换歌？**直接改文件名或替换文件就行**，程序会自动发现，不用重启。

- 大小写、空格、标点都不影响：`D.Va` = `DVA` = `d.va`，`士兵：76` = `士兵76`
- 支持格式：`mp3`、`wav`、`wma`（推荐 mp3）
  - `flac` / `m4a` / `ogg` 会尝试用系统默认播放器打开，**这种情况下音量、暂停按钮不起作用**，建议转成 mp3
- 常用外号也认：`麦克雷`=卡西迪、`铁拳`=末日铁拳、`小美`=美、`法鸡`=法老之鹰、`大锤`=莱因哈特、`仓鼠`=破坏球……

放好之后，在程序左侧**双击英雄**就能试听。列表里显示 `—` 表示这个英雄还没有音乐。

### 手动切换（不做识别也能用）

不想折腾自动识别？那到这里就够用了：

- 双击列表里的英雄 → 立刻换歌
- 搜索框可以打中文、英文、缩写
- 用[全局热键](#快捷键)，游戏里不切窗口也能切歌

---

## 让程序自动认英雄（可选）

想做"换英雄自动切歌"，需要**一次性**做三步设置。

### ① 框选识别区域

1. 点界面上的 **`① 框选区域`**
2. **3 秒内切回游戏**（Alt+Tab），停在能看到左下角英雄头像的画面（训练场、出生点都行）
3. 程序自动截屏并弹出框选窗口，用鼠标**框住英雄头像**，回车确定

![框选界面](docs/screenshot-select.png)

> 头像位置是固定的，**框一次以后就不用再框了**。
> 只框头像（大约 100×100 ~ 200×200），**不要**把血条、大招数字框进去。

### ② 给每个英雄采集模板

1. 在游戏里用这个英雄，让头像显示出来
2. 回到程序，在左侧列表**选中这个英雄**
3. 点 **`② 采集模板`** → 3 秒内切回游戏 → 程序自动截取保存

想更精确可以点 **`精细框选`**，在截图里手工框一小块头像。

同一个英雄可以采多张（`genji.png`、`genji_2.png`……），会取最高分。

### ③ 试一试

换个英雄，看界面日志有没有出现"识别到英雄：xx"。
点 **`测试识别`** 可以直接看当前画面各英雄的相似度分数，方便调参。

**三个参数怎么调**：

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| 阈值 | 0.72 | 相似度超过它才算认出来。识别乱跳就调高，认不出来就调低（0.6~0.9 之间找） |
| 帧 | 3 | 连续 3 帧都命中才切歌，防抖动 |
| 间隔 | 260 | 每 260ms 看一次屏幕。越小越灵敏，越吃 CPU |

> ⚠️ **换了分辨率、窗口大小或游戏里的"界面缩放"，区域和模板都要重新弄一遍。**

---

## 快捷键

默认热键（游戏里也有效，不用切窗口）：

| 快捷键 | 作用 |
| --- | --- |
| `Ctrl + Alt + PageDown` | 下一个有音乐的英雄 |
| `Ctrl + Alt + PageUp` | 上一个 |
| `Ctrl + Alt + Space` | 暂停 / 继续 |
| `Ctrl + Alt + S` | 停止播放 |

热键冲突（被其他软件占用）时，界面右上角会提示"热键：x/y 生效"。

想换键位：打开程序目录里的 `config.json`，改 `hotkeys`，例如：

```json
"hotkeys": {
  "next": "ctrl+alt+f8",
  "prev": "ctrl+alt+f7",
  "pause": "f9",
  "stop": "ctrl+alt+s"
}
```

改完重启程序生效。格式：`修饰键+键名`，修饰键可选 `ctrl` / `alt` / `shift` / `win`，键名可以是字母、`f1`~`f24`、`space`、`pageup`、`left` 等。

> 为什么不用 `Ctrl+Alt+方向键`？因为这个组合常被显卡驱动占用，注册不上。

---

## 常见问题

<details>
<summary><b>双击 启动.bat 只有黑框，没有界面</b></summary>

1. 黑框**一闪而过**：现在的版本出错会停住并显示原因，如果闪退，看文件夹里的 `run.log`
2. **停留十几秒**：是在装 numpy，正常，等它装完
3. 还不行就在文件夹里开 cmd，手动跑 `python main.py`，报错会直接显示在窗口里
4. 确认 Python 已加入 PATH（`python --version` 能输出版本号）
</details>

<details>
<summary><b>截图全黑 / 一直识别不到</b></summary>

游戏用**独占全屏**时，Windows 不允许截屏取证。

**解决**：游戏设置 → 视频 → 显示模式改成 **全屏窗口化**。
</details>

<details>
<summary><b>识别不准 / 老是切错英雄</b></summary>

1. 识别区域只框头像，别带血条和大招数字
2. 用 `精细框选` 重新采集模板
3. 同一个英雄多采 2~3 张（不同角度、不同血量下的样子）
4. 确认模板和游戏是**同一个分辨率 + 同一个界面缩放**
5. 把阈值从 0.72 往下调到 0.65 试试
</details>

<details>
<summary><b>放歌没声音</b></summary>

1. 文件名对不对？注意不要变成 `源氏.mp3.txt`（Windows 隐藏已知扩展名时会这样）
2. 打开 Windows 音量合成器，看本程序的音量条是不是 0
3. `flac` / `m4a` 可能落到系统播放器，控制不了音量 → 转成 mp3
4. 程序音量滑块是不是拉到 0 了
</details>

<details>
<summary><b>列表里英雄是灰色的，显示 "—"</b></summary>

这个英雄还没有音乐文件。往 `music` 文件夹里加一个 `英雄名.mp3` 就行。
</details>

<details>
<summary><b>以后出了新英雄，程序里没有怎么办</b></summary>

打开 `owmusic.py`，找到 `HERO_ROWS`，照着现有的格式加一行：

```python
("新英雄id", "中文名", "English", "重装"),   # 定位填 重装 / 输出 / 支援
```

模板文件名用这个"新英雄id"，例如 `templates\新英雄id.png`。
</details>

<details>
<summary><b>关掉窗口后还在放歌？</b></summary>

正常情况会一起停掉。如果音乐是用系统播放器打开的（flac 等格式），那个播放器窗口要自己关。
</details>

<details>
<summary><b>程序会拖慢游戏吗？</b></summary>

默认"仅游戏在前台时识别"，每 260ms 截一小块图做比对，CPU 占用很低。
如果觉得有影响，把"间隔"调大（比如 500），或者干脆关掉自动识别用手动模式。
</details>

---

## 项目结构

```
OWHeroMusic\
├─ 启动.bat            双击启动（自动检查环境、装 numpy）
├─ main.py             界面
├─ owmusic.py          核心逻辑：英雄表 / 音乐库 / 播放器 / 截屏 / 图像匹配 / 热键
├─ config.json         你的配置（首次运行后生成，不要提交到仓库）
├─ requirements.txt    依赖（只有 numpy）
├─ music\              放音乐的地方 ← 往这里丢文件
│   └─ 说明.txt        命名规则速查
├─ templates\          英雄模板图片（自动识别用）
├─ docs\               README 用的截图
├─ DEVELOPMENT.md      实现原理与二次开发说明
├─ LICENSE             MIT 许可证
└─ README.md
```

`config.json` 里几个常用项：

| 键 | 说明 |
| --- | --- |
| `volume` / `loop` | 音量 0-100 / 是否循环 |
| `enabled` | 自动识别总开关 |
| `only_foreground` | 只在游戏为前台窗口时识别（省 CPU，建议开） |
| `threshold` / `stable_frames` / `interval_ms` | 阈值 / 连续帧 / 采样间隔 |
| `region` | 识别区域 `[x, y, w, h]` |
| `hotkeys` | 四个全局热键 |
| `always_on_top` | 窗口置顶 |

想了解实现细节（图像匹配算法、音频接口等）？看 [DEVELOPMENT.md](DEVELOPMENT.md)。

---

## 声明

- 本项目是**非官方**的个人作品，与 Blizzard Entertainment 无关，《守望先锋》及相关名称、英雄形象归暴雪所有。
- 程序**不修改游戏文件、不读取游戏内存、不注入进程**，只做本地的屏幕截图比对和音乐播放。
- 请**仅限个人使用**，不要用于商业用途。
- 使用本程序产生的任何后果由使用者自行承担。

## License

[MIT](LICENSE) © 2026 OWHeroMusic contributors

---

<details>
<summary><b>English summary</b></summary>

**OW Hero Music Player** — a Windows tool that automatically plays a hero-specific music track when you switch heroes in *Overwatch*.

- Music files are named after heroes (`music/源氏.mp3`, `music/Genji.mp3`, `music/源氏@battle.mp3` for multiple tracks) — swap songs by renaming files, no code changes.
- Hero detection works by capturing a small screen region you define and matching it against templates (normalized cross-correlation, implemented with FFT + integral images; no OpenCV required).
- Manual mode included: pick a hero from the list or use global hotkeys.
- Requires Windows 10/11 and Python 3.9+. Only dependency is numpy.
- Unofficial project, not affiliated with Blizzard. Screen capture only — no memory reading, no game modification.

</details>