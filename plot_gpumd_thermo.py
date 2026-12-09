#!/home/user/envs/GM/bin/python
import numpy as np
from matplotlib import pyplot as plt
import argparse
import provenance as pv



parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
parser.add_argument("-o", "--offset", type=float, default=None, help='offset plotted data (from 0 to 1)')
parser.add_argument("-l", "--lenght", action='store_true', help='plot box lenght')
parser.add_argument("-f", "--fname", type=str, default="thermo.out", help='filename of thermo output')
args = parser.parse_args()

plot_outname = 'plot_thermo.png'
pv.track(files_to_track=plot_outname)


dt_output = None
time_unit = 'fs'
dump_each = None
columns = None

fname = args.fname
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
if not args.offset is None:
    if args.offset < 0 or args.offset >= 1:
        raise ValueError('offset must be >= 0 and < 1')
    n = int(round(N*args.offset))
else:
    n = 0

step = np.arange(n, N)*dump_each
time = step*dt

print(f"Found {len(df)} lines in {args.fname}")
if n>0:
    print(f"Plot {len(df)-n} lines")

if columns:
    T = df[n:, columns.index('T')]
    pe = df[n:, columns.index('PE')]
    if args.lenght:
        a = df[n:, columns.index('ax')]
        b = df[n:, columns.index('by')]
        c = df[n:, columns.index('cz')]
else: # T KE PE sxx syy szz syz sxz sxy ax ay az bx by bz cx cy cz
    T = df[n:, 0]
    pe = df[n:, 2]
    if args.lenght:
        a = df[n:, 9]
        b = df[n:, 13]
        c = df[n:, 17]

plt.figure(figsize=(10, 5), dpi=300)
if args.lenght:
    plt.subplot(121)
plt.plot(time, pe, label='PE')
plt.xlabel(f'Time, {time_unit}')
plt.ylabel('Energy, eV')
plt.twinx()
plt.plot(time, T, label='T', color='red')
plt.ylabel('Temperature, K')
if args.lenght:
    plt.subplot(122)
    plt.plot(time, a, label='a')
    plt.plot(time, b, label='b')
    plt.plot(time, c, label='c')
    plt.legend()
    plt.xlabel(f'Time, {time_unit}')
    plt.ylabel('Lenght, A')
    #plt.twinx()
    #plt.plot(time, a/c, label='a/c', color='black', linestyle='--')
    plt.tight_layout()
    
plt.savefig(plot_outname)
print(f'save plot to {plot_outname}')