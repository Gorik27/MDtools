#!/home/user/envs/GM/bin/python
"""
Скрипт для анализа результатов МД\u0026МК расчета из файлов mcmd_*.out.
Извлекает mu и усредняет концентрацию по последним 10% строк.
"""

import os
import re
import glob
import csv
from segregation_stat import process as process_segregation
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import provenance as pv


plot_outname = 'auto_plot.png'
summary_outname = 'results_summary.txt'


def parse_header(header_line):
    """
    Извлекает числа mu из строки заголовка, идущие после символов примеси и имена примесей.
    
    Пример: "# mc sgc_par 10 0.1 300 300 2 Ag 0.0 Pb -6.22 6 6 6" -> mu = -6.22, solute = Pb
    
    Args:
        header_line: строка заголовка с комментарием
        
    Returns:
        array of floats: значения mu
        list of str: названия примесей
    """
    args = header_line.strip("# ").split()
    index = -1
    base_index = 6
    if args[1] == 'sgc_par':
        span = 2
    elif args[1] == 'vcsgc_par':
        span = 3
    n_elements = int(args[base_index])
    solute = ['']*n_elements
    mu = np.zeros(n_elements)
    for i in range(n_elements):
        solute[i] = args[base_index+1+i*span]
        mu[i] = float(args[base_index+1+i*span + 1])
    return mu, solute


def read_table_from_file(filepath, n_solutes):
    """
    Читает таблицу данных из файла и возвращает последнюю колонку.
    
    Args:
        filepath: путь к файлу
        
    Returns:
        list: список значений последней колонки (концентрации)
    """
    with open(filepath, 'r') as f:
        lines = f.readlines()
    
    # Пропускаем первые 2 строки (заголовки с комментариями)
    data_lines = [line.strip().split() for line in lines[2:] if line.strip()]
    
    if not data_lines:
        return []
    
    concentrations = np.array([[float(row[3+index]) for index in range(n_solutes)] for row in data_lines])
    if concentrations.ndim == 1:
        concentrations = concentrations[:, np.newaxis]
    return concentrations


def calculate_average_concentration(concentrations, percent_of_last_rows=10):
    """
    Вычисляет среднее значение по последним N% значений.
    
    Args:
        concentrations: массив концентраций
        percent_of_last_rows: процент последних значений для усреднения
        
    Returns:
        array of floats: средние значения
    """
    
    total_count = len(concentrations)
    num_last_values = int(total_count * percent_of_last_rows / 100)
    
    if num_last_values == 0:
        num_last_values = 1
    
    last_values = concentrations[-num_last_values:]
    
    return np.mean(last_values, axis=0)


def analyze_mcmd(args):
    """
    Анализирует все файлы mcmd_*.out в указанной директории.
    
    Args:
        args: command-line arguments
        
    Returns:
        list: список словарей с результатами
    """
    results_dir = args.results_dir
    # Ищем все файлы mcmd_*.out
    pattern = os.path.join(results_dir, 'mcmd_*.out')
    files = sorted(glob.glob(pattern))
    
    if not files:
        raise FileNotFoundError(f"Файлы {pattern} не найдены в директории {results_dir}")

    print(f"Найдено mcmd_*.out файлов: {len(files)}")
    
    results = []
    
    for filepath in files:
        filename = Path(filepath).name
        suffix = Path(filepath).stem.removeprefix('mcmd_')
        
        try:
            # Извлекаем mu из заголовка
            with open(filepath, 'r') as f:
                lines = f.readlines()
            
            header_line = lines[0].strip()
            mus, solutes = parse_header(header_line)
            mus = mus[1:]
            solutes = solutes[1:]
            # Считываем таблицу данных и колонки с концентрациями примесей
            concentrations = read_table_from_file(filepath, len(solutes))
            # Вычисляем среднии концентрации по указанным процентам строк
            Xs = calculate_average_concentration(concentrations, percent_of_last_rows=args.percent)
            results.append({
                'mu': mus,
                'Xtot': Xs,
                'filename_out': filename,
                'solutes': solutes,
                'key': suffix
            })
            
        except Exception as e:
            print(f"Ошибка при обработке файла {filename}: {e}")
    
    return results

def analyze_segregation(args):
    """
    Считает сегргеацию по restart_*.xyz в указанной директории.
    
    Args:
        args: command-line arguments
        
    Returns:
        list: список словарей с результатами
    """
    results_dir = args.results_dir

    pattern = os.path.join(results_dir, 'restart_*.xyz')
    files = sorted(glob.glob(pattern))
    
    if not files:
        raise FileNotFoundError(f"Файлы {pattern} не найдены в директории {results_dir}")
    
    print(f"Найдено restart_*.xyz файлов: {len(files)}")
    
    results = []
    
    for filepath in files:
        filename = Path(filepath).name
        suffix = Path(filepath).stem.removeprefix('restart_')

        conc_gb, conc_c, f_gb, solutes = process_segregation(filepath, verbose=False)
        results.append({
                        'X_GB': conc_gb[-1],
                        'X_C': conc_c[-1],
                        'f_gb': f_gb[-1],
                        'filename_xyz': filename,
                        'key': suffix
                    })
    
    return results


