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


def parse_header(header_line, solute):
    """
    Извлекает число mu из строки заголовка, идущее после символа примеси и номер примеси.
    
    Пример: "# mc sgc_par 10 0.1 300 300 2 Ag 0.0 Pb -6.22 6 6 6" -> mu = -6.22, solute_index = 1
    
    Args:
        header_line: строка заголовка с комментарием
        solute: название примеси для поиска
        
    Returns:
        float: значение mu
        int: номер примеси
    """
    # Ищем паттерн "{solute} <число>" в строке
    match = re.search(rf'{solute}\s+(-?\d+\.?\d*)', header_line)
    args = header_line.strip("# ").split()
    index = -1
    base_index = 6
    if args[1] == 'sgc_par':
        span = 2
    elif args[1] == 'vcsgc_par':
        span = 3
    n_elements = int(args[base_index])
    for i in range(n_elements):
        if args[base_index+1+i*span] == solute:
            index = i
    if index < 0:
        raise ValueError(f"Не удалось найти {solute} в строке: {header_line}")

    if match:
        mu = float(match.group(1))
        return mu, index
    else:
        raise ValueError(f"Не удалось найти значение mu после {solute} в строке: {header_line}")


def read_table_from_file(filepath, index):
    """
    Читает таблицу данных из файла и возвращает последнюю колонку.
    
    Args:
        filepath: путь к файлу
        index: номер примеси
        
    Returns:
        list: список значений последней колонки (концентрации)
    """
    with open(filepath, 'r') as f:
        lines = f.readlines()
    
    # Пропускаем первые 2 строки (заголовки с комментариями)
    data_lines = [line.strip().split() for line in lines[2:] if line.strip()]
    
    if not data_lines:
        return []
    
    concentrations = [float(row[2+index]) for row in data_lines]
    
    return concentrations


def calculate_average_concentration(concentrations, percent_of_last_rows=10):
    """
    Вычисляет среднее значение по последним N% значений.
    
    Args:
        concentrations: список концентраций (последняя колонка таблицы)
        percent_of_last_rows: процент последних значений для усреднения
        
    Returns:
        float: среднее значение
    """
    if not concentrations:
        return 0.0
    
    total_count = len(concentrations)
    num_last_values = int(total_count * percent_of_last_rows / 100)
    
    if num_last_values == 0:
        num_last_values = 1
    
    last_values = concentrations[-num_last_values:]
    
    return sum(last_values) / len(last_values)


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
            mu, solute_index = parse_header(header_line, args.solute)
            # Считываем таблицу данных и последнюю колонку
            concentrations = read_table_from_file(filepath, solute_index)
            # Вычисляем среднюю концентрацию по указанным процентам строк
            X = calculate_average_concentration(concentrations, percent_of_last_rows=args.percent)
            results.append({
                'mu': mu,
                'X': X,
                'filename_out': filename,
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

        conc_gb, conc_c, f_gb = process_segregation(filepath, verbose=False)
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
        writer.writerow(['mu', 'X_tot', 'X_gb', 'X_c', "fgb"])
        
        for result in results:
            line = [result['mu'], result['X'], result['X_GB'], result['X_C'], result['f_gb']]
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
        '-s',
        '--solute', 
        type=str, 
        help='Название примеси для поиска в заголовке файла.'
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

    # Сортировка результатов по убыванию mu (от больших к меньшим)
    results.sort(key=lambda x: x['mu'], reverse=True)

    # Сохраняем результаты
    output_file = save_results(results, results_dir)
    
    print(f"\nРезультаты сохранены в: {output_file}")
    
    df = np.loadtxt(output_file, skiprows=2)
    mu = df[:, 0]
    Xtot = df[:, 1]
    Xgb  = df[:, 2]
    Xc   = df[:, 3]
    fgb  = df[:, 4]

    plt.figure(figsize=(15, 5))
    plt.subplot(131)
    plt.plot(mu, Xtot*100)
    plt.xlabel('mu')
    plt.ylabel('Xtot, at. %')

    plt.subplot(132)
    plt.plot(Xtot*100, Xgb*100, label='GB')
    plt.plot(Xtot*100, Xc*100, label='C')
    plt.xlabel('Xtot, at. %')
    plt.ylabel('Concentration, at. %')
    plt.legend()

    plt.subplot(133)
    plt.plot(Xtot*100, fgb)
    plt.xlabel('Xtot, at. %')
    plt.ylabel('fgb')

    plt.suptitle(f'{args.solute}\n'+pv.header())

    plt.gcf().tight_layout()
    plot_filename = f"{results_dir}/auto_plot.png"
    plt.savefig(plot_filename)
    print(f'save plot to {plot_filename}')
    plt.close()

if __name__ == '__main__':
    main()
