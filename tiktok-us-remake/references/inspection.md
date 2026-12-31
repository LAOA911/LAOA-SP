# 本机读片

所有文件留在当前任务的 work 子目录，原片只读。不要上传本地参考片或把音频交给外部转写服务。每条原片用单独的空目录。脚本相对路径从技能根目录算，参数用绝对路径，文件名有空格时作为一个参数传入。

## 运行方式

需要 Python 3.10+、Pillow、NumPy、FFmpeg 与 FFprobe。本机优先用 Codex 内置 Python。默认 PowerShell 若出现 CET 错误或 cmd.exe 无法正确传递引号，用 Node REPL 的 execFile 直接传数组。本机可复用以下示例。SK 取实际技能根目录，SRC 和 OUT 取当前文件和本次工作目录的绝对路径。

```js
const {execFile} = await import("node:child_process")
const {promisify} = await import("node:util")
const {homedir} = await import("node:os")
const {join} = await import("node:path")
const PY = join(homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe")
const SK = join(homedir(), ".codex/skills/tiktok-us-remake/scripts")
const runLocal = async (name, ...args) => (await promisify(execFile)(PY,
  ["-B","-X","utf8",join(SK,name+".py"),...args],
  {windowsHide:true,encoding:"utf8",maxBuffer:16777216})).stdout
nodeRepl.write(await runLocal("inspect_video","doctor"))
nodeRepl.write(await runLocal("inspect_video","scan",SRC,OUT))
```

后续示例都可按上述方法传入脚本名和参数。以下是普通 Windows 批处理文件内的等价写法。

```bat
set "PY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
set "SK=%USERPROFILE%\.codex\skills\tiktok-us-remake\scripts"
"%PY%" -B -X utf8 "%SK%\inspect_video.py" doctor
"%PY%" -B -X utf8 "%SK%\inspect_video.py" scan "%SRC%" "%OUT%"
```

doctor 查看本地可执行文件、small 模型和 OCR 模型。默认使用 Memo 自带的 FFmpeg、FFprobe、Whisper CLI、RapidOcrOnnx 和 %APPDATA%\Memo\models\ggml-small.bin。自定义位置可设 MEMO_ADDON 或分别设 FFMPEG、FFPROBE、WHISPER_CLI、MEMO_SMALL、RAPIDOCR、RAPIDOCR_MODELS。缺一个可选工具时继续其余工作，勿静默下载模型、变更用户设置或声称已核听。

## 逐帧阅读

- source.json 给出显示尺寸、帧数、时间原点、视频末端和音轨。frames.csv 中 frame 从 0 起，pts_us 是相对原片起点的微秒数，end_us 是该帧结束位置，左闭右开。以此时间轴判定，不用平均帧率倒算。若源片有旋转，以实际显示为准。
- 顺序打开 sheets 下每张 JPG，每格带帧号和秒数，横向从左到右，再向下。每页最多 30 帧。记录已核对的连续区间，长片逐批推进，包括跨页的前后帧。自动解码全部帧不代表完成了视觉核对。小图无法确定时，用 detail 复核原尺寸。严禁只看封面、首中尾或大帧差。
- review_cuts 表示要复查的**新画面候选首帧**。逐个看前后至少两帧和全片其余帧。检查镜头视角、背景几何和物件位置是否跳变，排除字幕切换、遮挡、闪光及快速手势。相似构图的硬切也会漏报。渐变另记起止，不能压成一次硬切。
- 样例中的帧号只演示语法，按实际片源替换。detail 参数的末帧号包含在内。导出 PNG 默认按原显示方向，裁剪使用左、上、右、下四个像素坐标，右下不含边界。

```bat
"%PY%" -B -X utf8 "%SK%\inspect_video.py" detail "%OUT%" --frames 0,27-33,46
"%PY%" -B -X utf8 "%SK%\inspect_video.py" detail "%OUT%" --frames 8,26,42 --ocr
"%PY%" -B -X utf8 "%SK%\inspect_video.py" detail "%OUT%" --frames 26 --crop 20,70,500,230 --ocr
```

原画有字时，按每次文字变化取清晰代表帧及边界帧，必要时逐帧 OCR。逐项对照 detail 中的图和同名 JSON。小字可裁局部或改取相邻帧，检查错字、数字、单位、断词、换行和标点。quad_crop_px 相对于该裁剪图。OCR 时间只代表读取帧，实际出入点仍须回看前后帧。区分内容字幕、产品印字、平台界面与水印。

## 声音

- 有音轨时输出 audio.wav（对齐源时间的 16 kHz 单声道分析副本）和 levels.csv（每 10 ms 的响度与峰值）。有多条音轨时先核实原片在用哪一轨，可用 scan 的 --track 选取音轨，从 0 起另开目录。区分没有音轨、轨道静音、提取失败、工具不能听音四种情况。各自写明证据。
- 能听音时用可用的音频工具实际回听 WAV，例如 Node 读取并通过 nodeRepl.emitAudio 输出音频，长音频分窗。核对动效、语音、背景和停顿。波峰只能辅助确定时间，不能识别声源。语音影响理解、需辨认内容或用户要求说话时，跑如下命令。也可直接给 scan 加 --asr。

```bat
"%PY%" -B -X utf8 "%SK%\inspect_video.py" speech "%OUT%" --lang auto
```

speech.json 中 offsets 为毫秒。模型可能将两句话合成一条，也可能把静默当词，不能把识别段首直接当发声点。结合听音和 levels 校正。已知英语时可改用 --lang en，混合语言逐句核实。默认语音只供理解，不进入生成指令，不把语音转成新字幕。音乐只标记与动作的相对节奏，保留用户素材中的合法原音可由剪辑时对齐，不写曲谱、旋律复造指令或另配音乐。

## 分段

```bat
"%PY%" -B -X utf8 "%SK%\segments.py" "%OUT%" --cuts 30,75 --rests 49,82
```

--cuts 必须填已核实的新镜头首帧，单镜头用 none。不要列首帧 0 和原片终点。--rests 可省，填原镜头内适合续接的帧。分段工具以 15 秒为上限，优先原切点，其次安全停顿，最后在同镜连续帧之间续接。相同条件下尽量避免极短尾段。用全片时间线校对是否切在了快速操作、跨句或不可连续的遮挡中，必要时根据实际停顿重选 --rests。要改上限用 --limit。输出 segments.json 对应原片和段内时间，单位微秒。若有首帧延迟、音频拖尾或容器时长差异，须先核实播放器中首尾的实际情况，再用 --end 填核实后的总秒数，原样说明留白或尾音，不编造画面。within_hold 必须保持该帧静止到下个原始动作。continuous 与 pause_continuation 都不是新增切镜。

## 上传路径例外

只有上传指针时，优先获取该附件可用的本地副本。无法获取时，用可用的视频理解工具按其说明分时间窗读帧和听音。只有能验证源帧逐一覆盖才称逐帧检查，固定抽样无法证明变帧率或高帧率片源逐帧覆盖。若只获得抽样，说明已核实范围及待补证据，请用户提供可本地读取的原文件完成精确复刻。
