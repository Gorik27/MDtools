#!/home/user/envs/GM/bin/python
import numpy as np
from matplotlib import pyplot as plt
import argparse
import provenance as pv


parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
parser.add_argument("-o", "--offset", type=float, default=None, help='offset plotted data (from 0 to 1)')
parser.add_argument("-m", "--mcout", type=str, default="mcmd.out", help='filename of thermo output')
parser.add_argument("-s", "--suffix", type=str, default="", help='common suffix in filenames of thermo and mcmd output (thermo<suffix>.out). ignore -f -m if given')
parser.add_argument("-f", action='store_true', default=False, help='plot dc/acc')
parser.add_argument("--cycles", action="store_true")
args = parser.parse_args()


if args.suffix:
    mcname = f"mcmd{args.suffix}.out"
else:
    mcname = args.mcout

plot_outname = f'plot_mcmd{args.suffix}.png'

pv.track(files_to_track=plot_outname)

with open(mcname) as f:
    l1 = f.readline().lstrip('# ')
    assert "mc" in l1
    # l2 = f.readline().lstrip('# ')
    # assert "num_MD_steps" in l2
    # header = l2.split()

    args_mc = l1.split()
    parallel_ens = ['sgc_par', 'vcsgc_par']
    if args_mc[1] in parallel_ens:
        
        md_steps_per_mc = int(args_mc[2])
        swap_fraction = float(args_mc[3]) 

        index = -1
        base_index = 6
        if args_mc[1] == 'sgc_par':
            span = 2
        elif args_mc[1] == 'vcsgc_par':
            span = 3

        n_elements = int(args_mc[base_index])
        species = []
        mus = []
        for i in range(n_elements):
            species.append(args_mc[base_index+1+i*span])
            mus.append(args_mc[base_index+1+i*span+1])
    else:
        print(f'WARNING: currently does not read number of steps from {args_mc[1]} ensemble; supporting ensembles: {parallel_ens}')
        md_steps_per_mc = None
        swap_fraction = None

    

df = np.loadtxt(mcname, comments='#')
N = len(df)
if not args.offset is None:
    if args.offset < 0 or args.offset >= 1:
        raise ValueError('offset must be >= 0 and < 1')
    n = int(round(N*args.offset))
else:
    n = 0
md_steps = df[n:, 0]
acc = df[n:, 1]
x = df[n:, 2:2+n_elements]

if (not md_steps_per_mc is None) and (not swap_fraction is None) and (not args.cycles):
    mc_macro_steps = md_steps/md_steps_per_mc * swap_fraction
else:
    mc_macro_steps = np.arange(len(df)-n)

"""
plotting
"""
plt.figure(dpi=300)
for i in range(1, n_elements):
    plt.plot(mc_macro_steps, x[:, i]*100, label=f'X_{species[i]}')
plt.legend()
if (not md_steps_per_mc is None) and (not swap_fraction is None) and (not args.cycles):
    plt.xlabel('MC macro steps')
else:
    plt.xlabel('MC cycles')
plt.ylabel('Concentration, %')
plt.savefig(plot_outname)
print(f'save plot to {plot_outname}')