#!/home/user/envs/GM/bin/python
from ovito.io import import_file
from ovito.modifiers import (
    PolyhedralTemplateMatchingModifier,
    ExpressionSelectionModifier,
    SelectTypeModifier,
    DeleteSelectedModifier,
)
import numpy as np
from matplotlib import pyplot as plt
import argparse
import provenance as pv



def process(fname, verbose=True):
    pipeline = import_file(fname)

    ptm = PolyhedralTemplateMatchingModifier(
        rmsd_cutoff=0.1,  # Порог RMSD
        output_rmsd=True,
        output_orientation=False,
    )
    pipeline.modifiers.append(ptm)
    ptm_types = {0:'Other', 1:'FCC', 2:'HCP', 3:'BCC', 4:'ICO', 5:'SC', 6:'CubicDiamond', 7:'HexDiamond'}

    """ # Выделение атомов по условию (маске)
    # expr_sel = ExpressionSelectionModifier(expression="StructureType != 1")
    # pipeline.modifiers.append(expr_sel)
    select_type = SelectTypeModifier(
        property="Particle Type",
        types={"Ag"},
    )
    pipeline.modifiers.append(select_type)

    # Удаление выделенных атомов
    del_sel = DeleteSelectedModifier()
    pipeline.modifiers.append(del_sel) """

    f_gb = []
    conc_gb = []
    conc_c = []
    total_atoms_glob = None

    for frame in range(pipeline.source.num_frames):
        raw_data = pipeline.source.compute(frame)
        total_atoms = raw_data.particles.count
        if total_atoms_glob is None:
            total_atoms_glob = total_atoms
        else:
            assert total_atoms_glob == total_atoms

        data = pipeline.compute(frame)
        ptypes = data.particles["Particle Type"]
        matrix_id = ptypes.type_by_name("Ag").id
        
        solute_atoms = (ptypes[:] != matrix_id).sum()

        solute_structures = data.particles["Structure Type"][ptypes[:] != matrix_id]
        structures = data.particles["Structure Type"][:]

    
        types_c = ['FCC']

        unique_types, type_counts = np.unique(solute_structures, return_counts=True)
        solute_struct_summary = dict(zip(map(lambda e: ptm_types[e], unique_types), map(int, type_counts)))
        solute_atoms_gb = np.sum([type_counts[i] for i in range(len(type_counts)) 
                                if not ptm_types[unique_types[i]] in types_c])
        solute_atoms_c  = np.sum([type_counts[i] for i in range(len(type_counts)) 
                                if ptm_types[unique_types[i]] in types_c])

        unique_types, type_counts = np.unique(structures, return_counts=True)
        struct_summary = dict(zip(map(lambda e: ptm_types[e], unique_types), map(int, type_counts)))
        atoms_gb = np.sum([type_counts[i] for i in range(len(type_counts)) 
                        if not ptm_types[unique_types[i]] in types_c])
        atoms_c  = np.sum([type_counts[i] for i in range(len(type_counts)) 
                        if ptm_types[unique_types[i]] in types_c])

        conc_gb.append(solute_atoms_gb/atoms_gb)
        conc_c.append(solute_atoms_c/atoms_c)
        f_gb.append(atoms_gb/total_atoms)
        
        timestep = data.attributes.get("Timestep", frame)
        if verbose:
            print(f"Frame {frame} (Step {timestep}): {solute_atoms} solute atoms"+
                f"| GB: {solute_atoms_gb} | C: {solute_atoms_c} | PTM breakdown: {struct_summary}")
    return conc_gb, conc_c, f_gb

if __name__ == "__main__":
    parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("-s", "--suffix", default='', help='add <suffix> to file names of input and output')
    parser.add_argument("-r", "--restart", action='store_true', help='use restart<suffix>.xyz instead of dump<suffix>.xyz')
    args = parser.parse_args()

    plot_outname = f'segregation{args.suffix}.png'
    pv.track(files_to_track=plot_outname)

    if args.restart:
        fname = f"restart{args.suffix}.xyz"
    else:
        fname = f"dump{args.suffix}.xyz"

    conc_gb, conc_c, f_gb = process(fname)

    if len(conc_gb) > 1:
        conc_gb = np.array(conc_gb)
        conc_c = np.array(conc_c)
        plt.figure(figsize=(10, 5))
        plt.subplot(121)
        plt.plot(conc_gb*100, label='GB')
        plt.plot(conc_c*100, label='C')
        plt.ylim((0, None))
        plt.xlabel('Frame')
        plt.ylabel('Concentration, at. %')
        plt.legend()
        plt.subplot(122)
        plt.plot(f_gb, color='black')
        plt.xlabel('Frame')
        plt.ylabel('GB fraction')
        plt.gcf().tight_layout()
        plt.savefig(plot_outname)
        print(f'save plot to {plot_outname}')
    else:
        print(f"X_gb: {conc_gb[0]*100:.2f}%\nX_c: {conc_c[0]*100:.2f}%\nf_gb: {f_gb[0]:.3f}")

