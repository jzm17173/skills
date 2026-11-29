# video-to-md：视频转 Markdown 图文

把一个讲解类视频（幻灯片录屏、教程、分享会录像）转成图文 Markdown：语音转录成正文，按幻灯片页切分并配截图，输出 `<视频同名>.md` + `assets/` 图片目录。

适用：讲解型视频，画面主体是静态幻灯片或演示界面，有人声讲解。
不适用：纯剧情短片（无讲解信息量，转录无意义）、画面持续变化的实拍 Vlog（页切分失效，退化成手动选帧）。

## 前置依赖（一次性检查）

| 依赖 | 检查 | 缺了怎么办 |
|---|---|---|
| ffmpeg | `which ffmpeg` | `brew install ffmpeg`（注意：homebrew 版无 drawtext 滤镜，脚本不依赖它） |
| Python 3 | `python3 --version` | 官网安装 |
| mlx-whisper | `python3 -c "import mlx_whisper"` | `pip3 install mlx-whisper`（仅 Apple Silicon） |
| Whisper 权重 | `ls ~/.cache/huggingface/hub/models--mlx-community--whisper-large-v3-turbo` | 见下方「下载权重」 |

### 下载权重（首次跑才需要）

HuggingFace 直连经常超时，用 hf-mirror：

```sh
export HF_ENDPOINT=https://hf-mirror.com
python3 -c "
from huggingface_hub import snapshot_download
p = snapshot_download('mlx-community/whisper-large-v3-turbo')
print('MODEL_READY:', p)
"
```

约 1.6GB，下到 `~/.cache/huggingface/`（用户缓存，不进仓库）。验证：`weights.safetensors` 符号链接可解析且大小约 1613977612 字节。注意 `du -sh` 不跟符号链接，显示 20K 是正常的，别误判成没下完。

## 流程（五步）

### 1. 探明视频

```sh
ffprobe -v error -show_entries format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate -of default=noprint_wrappers=1 "<视频>"
```

确认：时长、分辨率、有没有音轨。顺带抽 30 秒音轨测音量（`volumedetect`），mean volume 在 -30dB 以内说明真有讲解语音。

### 2. 采样去重抽帧

```sh
python3 skills/video-to-md/scripts/sample_dedup.py \
  --video "<视频>" --interval 5 --keep /tmp/v2m_<名>/keep
```

讲解类视频的场景切变检测（`select='gt(scene,0.3)'`）经常检不出切点（0 帧输出），阈值降到 0.05 也只抓到零星硬切。所以本 skill 不走场景检测，固定间隔采样 + 8×8 感知哈希去重。`--interval` 按换页速度调：幻灯片 5 秒够；换页快的演示 2–3 秒。

### 3. 聚类成页

```sh
python3 skills/video-to-md/scripts/cluster_pages.py \
  --keep /tmp/v2m_<名>/keep --interval 5 --out /tmp/v2m_<名>/pages.json
```

顺序扫描 + 16×16 签名聚类，每页取中间时刻代表帧。页数明显偏多（碎片页）说明 `--threshold` 太小，偏少（不同页合并了）说明太大。默认 7.0 对幻灯片视频够用。

### 4. 转录（后台跑，同时做 3–5 步）

```sh
export HF_ENDPOINT=https://hf-mirror.com
python3 -c "
import mlx_whisper, json
result = mlx_whisper.transcribe(
    '/tmp/full_audio.wav',
    path_or_hf_repo='mlx-community/whisper-large-v3-turbo',
    language='zh', word_timestamps=True,
    condition_on_previous_text=False, verbose=None,
)
json.dump(result, open('/tmp/transcript_raw.json','w'), ensure_ascii=False, indent=1)
print('SEGMENTS:', len(result['segments']))
"
```

音轨先抽：`ffmpeg -y -i "<视频>" -vn -ac 1 -ar 16000 /tmp/full_audio.wav`。

M5 Max 上 17 分钟视频几分钟转完。`condition_on_previous_text=False` 防止中文长音频的重复幻觉。

### 5. 落资产 + 写文档

```sh
mkdir -p <文档目录>/assets
python3 skills/video-to-md/scripts/export_assets.py \
  --pages /tmp/v2m_<名>/pages.json --keep /tmp/v2m_<名>/keep \
  --assets <文档目录>/assets
```

然后人工做这几件事（脚本不管，也不该管）：

- **浏览代表帧**：ffmpeg 拼索引图（`xstack` 拼图，每张 ≤12 格、640px 宽，太大看不清页标题），逐张读，确认每页内容。这一步不能省——页标题、页面上的数字、术语写法都以画面为准。
- **校对转录**：转录里的同音字按画面校正。常见错：手针→首帧、风格针→风格帧、定装→定妆、达分器→达芬奇、无线画布→无限画布。画面里能读清的数字（稿数、张数、积分数）照画面写，读不清的宁可不写，不猜。
- **写文档**：结构 = 按时间分节（`## MM:SS 标题`，标题取该页幻灯片标题），每节 = 截图 + 讲解正文。图片引用固定 `assets/slide-NN.jpg`，NN 按 pages.json 页序。幻灯片没换页的段落只写正文不加图。
- **核对引用**：`grep -o 'assets/slide-[0-9]*\.jpg' <md> | sort -u` 与 `ls assets/` diff，必须一一对应。

## 文档头部模板

```markdown
# <视频主标题>

> 来源视频：[<文件名>.mp4](./<文件名>.mp4)（来源、分辨率、时长）
> 本文由视频语音转录 + 逐页截图整理而成，按视频时间顺序分节。
```

## 踩过的坑

- **ffmpeg 8 没有 `-vsync`**：用 `-fps_mode vfr`。
- **场景检测对幻灯片视频基本无效**：别在它身上反复调阈值，直接走采样+聚类。
- **聚类页数 ≠ 真实页数**：片尾同一张卡停留超过采样间隔会被切成两页（本次 57 页实际 56 页）。写文档前按索引图合并，多余的代表帧图删掉。
- **中文转录幻觉**：`condition_on_previous_text=False` 必开；转出的字数远少于预期（本次 17 分钟只有 4501 字）是正常的，讲解语速慢、转录丢语气词，别当故障。
- **模型下载别用直连**：huggingface.co 直连会挂起超时，hf-mirror.com 稳定。
- **临时文件放 /tmp**：帧和转录中间产物不进仓库，只留 `<视频>.md` 和 `assets/`。
