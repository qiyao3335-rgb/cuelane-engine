# 调用 CueLane 0.1

推荐 Python 3.12。脚本从任意工作目录读取 UTF-8 JSON，输出一行 JSON。成功退出码 0，数据或参数不合格为 2。先检查 ok。只用几何核心无需安装第三方库。可直接运行的样例在本目录 examples 下。

~~~powershell
$d = Join-Path $HOME '.codex/skills/cuelane'
$x = Join-Path $d 'references/examples'
python -I -B "$d/scripts/cuelane.py" "$x/geometry.json" --explain
python -I -B "$d/scripts/cuelane.py" "$x/geometry.json" --slide bottom --limit 150
~~~

## 矩形和时间

- viewport 是宽、高。原点在左上，向右和向下为正。rect 按横坐标、纵坐标、宽、高给整数像素。insets 依次为左、上、右、下。gap 是字幕外留出的距离，恰好相切允许。
- tracks 每条包含 id 和至少两个 keys。每个点按时间、横坐标、纵坐标、宽、高排列。时间为非负整数，各轨道内部递增，相邻关键帧之间各分量线性插值。首点生效，末点起失效。静态物体用相同矩形的两个时刻。突然消失或瞬移就拆成两条轨道。曲线须先细分并计入误差。
- cues 依次排列且互不重叠。每句用 id、span 和 options。span 包含起点，排除终点。每个可选位置填 id、rect 和非负整数 cost。同一个位置标识须始终指向同一排版锚点。每次换位加 switch_cost。新镜头第一句用 cut 为 true 免计这次换位。先最小化总成本，再减少换位，仍相同就优先输入靠前的方案。
- --explain 返回被排除的候选。OUTSIDE 表示越过安全框。OCCLUSION 带出第一个相交线段的时间边界 interval 和内部示例时刻 witness，可能为分数，在原时间单位下读数。tracks 按首次冲突时间列前 16 个保护对象，track_count 为总数。NO_SPACE 时返回首个放不下的字幕，不强塞。--slide 只求同一位置整组横移的可用整数闭区间 allowed 和最小绝对位移 dx，同距优先向左。--limit 限制两侧最大位移。NO_COMMON_SHIFT 表示同移无解，各句仍可能单独排下。
- 单个输入最多 4 MiB。几何核心最多 10,000 句、50,000 个候选、1,024 条轨迹和 60,000 个关键帧。遇到 WORK_LIMIT 按真实切镜分组，不在同一个镜头中任意截断换位条件。

## SRT 到定位 ASS

~~~powershell
$ff = (Get-Command ffmpeg -CommandType Application).Source
python -I -B "$d/scripts/cuelane_ass.py" "$x/captions.json" "$x/sample.srt" --ffmpeg "$ff" --explain
~~~

用实际工程的配置、字幕和可信 FFmpeg 绝对路径替换示例。预检成功且输出已获授权时，使用同一输入追加 --out 新名字.ass，目标必须不存在。首次先确认 fonts_used，再用 approved_fonts 数组固定本机允许的字体实际名称。缺少 FONT_NOT_PINNED 警告只表示核过名称，字体文件不同或换渲染器要重测。包里没有 FFmpeg、字体或素材。

- 只收 UTF-8 纯文本 SRT，从 1 连续编号，每句 1–2 行，至多 256 句。起止时间需能精确表示为百分之一秒且小于 10 小时，不静默取整。拒绝样式、花括号、反斜线和尖括号。每行上限 160 字符，过宽或测量预算不够会拒绝。使用带 ass、alphaextract、bbox 滤镜的 FFmpeg 在临时目录测量字形和描边，定位后按最终画幅复测。先少量再按镜头分组。
- tick_rate 是轨迹每秒的时间刻度。例中每秒 600 刻，24 帧时一帧 25 刻，百分之一秒 6 刻。fps 为零起点恒定帧率的分子和分母，如 [24000,1001]。有 fps 就核对字幕至少覆盖一帧，并返回每句的半开区间 frames。NO_FRAME 表示落在两帧之间。FRAME_GRID_UNCHECKED 表示未给帧率。变帧率、非零起点或剪辑边界请按成片实际时间戳复查。
- slots 由 id、中心 at 和 cost 组成。可选 slide 指定原位置 from、新位置 id、最大横移 limit 和新增位置 cost。横移结果会作为额外候选参加整段选位。要知道最终用了哪个，查看 placements 中的 slot 和 at。cuts 填新镜头的第一句编号。不同镜头若需分别找最小横移，分开提交。
- 这套适配器只改变位置，保留字句与时间。字形检测受本机字体、libass 排版和渲染分辨率影响。它不会检查拼写、读速、屏幕对比度或识别画面内容。
