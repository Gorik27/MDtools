#!/home/user/envs/GM/bin/python
import numpy as np
from matplotlib import pyplot as plt
import argparse
import provenance as pv
pv.write_sidecar()


parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
parser.add_argument("-o", "--offset", type=float, default=None, help='offset plotted data (from 0 to 1)')
parser.add_argument("-m", "--mcout", type=str, default="mcmd.out", help='filename of thermo output')
parser.add_argument("-s", "--suffix", type=str, default="", help='common suffix in filenames of thermo and mcmd output (thermo<suffix>.out). ignore -f -m if given')
parser.add_argument("-f", action='store_true', default=False, help='plot dc/acc')
args = parser.parse_args()

if args.suffix:
    mcname = f"mcmd{args.suffix}.out"
else:
    mcname = args.mcout


with open(mcname) as f:
    line1 = f.readline() # input
    line2 = f.readline() # header

    if not "mc" in line1:
        print(f"[WARNING] cannot read input line  in {mcname}")
    else:
        arg = line1.replace("#", "").strip().split(" ")
        assert arg[0] == "mc"
        ensemble = arg[1]
        md_steps_per_mc_step = int(arg[2])
        if ensemble in ["sgc_fast", "vcsgc_fast", "sgc_par", "vcsgc_par"]:
            swap_fraction = float(arg[3])
        else:
            swap_fraction = 1


df = np.loadtxt(mcname, comments='#')
md_steps = df[:, 0]
#mc_steps = md_steps/md_steps_per_mc_step
mc_steps = np.arange(len(df))
acc = df[:, 1]
x0 = df[:, 2]
x1 = df[:, 3]




plt.figure(dpi=300)
plt.plot(mc_steps, x1*100, label='X')
plt.legend()
plt.xlabel(f'MC macro steps')
plt.ylabel('Concentration, %')
if args.f:
    f = np.zeros(len(df)-1)
    mask = acc[1:]>0
    f[mask] = np.diff(x1)[mask]/acc[1:][mask]
    plt.twinx()
    plt.plot(mc_steps[1:], f, '.', color='black')
outname = f'plot_{mcname.replace(".out", "")}.png'
plt.savefig(outname)
print(f'save plot to {outname}')