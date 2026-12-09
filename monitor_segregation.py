#!/home/user/envs/GM/bin/python
import os
import time
import signal
import subprocess
import numpy as np
from matplotlib import pyplot as plt
from ovito.io import import_file
from ovito.modifiers import PolyhedralTemplateMatchingModifier
import argparse
import provenance as pv


plot_outname = 'segregation.png'
pv.track(files_to_track=plot_outname)


# --- НАСТРОЙКИ МОНИТОРИНГА И СХОДИМОСТИ ---
DUMP_FILE = "dump.xyz"
SIM_PROCESS_NAME = "gpumd"  # Имя процесса симуляции (например, "gpumd" или "lmp")
CHECK_INTERVAL = 60.0        # Как часто проверять файл (в секундах)

WINDOW_SIZE = 20            # Окно кадров для оценки плато (последние N кадров)
TOLERANCE = 0.001           # Порог std (стандартного отклонения) для сходимости (0.1 ат.%)
MIN_FRAMES = 20             # Минимум кадров до начала проверки сходимости
# -------------------------------------------

def stop_simulation(process_name):
    """Находит и мягко останавливает процесс моделирования."""
    try:
        # Получаем список PID по имени процесса
        pids = subprocess.check_output(["pgrep", "-f", process_name]).decode().split()
        for pid in pids:
            pid = int(pid)
            if pid != os.getpid():  # Не убиваем сам скрипт мониторинга
                print(f"[INFO] Отправка SIGTERM процессу {process_name} (PID: {pid})...")
                os.kill(pid, signal.SIGTERM)
    except subprocess.CalledProcessError:
        print(f"[WARN] Активный процесс '{process_name}' не найден.")

def check_convergence(values, window, tol, min_len):
    """Проверяет, вышли ли значения на плато на последних `window` кадрах."""
    if len(values) < max(window, min_len):
        return False, None, None
    recent = values[-window:]
    std_val = np.std(recent)
    mean = np.mean(recent)
    return std_val < tol, std_val, mean

def save_plot(conc_gb, conc_c, f_gb, **kwargs):
    """Сохраняет текущий график."""

    conv_kind = None 
    if kwargs:
        if "convergence_kind" in kwargs.keys():
            conv_kind = kwargs["convergence_kind"]

        if conv_kind == "std":
            if 'std' in kwargs.keys():
                std = kwargs['std']
            else:
                ValueError('there is no std key for std kind of convergence')
            if 'mean' in kwargs.keys():
                mean = kwargs['mean']
            else:
                ValueError('there is no mean key for std kind of convergence')


    plt.figure(figsize=(10, 5))
    plt.subplot(121)
    if conv_kind == 'std':
        if not std is None:
            vl = mean - std
            vh = mean + std
            vl_tol = mean - TOLERANCE
            vh_tol = mean + TOLERANCE
            plt.axhspan(ymin=vl*100, ymax=vh*100, color='blue', alpha=0.3, label='std')
            plt.axhline(vl_tol*100, color='red', linestyle='--', label='conv treshold')
            plt.axhline(vh_tol*100, color='red', linestyle='--')
    plt.plot(np.array(conc_gb) * 100, label='GB')
    plt.plot(np.array(conc_c) * 100, label='C')
    plt.xlabel('Frame')
    plt.ylabel('Concentration, at. %')
    plt.legend()
    
    plt.subplot(122)
    plt.plot(f_gb, color='black')
    plt.xlabel('Frame')
    plt.ylabel('GB fraction')
    
    plt.gcf().tight_layout()
    plt.savefig(plot_outname)
    plt.close() # Важно закрывать фигуру в цикле, чтобы не утекала память


