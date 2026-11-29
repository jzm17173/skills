#!/usr/bin/env python3
"""Download a public Weibo tv/show video.

PC pages sit behind the visitor wall. The h5 component API returns CDN urls
without cookies. Those CDN urls answer GET with 200 and answer HEAD and Range
with 403, so this script never sends either. Python urllib fails the local
TLS chain; the transfer goes through curl.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from html import unescape
from pathlib import Path
from urllib.parse import quote, unquote

UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 "
    "Mobile/15E148 Safari/604.1"
)
OID_RE = re.compile(r"(\d{3,}:\d{6,})")


def die(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def parse_oid(raw: str) -> str:
    match = OID_RE.search(unquote(raw))
    if not match:
        die("地址里没有 1034:数字 这种对象号。普通微博正文链接要先找到 tv/show 地址。")
    return match.group(1)


def curl_json(args: list[str]) -> dict:
    if shutil.which("curl") is None:
        die("找不到 curl。")
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode != 0:
        die(proc.stderr.strip() or f"curl 退出 {proc.returncode}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        die("接口没有返回 JSON。开头是：" + proc.stdout[:180].replace("\n", " "))


def fetch_info(oid: str) -> dict:
    page = f"/show/{oid}"
    url = "https://h5.video.weibo.com/api/component?page=" + quote(page, safe="")
    body = json.dumps({"Component_Play_Playinfo": {"oid": oid}}, separators=(",", ":"))
    payload = curl_json(
        [
            "curl",
            "-sS",
            "-L",
            "-A",
            UA,
            "-H",
            f"Referer: https://h5.video.weibo.com/show/{oid}",
            "-H",
            "Content-Type: application/x-www-form-urlencoded",
            "--data-urlencode",
            f"data={body}",
            url,
        ]
    )
    if str(payload.get("code")) != "100000":
        die(f"接口失败：{payload.get('code')} {payload.get('msg')}")
    info = (payload.get("data") or {}).get("Component_Play_Playinfo") or {}
    if not info:
        die("接口没有播放信息。")
    return info


def absolute(href: str) -> str:
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("http://"):
        return "https://" + href[len("http://") :]
    return href


def choose(info: dict, quality: str) -> tuple[str, str]:
    found: list[tuple[int, str, str]] = []
    for label, href in (info.get("urls") or {}).items():
        if not href:
            continue
        match = re.search(r"(\d{3,4})", str(label))
        height = int(match.group(1)) if match else 0
        found.append((height, str(label), absolute(str(href))))
    if not found:
        stream = info.get("stream_url")
        if stream and quality == "best":
            return "stream", absolute(str(stream))
        die("接口没有给出视频地址。")
    if quality == "best":
        found.sort(key=lambda item: item[0], reverse=True)
        return found[0][1], found[0][2]
    matched = [item for item in found if str(item[0]) == quality or quality in item[1]]
    if not matched:
        offered = "、".join(label for _, label, _ in found)
        die(f"没有 {quality} 这一档。接口给的是：{offered}")
    return matched[0][1], matched[0][2]


def plain_text(info: dict) -> str:
    raw = re.sub(r"<[^>]+>", " ", str(info.get("text") or ""))
    raw = unescape(raw)
    raw = re.sub(r"#[^#\n]{1,40}#", " ", raw)
    raw = re.sub(r"\s+", " ", raw).strip()
    sentence = re.split(r"[。！？!?]", raw, maxsplit=1)[0]
    return sentence[:36].strip(" .-_，,、")


def filename(info: dict, oid: str, label: str) -> str:
    author = re.sub(r"\s+", " ", str(info.get("author") or "weibo")).strip() or "weibo"
    title = plain_text(info)
    height = re.search(r"(\d{3,4})", label)
    suffix = f"{height.group(1)}p" if height else "video"
    stem = f"{author}-{title}-{suffix}" if title else f"{author}-{oid.replace(':', '-')}-{suffix}"
    stem = re.sub(r'[\\/:*?"<>|\n\r]+', " ", stem)
    stem = re.sub(r"\s+", " ", stem).strip()
    return f"{stem}.mp4"


def destination(out: str | None, name: str) -> Path:
    if out is None:
        path = Path.home() / "Downloads" / name
    else:
        chosen = Path(out).expanduser()
        path = chosen / name if chosen.is_dir() or out.endswith("/") else chosen
    if path.exists():
        for index in range(2, 100):
            candidate = path.with_name(f"{path.stem}-{index}{path.suffix}")
            if not candidate.exists():
                return candidate
        die(f"已经有太多同名文件：{path}")
    return path


def header_value(headers: str, name: str) -> str | None:
    blocks = re.split(r"\r?\n\r?\n", headers.strip())
    block = blocks[-1] if blocks else headers
    match = re.search(rf"(?im)^{re.escape(name)}:\s*(.+)$", block)
    return match.group(1).strip() if match else None


def last_status(headers: str) -> int:
    codes = re.findall(r"(?m)^HTTP/\S+\s+(\d+)", headers)
    return int(codes[-1]) if codes else 0


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    header_path = dest.with_suffix(dest.suffix + ".hdr")
    cmd = [
        "curl",
        "-L",
        "-A",
        UA,
        "-H",
        "Referer: https://weibo.com/",
        "-D",
        str(header_path),
        "-o",
        str(part),
        "-w",
        "%{http_code} %{size_download}",
        url,
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=None, text=True)
    headers = header_path.read_text(errors="replace") if header_path.exists() else ""
    header_path.unlink(missing_ok=True)
    status = last_status(headers)
    if proc.returncode != 0 or status != 200:
        detail = ""
        if part.exists() and part.stat().st_size < 800:
            detail = part.read_text(errors="replace")[:180]
        part.unlink(missing_ok=True)
        die(f"下载失败：HTTP {status or proc.returncode} {detail}".rstrip())
    content_type = (header_value(headers, "Content-Type") or "").lower()
    if "video" not in content_type and "octet-stream" not in content_type:
        part.unlink(missing_ok=True)
        die(f"下到的不是视频：{content_type or '未知类型'}")
    size = part.stat().st_size
    expected = header_value(headers, "Content-Length")
    if expected and expected.isdigit() and int(expected) != size:
        part.unlink(missing_ok=True)
        die(f"文件不完整：收到 {size} 字节，标称 {expected} 字节。不要续传，重新下。")
    if b"ftyp" not in part.read_bytes()[:32]:
        part.unlink(missing_ok=True)
        die("文件头不是 mp4。")
    part.replace(dest)


def probe(dest: Path) -> str:
    if shutil.which("ffprobe") is None:
        return ""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height",
            "-of",
            "json",
            str(dest),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return ""
    data = json.loads(proc.stdout)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    duration = float((data.get("format") or {}).get("duration") or 0)
    minutes, seconds = divmod(int(round(duration)), 60)
    bits = [f"时长: {minutes}:{seconds:02d}"]
    if video.get("width") and video.get("height"):
        bits.append(f"分辨率: {video['width']}x{video['height']}")
    codecs = " / ".join(item for item in (video.get("codec_name"), audio.get("codec_name")) if item)
    if codecs:
        bits.append(f"编码: {codecs}")
    return "\n".join(bits)


def main() -> None:
    parser = argparse.ArgumentParser(description="下载一条微博公开视频")
    parser.add_argument("url", help="tv/show 地址，或 1034:数字")
    parser.add_argument("-o", help="mp4 路径，或目录。默认 ~/Downloads")
    parser.add_argument("--quality", default="best", help="best、1080、720、480。默认 best")
    parser.add_argument("--dry-run", action="store_true", help="只打印信息，不下载")
    args = parser.parse_args()

    oid = parse_oid(args.url)
    info = fetch_info(oid)
    label, media = choose(info, args.quality)
    name = filename(info, oid, label)
    dest = destination(args.o, name)

    print(f"oid: {oid}")
    print(f"作者: {info.get('author') or ''}")
    print(f"时长: {info.get('duration') or ''}")
    print(f"清晰度: {label}")
    print(f"保存到: {dest}")
    if args.dry_run:
        return
    download(media, dest)
    size_mb = dest.stat().st_size / (1024 * 1024)
    print(f"大小: {size_mb:.1f}MB")
    extra = probe(dest)
    if extra:
        print(extra)


if __name__ == "__main__":
    main()
