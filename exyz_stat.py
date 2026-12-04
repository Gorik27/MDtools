#!/home/user/envs/GM/bin/python
"""Парсер extended XYZ (потоковый): число атомов, число фреймов,
время каждого фрейма, размер файла и дата последней записи."""

import argparse
import os
import re
import sys
from datetime import datetime
import pydoc


TIME_RE = re.compile(r'Time\s*=\s*([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)')

def human_size(b):
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if b < 1024:
            return f"{b:.2f} {unit}"
        b /= 1024
    return f"{b:.2f} PB"

def human_time(t):
    if t:
        for unit in ('fs', 'ps'):
            if t < 1000:
                return f"{t:.2f} {unit}"
            t /= 1000
        return f"{t:.2f} ns"
    else:
        t

def parse_xyz(path):
    stat = os.stat(path)

    times = []
    natoms = None
    nframes = 0

    with open(path, 'r') as f:
        while True:
            header = f.readline()
            if not header:
                break
            header = header.strip()
            if not header:
                continue  # пустые строки между фреймами

            try:
                cur_n = int(header)
            except ValueError:
                # не начало фрейма — пропускаем строку
                continue

            comment = f.readline()
            if not comment:
                break

            m = TIME_RE.search(comment)
            time = human_time(float(m.group(1)) if m else None)
            times.append(time)

            if natoms is None:
                natoms = cur_n
            nframes += 1

            # стрим-пропуск строк с атомами, без хранения в памяти
            for _ in range(cur_n):
                if not f.readline():
                    break

    return {
        'natoms': natoms,
        'nframes': nframes,
        'times': times,
        'size': stat.st_size,
        'mtime': stat.st_mtime,
    }


def main():
    ap = argparse.ArgumentParser(
        description='Парсер extended XYZ (потоковый)'
    )
    ap.add_argument('-f', '--file', default='dump.xyz', required=False, help='путь к .xyz файлу')
    ap.add_argument('--times-only', action='store_true',
                    help='вывести только список времён')
    ap.add_argument('--pager', dest='pager', action='store_true', default=None,
                    help='принудительно использовать пейджер')
    ap.add_argument('--no-pager', dest='pager', action='store_false',
                    help='никогда не использовать пейджер')
    args = ap.parse_args()

    if not os.path.isfile(args.file):
        print(f'Error: {args.file} not found', file=sys.stderr)
        sys.exit(1)

    info = parse_xyz(args.file)

    # --times-only всегда идёт в stdout: он для пайпов (head/grep/awk)
    if args.times_only:
        for t in info['times']:
            print(t)
        return

    out = []
    out.append(f"Atoms:        {info['natoms']}")
    out.append(f"Frames:       {info['nframes']}")
    out.append("Times:")
    for idx, t in enumerate(info['times']):
        out.append(f"  frame {idx:>6}: Time = {t}")
    out.append(f"File size:    {human_size(info['size'])} ({info['size']} bytes)")
    out.append(f"Last modified: {datetime.fromtimestamp(info['mtime']).isoformat(sep=' ')}")
    text = "\n".join(out) + "\n"

    use_pager = args.pager
    if use_pager is None:
        use_pager = sys.stdout.isatty()   # по умолчанию — только в терминале

    if use_pager:
        pydoc.pager(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()