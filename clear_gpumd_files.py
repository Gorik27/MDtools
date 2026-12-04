#!/home/user/envs/GM/bin/python
import os


files = ["dump.xyz", "restart.xyz", "thermo.out", "plot_thermo.png", "neighbor.out", "mcmd.out", "plot_mcmd.png"]
for file in files:
    src = file
    if os.path.exists(src):
        os.remove(src)
    else:
        print(f"[INFO]: not found {src}")
