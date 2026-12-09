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
from itertools import zip_longest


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
    solutes = []
    solute_ids = []

    for frame in range(pipeline.source.num_frames):
        raw_data = pipeline.source.compute(frame)
        total_atoms = raw_data.particles.count
        if total_atoms_glob is None:
            total_atoms_glob = total_atoms
        else:
            assert total_atoms_glob == total_atoms

        data = pipeline.compute(frame)
        ptypes = data.particles["Particle Type"]
        matrix = "Ag"
        matrix_id = ptypes.type_by_name(matrix).id
        for id in list(set(ptypes[:])):
            if id != matrix_id and not id in solute_ids:
                solute_ids.append(id)
                solutes.append(ptypes.type_by_id(id).name)
        
        #solute_atoms = (ptypes[:] != matrix_id).sum()
        structures = data.particles["Structure Type"][:]    
        types_c = ['FCC']
        unique_types, type_counts = np.unique(structures, return_counts=True)
        #struct_summary = dict(zip(map(lambda e: ptm_types[e], unique_types), map(int, type_counts)))
        atoms_gb = np.sum([type_counts[i] for i in range(len(type_counts)) 
                        if not ptm_types[unique_types[i]] in types_c])
        atoms_c  = np.sum([type_counts[i] for i in range(len(type_counts)) 
                        if ptm_types[unique_types[i]] in types_c])
        f_gb.append(atoms_gb/total_atoms)
        conc_gb.append([])
        conc_c.append([])

        for id in solute_ids:
            solute_structures = data.particles["Structure Type"][ptypes[:] == id]
            unique_types, type_counts = np.unique(solute_structures, return_counts=True)
            solute_atoms_gb = np.sum([type_counts[i] for i in range(len(type_counts)) 
                                    if not ptm_types[unique_types[i]] in types_c])
            solute_atoms_c  = np.sum([type_counts[i] for i in range(len(type_counts)) 
                                    if ptm_types[unique_types[i]] in types_c])
            conc_gb[-1].append(solute_atoms_gb/atoms_gb)
            conc_c[-1].append(solute_atoms_c/atoms_c)
            
        
        timestep = data.attributes.get("Timestep", frame)
        if verbose:
            print(f"Frame {frame} (Step {timestep}) | Matrix: {matrix} | Solutes: {" ".join(solutes)} | "+
                f"Concentrations | GB: {" ".join(map(str, conc_gb[-1]))} | C: {" ".join(map(str, conc_c[-1]))}")

    conc_gb = np.array(list(zip_longest(*conc_gb, fillvalue=0))).T
    conc_c = np.array(list(zip_longest(*conc_c, fillvalue=0))).T
    return conc_gb, conc_c, f_gb, solutes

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

    conc_gb, conc_c, f_gb, solutes = process(fname)
    if len(conc_gb) > 1:
        plt.figure(figsize=(10, 5))
        plt.subplot(121)
        for i in range(len(solutes)):
            p = plt.plot(conc_gb[:, i]*100, label=f'GB {solutes[i]}')
            plt.plot(conc_c[:, i]*100, label=f'C {solutes[i]}', color=p[0].get_color(), linestyle='--')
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
        s_xgb = ''
        for i in range(len(solutes)):
            s_xgb += solutes[i] + f" {conc_gb[0][i]*100:.2f}% | "
        s_xc = ''
        for i in range(len(solutes)):
            s_xc += solutes[i] + f" {conc_c[0][i]*100:.2f}% | "
        print(f"X_gb: {s_xgb}\nX_c : {s_xc}\nf_gb: {f_gb[0]:.3f}")

