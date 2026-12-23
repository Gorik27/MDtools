#!/home/user/envs/GM/bin/python
import numpy as np
from matplotlib import pyplot as plt
import argparse
import pathlib
import provenance as pv


def read_thermo(fname, offset=None, t_scale=1.0):
    dt_output = None
    time_unit = 'steps'
    dump_each = None
    columns = None

    with open(fname) as f:
        for line in f.readlines():
            if not "#" in line:
                break
            if 'columns' in line:
                columns = line.replace('#', '').replace('columns', '').strip().split()
            if 'dump_thermo' in line:
                dump_each = int(line.replace('#', '').replace('dump_thermo', '').strip())
            if 'dt_output' in line:
                dt_output, time_unit = line.replace('#', '').replace('dt_output', '').strip().split()
                dt_output = float(dt_output)

    if dump_each:
        dt = dt_output/dump_each
    else:
        dt = 1
        dump_each = 1

    df = np.loadtxt(fname)

    N = len(df)
    if not offset is None:
        if offset < 0 or offset >= 1:
            raise ValueError('offset must be >= 0 and < 1')
        n = int(round(N*offset))
    else:
        n = 0

    step = np.arange(n, N)*dump_each*t_scale
    time = step*dt

    if columns:
        T = df[n:, columns.index('T')]
        pe = df[n:, columns.index('PE')]
    else: # T KE PE sxx syy szz syz sxz sxy ax ay az bx by bz cx cy cz
        T = df[n:, 0]
        pe = df[n:, 2]

    return time, T, pe, time_unit


def read_mcmd(fname, offset=None, cycles=False, t_scale=1.0):
    with open(fname) as f:
        l1 = f.readline().lstrip('# ')
        assert "mc" in l1
        # l2 = f.readline().lstrip('# ')
        # assert "num_MD_steps" in l2
        # header = l2.split()

        args_mc = l1.split()
        parallel_ens = ['sgc_par', 'vcsgc_par']
        n_elements = None
        species = []
        mus = []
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
            for i in range(n_elements):
                species.append(args_mc[base_index+1+i*span])
                mus.append(args_mc[base_index+1+i*span+1])
        else:
            print(f'WARNING: currently does not read number of steps from {args_mc[1]} ensemble; supporting ensembles: {parallel_ens}')
            md_steps_per_mc = None
            swap_fraction = None

    df = np.loadtxt(fname, comments='#')
    N = len(df)
    if not offset is None:
        if offset < 0 or offset >= 1:
            raise ValueError('offset must be >= 0 and < 1')
        n = int(round(N*offset))
    else:
        n = 0
    md_steps = df[n:, 0] * t_scale
    acc = df[n:, 1]
    x = df[n:, 2:2+n_elements]

    if (not md_steps_per_mc is None) and (not swap_fraction is None) and (not cycles):
        mc_macro_steps = md_steps/md_steps_per_mc * swap_fraction
    else:
        mc_macro_steps = np.arange(len(df)-n)*t_scale

    return mc_macro_steps, x, n_elements, species, acc


parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
parser.add_argument("-o", "--offset", type=float, default=None, help='offset plotted data (from 0 to 1)')
parser.add_argument("-T", "--temp", dest="plot_T", action="store_true", help="plot temperature")
parser.add_argument("-A", "--acc", dest="plot_A", action="store_true", help="plot acceptance")
parser.add_argument("-f", "--fname", type=str, default="thermo.out", help='filename of thermo output')
parser.add_argument("-m", "--mcout", type=str, default="mcmd.out", help='filename of thermo output')
parser.add_argument("-s", "--suffix", type=str, default="", help='common suffix in filenames of thermo and mcmd output (thermo<suffix>.out). ignore -f -m if given')
parser.add_argument("--cycles", action="store_true")
parser.add_argument("-c", "--compare-dir", type=str, default=None, help='path to project directory for comparison')
parser.add_argument("-ct", "--compare-thermo", type=str, default="thermo.out", help='filename of thermo output in compare directory')
parser.add_argument("-cm", "--compare-mcout", type=str, default="mcmd.out", help='filename of mcmd output in compare directory')
parser.add_argument("--clip", dest="compare_clip", action="store_true", help='plot only comparison points with time <= max time of current data')
parser.add_argument("--t-scale", dest='compare_t_scale', type=float, default=1.0, help='scale comparison steps: t_new = t_scale * t_compare')
args = parser.parse_args()



if args.suffix:
    fname = f"thermo{args.suffix}.out"
    mcname = f"mcmd{args.suffix}.out"

else:
    fname = args.fname
    mcname = args.mcout

