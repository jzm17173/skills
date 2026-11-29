#!/usr/bin/env python3
"""把代表帧转成 JPG 落到文档 assets 目录，并核对引用与文件一一对应。

用法：
  python3 export_assets.py --pages /tmp/pages.json --keep <保留帧目录> \
      --assets <文档同目录的 assets 路径>

行为：
  1. 按 pages.json 顺序，把每页代表帧转成 <assets>/slide-NN.jpg（-q:v 4）
  2. 转完打印总数

文档里的图片引用写法固定为 assets/slide-NN.jpg，编号从 00 起按页序递增，
与 pages.json 的页序一一对应。
"""
import argparse
import json
import os
import subprocess


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--pages', required=True)
    ap.add_argument('--keep', required=True)
    ap.add_argument('--assets', required=True)
    args = ap.parse_args()

    pages = json.load(open(args.pages))
    if not pages:
        print('ERROR: pages.json 为空', file=sys.stderr)
        return 2
    os.makedirs(args.assets, exist_ok=True)

    for i, p in enumerate(pages):
        src = os.path.join(args.keep, p['rep_file'])
        dst = os.path.join(args.assets, f'slide-{i:02d}.jpg')
        r = subprocess.run(['ffmpeg', '-y', '-i', src, '-q:v', '4', dst],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(f'ERROR: 第 {i} 页转 JPEG 失败:\n' + r.stderr[-400:],
                  file=sys.stderr)
            return 1

    n = len([f for f in os.listdir(args.assets) if f.endswith('.jpg')])
    print(f'exported {len(pages)} slides -> {args.assets} (dir has {n} jpg)')
    if n != len(pages):
        print('ERROR: assets 目录里有旧文件，数量与页数不一致，先清掉',
              file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
