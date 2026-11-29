#!/usr/bin/env python3
"""均匀采样视频帧并感知哈希去重。

用途：讲解类（幻灯片/录屏）视频的场景切变检测常常检不出切点，
改用固定间隔采样 + 8x8 灰度签名去重，得到内容各不相同的候选帧。

用法：
  python3 sample_dedup.py --video <视频路径> --interval 5 --keep <保留帧目录>

行为：
  1. ffmpeg 按 fps=1/<interval> 采样到 <keep>.work/grid/f%04d.png（缩放到 --width 宽）
  2. 对每帧算 8x8 灰度签名，与已保留帧比平均绝对差，< --threshold 视为重复丢弃
  3. 保留帧用硬链接放进 <keep>，文件名不变（f%04d.png，序号即采样序）
  4. 第 k 帧的采样中点时刻 = (k-1)*interval + interval/2

退出码非 0 = 失败；保留帧数打到 stdout 最后一行。
"""
import argparse
import os
import subprocess
import sys
import shutil
import array


def gray_sig(path: str, size: int = 8) -> array.array:
    out = subprocess.run(
        ['ffmpeg', '-i', path, '-vf', f'scale={size}:{size}',
         '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
        capture_output=True).stdout
    return array.array('B', out[: size * size])


def dist(a: array.array, b: array.array) -> float:
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--interval', type=float, default=5.0)
    ap.add_argument('--keep', required=True, help='保留帧输出目录（必须不存在或为空）')
    ap.add_argument('--width', type=int, default=1280)
    ap.add_argument('--threshold', type=float, default=4.0,
                    help='8x8 灰度平均绝对差阈值，小于它判为重复')
    args = ap.parse_args()

    work = args.keep.rstrip('/') + '.work'
    for d in (work, args.keep):
        if os.path.exists(d) and os.listdir(d):
            print(f'ERROR: {d} 已存在且非空，先清掉再跑', file=sys.stderr)
            return 2
    os.makedirs(work, exist_ok=True)
    os.makedirs(args.keep, exist_ok=True)

    grid = os.path.join(work, 'grid')
    os.makedirs(grid, exist_ok=True)
    vf = f'fps=1/{args.interval},scale={args.width}:-2'
    r = subprocess.run(
        ['ffmpeg', '-y', '-i', args.video, '-vf', vf, '-fps_mode', 'vfr',
         os.path.join(grid, 'f%04d.png')],
        capture_output=True, text=True)
    if r.returncode != 0:
        print('ERROR: ffmpeg 采样失败:\n' + r.stderr[-800:], file=sys.stderr)
        return 1

    files = sorted(f for f in os.listdir(grid) if f.endswith('.png'))
    kept = 0
    kept_sigs = []
    for f in files:
        src = os.path.join(grid, f)
        s = gray_sig(src)
        if any(dist(s, k) < args.threshold for k in kept_sigs):
            continue
        kept_sigs.append(s)
        os.link(src, os.path.join(args.keep, f))
        kept += 1

    shutil.rmtree(work, ignore_errors=True)
    print(f'kept {kept}/{len(files)} frames -> {args.keep}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
