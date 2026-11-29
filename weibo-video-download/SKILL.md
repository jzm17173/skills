---
name: weibo-video-download
description: >-
  下载微博公开视频成片到本机。用户给出 weibo.com/tv/show、h5.video.weibo.com/show、
  video.weibo.com/show?fid= 或 1034:数字，并要求下载、保存、落到本机时使用。
  用 h5 component 接口取直链，再用 curl GET 下载。不要走访客系统、yt-dlp、HEAD 或断点续传。
---

# 微博视频下载

公开的 tv/show 视频用本目录脚本下载。不要自己重写请求。

## 做

在仓库根目录、沙箱外执行（要访问微博，并写入用户目录）：

```bash
python3 skills/weibo-video-download/scripts/download.py "<url>"
```

- 默认最高清晰度，存到 `~/Downloads`。用户指定了清晰度或路径再用 `--quality 720`、`-o 文件或目录`。
- 多个链接就逐个跑。
- 跑完把脚本打印的路径、清晰度、分辨率、时长告诉用户。
- 只想先看信息、不落盘时加 `--dry-run`。用户已经说要下载，就直接下，不要先停下来问。

地址里要有对象号 `1034:数字`。`weibo.com/tv/show/1034:5354814997987359` 这种可以直接喂给脚本。

## 不要

- 不要打开 PC 页去过访客系统（`passport.weibo.com`）。访客校验过了也没有直链。
- 不要用 yt-dlp、you-get。
- 不要对 `f.video.weibocdn.com` 发 HEAD，也不要 Range / 断点续传。这两种都是 403，普通 GET 才是 200。
- 不要用 Python urllib。本机证书链校验会失败，下载只用 curl。
- 直链带 `Expires`，大约一小时失效。拿到就下，不要把直链存下来隔天用。
- 没有 `1034:` 的普通微博正文链接不要猜 mid。先找到 tv/show 地址再下。
- 视频文件不要写进仓库。