plot_outname = f'plot_mcmd{args.suffix}.png'
plot_comp_outname = f'plot_mcmd{args.suffix}_comp.png'

pv.track(files_to_track=[plot_outname, plot_comp_outname])

"""
read thermo output
"""
time, T, pe, time_unit = read_thermo(fname, args.offset)

"""
read mdmc output
"""
mc_macro_steps, x, n_elements, species, acc = read_mcmd(mcname, args.offset, args.cycles)

"""
read comparison data
"""
comp_time = comp_T = comp_pe = None
comp_mc_macro_steps = comp_x = comp_acc = None

if args.compare_dir is not None:
    compare_dir = pathlib.Path(args.compare_dir)
    comp_fname = compare_dir / args.compare_thermo
    comp_mcname = compare_dir / args.compare_mcout

    comp_time, comp_T, comp_pe, _ = read_thermo(comp_fname, args.offset, args.compare_t_scale)
    comp_mc_macro_steps, comp_x, comp_n_elements, comp_species, comp_acc = read_mcmd(
        comp_mcname, args.offset, args.cycles, args.compare_t_scale)

    if args.compare_clip:
        mask = comp_time <= np.max(time)
        comp_time, comp_T, comp_pe = comp_time[mask], comp_T[mask], comp_pe[mask]
        mask = comp_mc_macro_steps <= np.max(mc_macro_steps)
        comp_mc_macro_steps, comp_x, comp_acc = comp_mc_macro_steps[mask], comp_x[mask], comp_acc[mask]

"""
plotting
"""
a = 0.2
plt.figure(figsize=(10, 5), dpi=300)
plt.subplot(121)
plt.plot(time, pe, label='PE', color='C0')
if comp_pe is not None:
    plt.plot(comp_time, comp_pe, '.', alpha=a, label='PE (compare)', color='C5')
plt.xlabel(f'Time, {time_unit}')
plt.ylabel('Energy, eV')
plt.legend()
if args.plot_T:
    plt.twinx()
    plt.plot(time, T, label='T', color='red')
    if comp_T is not None:
        plt.plot(comp_time, comp_T, label='T (compare)', color='red', linestyle='--')
    plt.ylabel('Temperature, K')
plt.subplot(122)
for i in range(1, n_elements):
    plt.plot(mc_macro_steps, x[:, i]*100, label=f'X_{species[i]}', color=f'C{i-1}')
if comp_x is not None:
    for i in range(1, comp_n_elements):
        plt.plot(comp_mc_macro_steps, comp_x[:, i]*100, '.', alpha=a, 
                 label=f'X_{comp_species[i]} (compare)', color=f'C{5-(i-1)}', linestyle='--')
plt.legend(loc='lower left')
if (not args.cycles):
    plt.xlabel('MC macro steps')
else:
    plt.xlabel('MC cycles')
plt.ylabel('Concentration, %')
if args.plot_A:
    plt.twinx()
    plt.plot(mc_macro_steps, acc*100, label='acc', color='red')
    if comp_acc is not None:
        plt.plot(comp_mc_macro_steps, comp_acc*100, label='acc (compare)', 
                 alpha=a, color='brown', linestyle='--')
    plt.ylabel('acceptance, %')
    plt.legend(loc='lower right')
    plt.yscale('log')

plt.tight_layout()
if args.compare_dir is not None:
    plt.savefig(plot_comp_outname)
    print(f'save compare plot to {plot_comp_outname}')
else:
    plt.savefig(plot_outname)
    print(f'save compare plot to {plot_outname}')

if args.compare_dir is not None:
    plt.figure(figsize=(10, 5), dpi=300)
    plt.subplot(121)
    plt.plot(time, pe, label='PE', color='C0')
    plt.xlabel(f'Time, {time_unit}')
    plt.ylabel('Energy, eV')
    plt.legend()
    if args.plot_T:
        plt.twinx()
        plt.plot(time, T, label='T', color='red')
        plt.ylabel('Temperature, K')
    plt.subplot(122)
    for i in range(1, n_elements):
        plt.plot(mc_macro_steps, x[:, i]*100, label=f'X_{species[i]}', color=f'C{i-1}')
    plt.legend()
    if (not args.cycles):
        plt.xlabel('MC macro steps')
    else:
        plt.xlabel('MC cycles')
    plt.ylabel('Concentration, %')
    if args.plot_A:
        plt.twinx()
        plt.plot(mc_macro_steps, acc*100, label='acc', color='red')
        plt.ylabel('acceptance, %')
        plt.yscale('log')
    plt.tight_layout()
    plt.savefig(plot_outname)
    print(f'save plot to {plot_outname}')