#!/home/user/envs/GM/bin/python
import argparse
import shutil
import os


parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
parser.add_argument("name", type=str, help='add this name to restart, thermo.out, dump, run.in and plot_thermo.png files')
parser.add_argument("-v", "--verbose", action='store_true')

args = parser.parse_args()

files = ["dump.xyz", "restart.xyz", "thermo.out", "plot_thermo.png"]
for file in files:
    src = file
    dst = src.split('.')
    dst = dst[0]+f"_{args.name}."+dst[1]
    if os.path.exists(src):
        shutil.move(src, dst)
        if args.verbose:
            print(f"[LOG]: rename {src} to {dst}")
    else:
        print(f"[INFO]: not found {src}")

src = "run.in"
if os.path.exists(src):
    dst = src.split('.')
    dst = dst[0]+f"_{args.name}."+dst[1]
    shutil.copy(src, dst)
    if args.verbose:
        print(f"[LOG]: copy {src} as {dst}")
else:
    print(f"[INFO]: not found {src}")

src = "neighbor.out"
if os.path.exists(src):
    os.remove(src)
    if args.verbose:
            print(f"[LOG]: remove {src}")
