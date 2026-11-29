#!/usr/bin/env python3
"""把去重后的帧按相似度聚成「幻灯片页」，每页输出代表帧。

用法：
  python3 cluster_pages.py --keep <sample_dedup 的保留帧目录> --interval 5 \
      --out /tmp/pages.json

行为：
  1. 对每帧算 16x16 灰度签名
  2. 顺序扫描：与当前页代表帧的平均绝对差 < --threshold 则归入本页，
     否则新开一页
  3. 每页取中间时刻的一帧做代表（rep_file），并给出该页的起止采样时刻
  4. 结果写 JSON：[{start, end, rep_file, rep_time}, ...]，时刻为秒

页数与采样间隔有关：间隔越短页边界越准，0.4s 采样可视为页级边界。
"""
import argparse
import array
import json
import os
import re
import subprocess


def gray_sig(path: str, size: int = 16) -> array.array:
    out = subprocess.run(
        ['ffmpeg', '-i', path, '-vf', f'scale={size}:{size}',
         '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
        capture_output=True).stdout
    return array.array('B', out[: size * size])


def dist(a: array.array, b: array.array) -> float:
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def frame_time(name: str, interval: float) -> float:
    m = re.search(r'f(\d+)', name)
    if not m:
        raise ValueError(f'无法从文件名解析采样序号: {name}')
    k = int(m.group(1))
    return (k - 1) * interval + interval / 2.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep', required=True)
    ap.add_argument('--interval', type=float, default=5.0)
    ap.add_argument('--threshold', type=float, default=7.0)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()

    files = sorted(f for f in os.listdir(args.keep) if f.endswith('.png'))
    if not files:
        print(f'ERROR: {args.keep} 里没有 png', file=sys.stderr)
        return 2

    pages = []  # [ {'sig', 'times': [...], 'files': [...], 'rep': name} ]
    for f in files:
        t = frame_time(f, args.interval)
        s = gray_sig(os.path.join(args.keep, f))
        if pages and dist(s, pages[-1]['sig']) < args.threshold:
            pages[-1]['times'].append(t)
            pages[-1]['files'].append(f)
        else:
            pages.append({'sig': s, 'times': [t], 'files': [f], 'rep': f})

    result = []
    for pg in pages:
        mid = pg['files'][len(pg['files']) // 2]
        result.append({
            'start': min(pg['times']),
            'end': max(pg['times']),
            'rep_file': mid,
            'rep_time': frame_time(mid, args.interval),
        })

    with open(args.out, 'w') as fh:
        json.dump(result, fh, indent=1)
    print(f'{len(result)} pages -> {args.out}')
    return 0


if __name__ == '__main__':
    sys_exit = 0
    try:
        sys_exit = main()
    except ValueError as e:
        print(f'ERROR: {e}', file=sys.stderr)
        sys_exit = 2
    import sys
    sys.exit(sys_exit)
