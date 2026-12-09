#!/home/user/envs/GM/bin/python
import pathlib
import shutil
import argparse
import numpy as np
import subprocess
import time
import provenance as pv


parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
parser.add_argument("element", type=str)
parser.add_argument("mu_1", type=float)
parser.add_argument("mu_2", type=float)
parser.add_argument("-n", "--num", type=int, default=10, help="number of mu points to simulate")
parser.add_argument("-i", "--structure", type=str, default='minimized.xyz', help='stucture to run')
parser.add_argument("-Tmc", "--temp-mc", dest="T_mc", type=float, default=300, help='_')
parser.add_argument("-Tmd", "--temp-md", dest="T_md", type=float, default=10, help='_')
parser.add_argument("-d", "--nd", type=int, default=6, help='number of domains (d x d x d)')
parser.add_argument("-k", "--kappa", type=float, default=0, help='_')
parser.add_argument("-s", "--steps", type=int, default=200000, help='_')
parser.add_argument("--num-dumps", type=int, default=0, help='_')
parser.add_argument("--mc-steps", dest="mc_steps", type=float, default=10, help='_')
parser.add_argument("--swap", dest="swap_fraction", type=float, default=0.1, help='_')
parser.add_argument("-m", "--matrix", type=str, default='Ag', help='_')
parser.add_argument("--potpath", type=str, default='/media/user/HDD/Projects/Potentials', help='_')
parser.add_argument("-p", "--potential", type=str, default='UNEP_v1.txt', help='_')
parser.add_argument("-c", "--continous", default=False, action="store_true", help='_')
parser.add_argument("-v", "--velocity", action="store_true", help="generate new velocities at start with kinetic energy = 2*T_md")
args = parser.parse_args()

results_dir_name = "results"
pv.track(outdir=results_dir_name, files_to_track=["mcmd.out", "thermo.out", "run.in", "output.txt", "dump.xyz", "restart.xyz"])

if args.kappa != 0:
    ensemble = "vcsgc_fast"
    kappa = args.kappa
    domains = ""
else:
    ensemble = "sgc_par"
    kappa = ""
    nd = args.nd
    domains = f"{nd} {nd} {nd}"

if args.num_dumps == 0:
    dump_arg = ""
else:
    dump_each = int(np.floor(args.steps/args.num_dumps))
    dump_arg = f"dump_exyz {dump_each}"

GPUMD_BIN = "gpumd_parallel"

if args.velocity:
    velocity_arg = f'velocity {args.T_md*2}'
else:
    velocity_arg = ''   


pot_path = pathlib.Path(args.potpath)
if not pot_path.is_dir():
    raise ValueError('Cannot find directory with potentials! Provide actual path')
potential = pathlib.Path(args.potential)
if not (pot_path/potential).exists():
    raise ValueError('Cannot find potential! Provide actual path')

work_dir = pathlib.Path("running")
work_dir.mkdir(exist_ok=True)
results_dir = pathlib.Path(results_dir_name)
results_dir.mkdir(exist_ok=True)

input_file = work_dir/pathlib.Path("run.in")
model_file = work_dir/pathlib.Path("model.xyz")
initial_model_file = pathlib.Path(args.structure)
shutil.copy(initial_model_file, model_file)

def make_input_file(mu):
    input = f"""#auto MC 
potential {pot_path/potential}

time_step 1

ensemble nvt_mttk temp {args.T_md} {args.T_md}

dump_thermo {args.mc_steps}
dump_restart {args.steps}
{dump_arg}

mc {ensemble} {args.mc_steps} {args.swap_fraction} {args.T_mc} {args.T_mc} 2 {args.matrix} 0.0 {args.element} {mu} {kappa} {domains}

{velocity_arg}

run {args.steps}
"""
    return input


mus = np.round(np.linspace(args.mu_1, args.mu_2, args.num), 2)
mus = np.sort(mus)[::-1]
print(f'\\mu grid ({len(mus)} points): {mus}')
print('\nStart calculations')
for i, mu in enumerate(mus):
    for f_out in ["mcmd.out", "thermo.out", "restart.xyz", "run.in", "output.txt", "neighbor.out"]:
        f = work_dir/pathlib.Path(f_out)
        if f.exists(): f.unlink()

    input_file.write_text(make_input_file(mu))
    outfile = work_dir/pathlib.Path("output.txt")

    start_time = time.time()
    with open(outfile, 'w') as f:
        #process = subprocess.run(GPUMD_BIN, cwd=work_dir, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        process = subprocess.run(GPUMD_BIN, cwd=work_dir, stdout=f, stderr=f, text=True)
    if process.returncode != 0:
        raise Exception(f"Error in GPUMD, see logfile: {outfile}")
        
    
    print(f"Iteration #{i}/{len(mus)} finished. Elapsed time: {time.time() - start_time:.1f} s")

    for f_out in ["mcmd.out", "thermo.out", "run.in", "output.txt", "dump.xyz"]:
        f = work_dir/pathlib.Path(f_out)
        if f.exists(): 
            dst = results_dir/pathlib.Path(f.stem+f"_{mu}"+f.suffix)
            shutil.move(f, dst)

    f = work_dir/pathlib.Path("restart.xyz")
    if f.exists(): 
        dst1 = results_dir/pathlib.Path(f.stem+f"_{mu}"+f.suffix)
        shutil.copy(f, dst1)
        if args.continous:
            dst2 = work_dir/pathlib.Path("model.xyz")
            shutil.copy(f, dst2)
        

print("All done")