# 开发说明

面向想改代码 / 想搞清楚原理的人。普通用户看 [README.md](README.md) 就够了。

## 整体结构

```
main.py      Tkinter 界面：英雄列表、播放控制、截图引导、事件泵
owmusic.py   核心逻辑，不依赖 tkinter，可单独导入测试
             ├─ 英雄表 / 别名 / 名字归一化
             ├─ MusicLibrary   音乐文件索引
             ├─ Player + AppVolume  MCI 播放 + WASAPI 音量
             ├─ Screen         GDI 截屏
             ├─ write_png/read_png   自带 PNG 读写
             ├─ ncc_max / TemplateMatcher  模板匹配
             ├─ HotkeyListener  全局热键
             └─ HeroDetector    识别线程
```

界面线程只做 UI；识别、热键、音量各跑在独立线程，通过 `queue.Queue` 把事件丢回界面。
`core.log()` 同时支持"没注册回调就打控制台"和"注册了就丢给界面日志框"。

## 依赖

只有 `numpy`（自动识别用）。其余全部走 Windows 自带 API：

| 需求 | 用的东西 |
| --- | --- |
| 音频播放 | `winmm.mciSendStringW` |
| 音量 | WASAPI `ISimpleAudioVolume` |
| 截屏 | GDI `BitBlt` |
| 热键 | `user32.RegisterHotKey` |
| PNG | 自己用 `zlib` 实现 |

## 英雄识别

### 流程

```
截屏一小块 (Screen.grab_rgb)
  → 灰度化 (to_gray)
  → 大区域降采样 (auto_scale，超过 42 万像素才降)
  → 逐个模板算归一化互相关 (ncc_max)，取最高分
  → 超过 threshold 且连续 stable_frames 帧命中
  → 且距离上次切换超过 switch_cooldown
  → 发事件换歌
```

### 为什么不用 OpenCV

`matchTemplate` 的 `TM_CCOEFF_NORMED` 本质是零均值归一化互相关。
这里用 **FFT 做互相关 + 积分图算窗口内的和与平方和**，公式一致：

```
NCC(x,y) = ( Σ(T·I) - ΣT·ΣI/N ) / sqrt( (ΣI² - (ΣI)²/N) · (ΣT² - (ΣT)²/N) )
```

`ΣI`、`ΣI²` 用前缀和（积分图）O(1) 取窗口值，`Σ(T·I)` 用 `rfft2` 做卷积。
数值上可能出现分母为 0（纯色区域），用 `np.errstate` 压掉警告并按 -1 处理。

### 模板

- 文件名 `templates/<英雄id>.png`，同一英雄多张用 `<id>_2.png`
- 加载时按 `_` 和 `-` 切出前缀再查英雄表，认不出的模板会打日志跳过
- 存盘用自带的 `write_png`（8 位真彩、无隔行），读回自己解 PNG 的 5 种滤波

### 已知限制

- 独占全屏截不到（`BitBlt` 返回黑屏），必须全屏窗口化
- 模板和实际画面必须是同一分辨率 + 同一 HUD 缩放
- 英雄头像被遮挡（比如死亡画面）时会识别失败，靠"连续帧 + 冷却"兜住抖动

## 音频

### 播放

`mciSendStringW` 打开 `type mpegvideo`（mp3/wma）或 `type waveaudio`（wav），
别名固定 `owheromusic`，播之前先 `close` 再 `open`。

循环不是靠 MCI 的 `repeat`，而是后台线程每 450ms 查一次 `status <alias> mode`，
发现变成 `stopped` 就重新 `play`——比 `repeat` 在不同格式下的行为稳定。

打不开的格式（flac/m4a/ogg）回退到 `os.startfile` 交给系统播放器，
这种情况下 `_external=True`，音量/暂停不可控（界面会说明）。

### 音量

MCI 的 `setaudio ... volume` 对 wav 无效，所以主路径是 WASAPI：

```
CoCreateInstance(MMDeviceEnumerator)
  → GetDefaultAudioEndpoint(eRender, eConsole)
  → Activate(IAudioSessionManager2)
  → GetSimpleAudioVolume(NULL, 0)     // NULL = 本进程
  → SetMasterVolume(0..1)
```

要点：**COM 接口必须同一个线程创建和调用**，所以 `AppVolume` 起了一个专用线程，
`set()` 只往队列里塞最新值（拖动滑块时不堆积），线程内消费。
WASAPI 不可用时自动退回 MCI `setaudio`。

## 截屏

`GetDC(NULL)` → `CreateCompatibleBitmap` → `BitBlt(SRCCOPY | CAPTUREBLT)` → `GetDIBits`，
`biHeight` 用负数表示从上到下，直接得到 `(h, w, 4)` 的 BGRA 数组，BGR 通道反一下就成 RGB。

进程启动时调 `SetProcessDpiAwareness(2)`（Per-Monitor），
否则 125%/150% 缩放下截屏坐标和窗口坐标会对不上。

## 全局热键

`RegisterHotKey` 要求线程有消息队列，所以 `HotkeyListener` 是独立线程：

1. `PeekMessage` 先建队列
2. 逐个 `RegisterHotKey(None, id, mods, vk)`
3. `GetMessage` 循环，收到 `WM_HOTKEY` 就回调
4. 停止时 `PostThreadMessageW(WM_QUIT)` 让它退出并注销

回调里**不能碰 UI**，只 `queue.put`，由界面线程的 `_pump()` 消费。

`parse_hotkey` 支持 `ctrl/alt/shift/win` + 字母/`f1`-`f24`/`space`/`pageup` 等。
默认避开 `Ctrl+Alt+方向键`（常被显卡驱动占用）和 `Ctrl+Alt+P`（常被截图软件占用）。

## 退出清理

`App.on_close()` 依次：停事件泵 → 存配置 → 停识别线程 → 停热键线程 → 关播放器 → 销毁窗口。
`_pump` 里有 `_closing` 标志，避免 `after()` 回调打到已销毁的控件上。

## 自测

```bat
python owmusic.py
```

会打印英雄数、音乐/模板数量、进程状态，生成一个 300ms 的 WAV 测播放，
并用随机图测匹配精度（期望分数 1.000、坐标零误差）。

## 打包 exe（可选）

```bat
pip install pyinstaller
pyinstaller -w -F -n OWHeroMusic main.py
```

生成的 `dist\OWHeroMusic.exe` 要和 `music\`、`templates\` 放同一目录，
因为程序把"exe/main.py 所在目录"当作工作目录（`APP_DIR`）。

## 加新英雄

改 `owmusic.py`：

```python
HERO_ROWS = [
    ...
    ("newhero", "新英雄", "NewHero", "输出"),
]
```

- 第一列是**内部 id**，用于模板文件名 `templates/newhero.png`
- 中文名/英文名用于匹配音乐文件名
- 想加玩家外号，去 `EXTRA_ALIASES` 里加
- 顺序不影响功能（显示时按 重装/输出/支援 排序）

## 编码注意

- `启动.bat` **只能用 ASCII**：cmd 解析非 ASCII 的 bat 会把命令行拆错
- `config.json`、日志都用 UTF-8 + `ensure_ascii=False`
- 界面字体固定 `Microsoft YaHei UI`，中文环境通用