if __name__ == "__main__":
    parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--test-conv", action="store_true")
    args = parser.parse_args()

    # Ожидание появления файла, если скрипт запущен одновременно с симуляцией
    while not os.path.exists(DUMP_FILE) or os.path.getsize(DUMP_FILE) == 0:
        print(f"Ожидание создания {DUMP_FILE}...")
        time.sleep(CHECK_INTERVAL)

    # 1. Инициализация пайплайна
    pipeline = import_file(DUMP_FILE)
    ptm = PolyhedralTemplateMatchingModifier(
        rmsd_cutoff=0.1,
        output_rmsd=True,
        output_orientation=False,
    )
    pipeline.modifiers.append(ptm)
    ptm_types = {0:'Other', 1:'FCC', 2:'HCP', 3:'BCC', 4:'ICO', 5:'SC', 6:'CubicDiamond', 7:'HexDiamond'}
    types_c = ['FCC']

    f_gb, conc_gb, conc_c = [], [], []
    processed_frames = 0
    last_mtime = 0

    print("Начат мониторинг траектории...")

    while True:
        current_mtime = os.path.getmtime(DUMP_FILE)
        
        # Если файл обновился, перечитываем его структуру
        if current_mtime != last_mtime:
            last_mtime = current_mtime
            try:
                pipeline.source.load(DUMP_FILE)
            except Exception as e:
                # Файл может быть в процессе записи симулятором — ждем следующую итерацию
                time.sleep(0.5)
                continue

            num_frames = pipeline.source.num_frames
            
            # Обрабатываем только новые кадры.
            # ВАЖНО: Последний кадр (num_frames - 1) может еще дописываться на диск,
            # поэтому безопаснее обрабатывать до num_frames - 1, если симуляция еще идет.
            safe_frames = num_frames - 1 if num_frames > 1 else 0

            for frame in range(processed_frames, safe_frames):
                data = pipeline.compute(frame)
                total_atoms = data.particles.count
                
                ptypes = data.particles["Particle Type"]
                matrix_id = ptypes.type_by_name("Ag").id
                
                is_solute = (ptypes[:] != matrix_id)
                solute_atoms = is_solute.sum()

                structures = data.particles["Structure Type"][:]
                solute_structures = structures[is_solute]

                # Векторизованный подсчет (быстрее циклов)
                is_crystal_all = np.isin(structures, [1]) # 1 == 'FCC'
                atoms_c = np.sum(is_crystal_all)
                atoms_gb = total_atoms - atoms_c

                is_crystal_solute = np.isin(solute_structures, [1])
                solute_atoms_c = np.sum(is_crystal_solute)
                solute_atoms_gb = solute_atoms - solute_atoms_c

                c_gb = solute_atoms_gb / atoms_gb if atoms_gb > 0 else 0
                c_c = solute_atoms_c / atoms_c if atoms_c > 0 else 0
                
                conc_gb.append(c_gb)
                conc_c.append(c_c)
                f_gb.append(atoms_gb / total_atoms)
                
                timestep = data.attributes.get("Timestep", frame)
                converged, std_val, mean_val = check_convergence(conc_gb, WINDOW_SIZE, TOLERANCE, MIN_FRAMES)
                
                std_str = f"{std_val*100:.4f}%" if std_val is not None else "N/A"
                print(f"Frame {frame} (Step {timestep}) | C_gb: {c_gb*100:.2f}% | C_c: {c_c*100:.2f}% | std({WINDOW_SIZE}): {std_str}")

                processed_frames = frame + 1

                # Обновляем график каждый кадр
                save_plot(conc_gb, conc_c, f_gb, convergence_kind="std", std=std_val, mean=mean_val)

                # Проверка условия остановки
                if converged:
                    print(f"\n[SUCCESS] Достигнута сходимость на кадре {frame} (std = {std_str} < {TOLERANCE*100:.3f}%).")
                    #save_plot(conc_gb, conc_c, f_gb)
                    if not args.test_conv:
                        stop_simulation(SIM_PROCESS_NAME)
                        exit(0)

        time.sleep(CHECK_INTERVAL)