def save_results(results, results_dir):
    """
    Сохраняет результаты в TXT файл.
    
    Args:
        results: список результатов (словари)
        results_dir: директория для сохранения
        
    Returns:
        str: путь к сохранённому файлу
    """
    if not results:
        raise ValueError("Нет данных для сохранения.")
    
    output_file = f"{results_dir}/{summary_outname}"
    
    # Записываем в CSV без filename колонки (только mu, X)
    with open(output_file, 'w', newline='') as f:
        f.write(pv.header())

        writer = csv.writer(f, delimiter=' ')
        # Заголовок
        Xs_header = []
        solutes = results[-1]['solutes']
        n_solutes = len(solutes)
        for i in range(n_solutes):
            Xs_header += [f'mu_{solutes[i]}', f'X_tot_{solutes[i]}', f'X_gb_{solutes[i]}', f'X_c_{solutes[i]}']
        writer.writerow([*Xs_header, "fgb"])
        
        for result in results:
            Xs_result = []
            mu = result['mu']
            Xtot = result['Xtot']
            Xgb = result['X_GB']
            Xc = result['X_C']
            for i in range(n_solutes):
                Xs_result += [mu[i], Xtot[i], Xgb[i], Xc[i]]
            line = [*Xs_result, result['f_gb']]
            print(f"{result['key']} {result['filename_out']}  {result['filename_xyz']} "+ " ".join(map(str, line)))
            writer.writerow(line)
    
    return output_file


def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Анализ результатов МД\u0026МК расчета из файлов mcmd_*.out'
    )
    
    parser.add_argument(
        '-p',
        dest='results_dir',
        type=str,
        default="results",
        help='Путь к директории с результатами (mcmd_*.out, restart_*.xyz)'
    )
    
    parser.add_argument(
        '--percent',
        type=float,
        default=10.0,
        help='Процент последних строк для усреднения концентрации. По умолчанию: 10.0'
    )
    
    args = parser.parse_args()
    
    # Определяем директорию по умолчанию
    results_dir = args.results_dir
        
    # Проверяем, существует ли директория
    if not os.path.exists(results_dir):
        raise FileNotFoundError(f"Директория не найдена: {results_dir}")
    
    if not os.path.isdir(results_dir):
        raise NotADirectoryError(f"Путь указывает на файл, а не на директорию: {results_dir}")

    pv.track(outdir=results_dir, files_to_track=[plot_outname, summary_outname])

    # Анализируем файлы
    results1 = analyze_mcmd(args)
    results2 = analyze_segregation(args)

    df = pd.merge(
        pd.DataFrame(results1), 
        pd.DataFrame(results2), 
        on=['key']
    )

    results = df.to_dict(orient='records')

    # Сортировка результатов по убыванию X_all_tot (от меньших к большим)
    results.sort(key=lambda x: x['Xtot'].sum())

    # Сохраняем результаты
    output_file = save_results(results, results_dir)
    
    print(f"\nРезультаты сохранены в: {output_file}")

    solutes = results[-1]['solutes']
    n_solutes = len(solutes)
    df = np.loadtxt(output_file, skiprows=2)
    mu = df[:, 0]
    Xtot = np.zeros((len(df), n_solutes))
    Xgb = np.zeros((len(df), n_solutes))
    Xc = np.zeros((len(df), n_solutes))
    for i in range(n_solutes):
        Xtot[:, i] = df[:, i*3+1]
        Xgb[:, i]  = df[:, i*3+2]
        Xc[:, i]   = df[:, i*3+3]
    fgb  = df[:, n_solutes*3+1]
    X_all_tot = Xtot.sum(axis=1)

    plt.figure(figsize=(15, 5))
    plt.subplot(131)
    plt.plot(mu, Xtot*100)
    plt.xlabel('mu')
    plt.ylabel('Xtot, at. %')

    plt.subplot(132)
    for i in range(n_solutes):
        plt.plot(X_all_tot*100, Xgb[:, i]*100, label=f'GB {solutes[i]}')
        plt.plot(X_all_tot*100, Xc[:, i]*100, label=f'C {solutes[i]}')
    plt.xlabel('Xtot, at. %')
    plt.ylabel('Concentration, at. %')
    plt.legend()

    plt.subplot(133)
    plt.plot(Xtot*100, fgb)
    plt.xlabel('Xtot, at. %')
    plt.ylabel('fgb')

    plt.suptitle(f'{" ".join(solutes)}\n'+pv.header())

    plt.gcf().tight_layout()
    plot_filename = f"{results_dir}/auto_plot.png"
    plt.savefig(plot_filename)
    print(f'save plot to {plot_filename}')
    plt.close()

if __name__ == '__main__':
    main()
