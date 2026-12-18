#!/home/user/envs/GM/bin/python
"""
Релаксация концентрации в SGC-МК:  x(t) = c_inf - (c_inf - x0) * (1 + t/tau_eff)**(-alpha)

  c_inf, alpha  - свойства динамики при данных (T, mu, система): общие для всех запусков
  tau_eff       - «возраст» стартовой конфигурации: единственный параметр, зависящий от x0

Примеры:
  python relax_fit.py mcmd.out                          # подгонка по всем данным
  python relax_fit.py mcmd.out --tmax 1e5               # только по первым 1e5 макрошагов
  python relax_fit.py new.out --alpha 0.18 --tmax 2e4   # alpha взята из референсного запуска
Рисунок сохраняется в файл --out (по умолчанию relax_analysis.png), plt.show() не вызывается.
"""
import argparse, numpy as np
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.optimize import least_squares
from pathlib import Path
import provenance as pv

 
parser = argparse.ArgumentParser()
parser.add_argument('-f', '--file', default='mcmd.out'); 
parser.add_argument('--md-per-macro', type=float, default=10.0)
parser.add_argument('--tmax', type=float, default=np.inf)      # использовать для подгонки данные до этого t (макрошаги)
parser.add_argument('--tmin', type=float, default=0)      # использовать для подгонки данные от этого t (макрошаги)
parser.add_argument('--acc', '--accuracy', dest='accuracy', type=float, default=0.1)
parser.add_argument('--alpha', type=float, default=None)       # зафиксировать alpha
parser.add_argument('--horizon', type=float, default=None)     # t, для которого дать прогноз x(t)
parser.add_argument('--col', type=int, default=3)              # колонка с концентрацией
parser.add_argument('--out', default='mcmd_fit.png')     # имя файла с рисунком
args = parser.parse_args()

outname = Path(args.out)
file = Path(args.file)
if outname.parent == Path('') and file.parent != Path(''):
    outname = Path(file.parent) / outname

pv.track(files_to_track=outname)

#np.seterr(over='ignore', invalid='ignore', divide='ignore')

# 1. сквозная ось времени: счётчик шагов в файле обнуляется на стыках, поэтому считаем строки
d = np.loadtxt(args.file, comments='#')
step = d[:, 0]
x_all = d[:, args.col] * 100
stride = np.median(np.diff(step))
breaks = np.where(np.diff(step) <= 0)[0] + 1
t_all = (np.arange(len(x_all)) * stride + step[0]) / args.md_per_macro

print(f'строк {len(x_all)}, шаг вывода {stride:g} MD = {stride/args.md_per_macro:g} макрошагов, стыки на строках {breaks.tolist()}')
mask = (t_all >= args.tmin) * (t_all <= args.tmax)
t, x = t_all[mask], x_all[mask]       # данные для подгонки
x0 = x[0]                       # x в начале запуска

mask2 = (t_all <= args.tmax)
t2, x2 = t_all[mask2], x_all[mask2]       # данные для подгонки
x0_2 = x2[0]     

# 2. лог-бины: равный вес каждой декады времени
def logbin(t, x, per_dec=25):
    """
    Делит шкалу времени на равные отрезки в log масштабе (но для малых значений t отрезки меньше)
    Вычисляет среднее значение t и x на каждом таком отрезке
    """
    log_ax = np.unique(np.round(np.logspace(0, np.log10(t[-1] + 1), max(int(np.log10(t[-1]) * per_dec), 8))).astype(int)) # логарифмическая шкала в которой max(8, per_node * число декад) делений
    idx = np.searchsorted(t, log_ax) # возвращает номер бина (среди t) для log_ax
    T, X = zip(*[(t[i:j].mean(), x[i:j].mean()) for i, j in zip(idx[:-1], idx[1:]) if j > i])
    return np.array(T), np.array(X)
T, X = logbin(t, x)
T2, X2 = logbin(t2, x2)

def model1(xinf, tau_log, alpha, t, x0): 
    return xinf - (xinf - x0) * (t / np.exp(tau_log)) ** (-alpha)

def model2(xinf, tau_log, alpha, t, x0): 
    return xinf - (xinf - x0) * (1 + t / np.exp(tau_log)) ** (-alpha)

def fit1(xinf_fixed=None, model=model1, X=X, T=T, x0=x0): 
    """
    Перебирает несколько initial guess и ищет оптимальные параметры с помощью least_squares
    """
    best = None 
    for xinf in (X[-1] + 0.1, X[-1] + 0.5, X[-1] + 2): 
        for tau_log in np.log([10, 1e3, 1e5]):
            for alpha in ((0.1, 0.3, 0.8) if args.alpha is None else (args.alpha,)):
                def f(p):
                    x_inf = xinf_fixed if xinf_fixed is not None else p[0]
                    alpha_ = min(abs(p[-1]), 3.0) if args.alpha is None else args.alpha
                    return model(x_inf, p[1 if xinf_fixed is None else 0], alpha_, T, x0) - X
                p0 = [xinf, tau_log, alpha] if xinf_fixed is None else [tau_log, alpha]
                if args.alpha is not None: 
                    p0 = p0[:-1]
                try: 
                    r = least_squares(f, p0, method='lm', max_nfev=3000)
                except Exception: 
                    continue
                if best is None or r.cost < best.cost: 
                    best = r
    return best

def fit2(xinf_fixed=None, model=model2, X=X2, T=T2): 
    """
    Перебирает несколько initial guess и ищет оптимальные параметры с помощью least_squares
    """
    best = None 
    for xinf in (X[-1] + 0.1, X[-1] + 0.5, X[-1] + 2): 
        for tau in [10, 1e3, 1e5]:
                def f(p):
                    x_inf = xinf_fixed if xinf_fixed is not None else p[0]
                    return model(x_inf, p[1 if xinf_fixed is None else 0], T, x0) - X
                p0 = [xinf, tau] if xinf_fixed is None else [tau]
                try: 
                    r = least_squares(f, p0, method='lm', max_nfev=3000)
                except Exception: 
                    continue
                if best is None or r.cost < best.cost: 
                    best = r
    return best

res = fit1()
xinf = res.x[0]
tau_log = res.x[1]
alpha = args.alpha if args.alpha is not None else min(abs(res.x[-1]), 3.0)
tau = np.exp(tau_log)
rmse = np.sqrt(np.mean(res.fun ** 2))
print(f'MODEL1: x0={x0:.3f}%  x_inf={xinf:.3f}%  alpha={alpha:.3f}  tau_eff={tau:.4g} макрошагов  rmse={rmse:.4f}')

def t_eqv1(alpha, tau, xinf, x0, accuracy=1):
    return tau*((xinf-x0)/accuracy)**(1/alpha)

def t_eqv2(alpha, tau, xinf, x0, accuracy=1):
    return tau*(((xinf-x0)/accuracy)**(1/alpha)-1)

accuracy = args.accuracy
te1 = t_eqv1(alpha, tau, xinf, x0, accuracy=accuracy)
print(f"MODEL1: total time / time to equilibrium (with accuracy {accuracy} at. %): {100*t_all[-1]/te1}%")

if alpha >= 2.5: 
    print('ВНИМАНИЕ: alpha упёрлась в границу -> по этому окну форма не отличается от обычной экспоненты, x_inf не определена')

res2 = fit1(model=model2, X=X2, T=T2, x0=x0_2)
xinf2 = res2.x[0]
tau_log2 = res2.x[1]
tau2 = np.exp(tau_log2)
alpha2 = args.alpha if args.alpha is not None else min(abs(res2.x[-1]), 3.0)
rmse2 = np.sqrt(np.mean(res2.fun ** 2))
print(f'MODEL2: x0={x0_2:.3f}%  x_inf={xinf2:.3f}%  alpha={alpha2:.3f} tau_eff={tau2:.4g} макрошагов  rmse={rmse2:.4f}')

te2 = t_eqv2(alpha2, tau2, xinf2, x0_2, accuracy=accuracy)
print(f"MODEL2: total time / time to equilibrium (with accuracy {accuracy} at. %): {100*t_all[-1]/te2}%")

# 3. профиль по x_inf: насколько сильно можно сдвигать x_inf, не испортив подгонку (эвристика, порог 1.5*rmse)
grid = xinf + np.linspace(-0.4, 2.5, 30) * max(xinf - X[-1], 0.2)
ok = []
for g in grid:
    if g <= X[-1]: 
        continue
    resp = fit1(g)
    ok.append((g, np.sqrt(np.mean(resp.fun ** 2))))
ok = np.array(ok)
good = ok[ok[:, 1] <= 1.5 * rmse, 0]
lo, hi = (good.min(), good.max()) if len(good) else (xinf - 0.2, xinf + 0.2)
if len(good): 
    print(f'x_inf в пределах 1.5*rmse: {lo:.2f} ... {hi:.2f} %' + ('  (УСЛОВНО на заданную alpha - реальная неопределённость больше)' if args.alpha is not None else '  (эвристика; верхняя граница ограничена сеткой)'))
if args.horizon: 
    print(f'прогноз x({args.horizon:g}) = {model1(xinf, tau_log, alpha, np.array([args.horizon]))[0]:.3f}%')

# 4. рисунок
B, SURF, INK, INK2, MUT, GRID, OR, AQ, RED = '#2a78d6', '#fcfcfb', '#0b0b0b', '#52514e', '#8a8984', '#e6e5e1', '#eb6834', '#1baf7a', "#ff0303"
plt.rcParams.update({'font.size': 10, 'axes.edgecolor': MUT, 'axes.labelcolor': INK2, 'xtick.color': INK2, 'ytick.color': INK2,
                     'axes.facecolor': SURF, 'figure.facecolor': SURF, 'text.color': INK, 'axes.spines.top': False, 'axes.spines.right': False})
plt.figure(figsize=(15, 4.6), constrained_layout=True)
tg = np.logspace(0.5, np.log10(t_all[-1]), 400)
tit = dict(loc='left', color=INK, fontsize=11)

# A: x(t) в лог-оси, подгонка по t <= tmax и экстраполяция
plt.subplot(131)
plt.plot(t_all, x_all, color=B, lw=1.0, label='данные')
plt.plot(tg, model1(xinf, tau_log, alpha, tg, x0), color=OR, lw=1.6, ls='--', label=r'$(1+t/\tau)^{-\alpha} → X_{\infty}$='+f'{xinf:.1f}%')
plt.plot(tg, model2(xinf2, tau_log2, alpha2, tg, x0_2), color=RED, lw=1.6, ls='--', label=r'$(t/\tau)^{-\alpha} → X_{\infty}$='+f'{xinf:.1f}%')
if np.isfinite(args.tmax):
    plt.axvline(args.tmax, color=MUT, lw=0.8, ls=':')
    plt.text(args.tmax * 1.2, x_all.min() + 0.15, 'граница подгонки', color=INK2, fontsize=8.5)
if args.tmin>0:
    plt.axvline(args.tmin, color=MUT, lw=0.8, ls=':')
    plt.text(args.tmin * 1.2, x_all.min() + 0.15, 'граница подгонки', color=INK2, fontsize=8.5)
plt.xscale('log') 
plt.xlabel('макрошаги MC (лог. ось)')
plt.ylabel('концентрация Pb, %')
plt.title('Данные в логарифмическом времени', **tit)
plt.legend(frameon=False, fontsize=8.5, loc='upper left')
plt.grid(color=GRID, lw=0.6)

# B: прирост x за декаду времени = «снимок спектра»
plt.subplot(132)
e = np.arange(0.5, np.log10(t_all[-1]) + 0.01, 0.25)
tm = []
cb = []
for lo_, hi_ in zip(e[:-1], e[1:]):
    mk = (t_all >= 10 ** lo_) & (t_all < 10 ** hi_)
    if mk.any(): 
        cb.append(x_all[mk].mean())
        tm.append(np.log10(t_all[mk]).mean())
tm = np.array(tm)
cb = np.array(cb)
plt.plot(10 ** ((tm[1:] + tm[:-1]) / 2), np.diff(cb) / np.diff(tm), 'o', color=B, ms=4.5, label='данные: dX/dlg t')
plt.plot(tg, (xinf - x0) * alpha * np.log(10) * (tg / tau) ** (-alpha), color=OR, lw=1.6, label=f'модель 1 α={alpha:.2f}, τ={tau:.0f}')
plt.plot(tg, (xinf2 - x0_2) * alpha2 * np.log(10) * (tg / tau2) * (1 + tg / tau2) ** (-alpha2 - 1), color=RED, lw=1.6, label=f'модель 2 α={alpha2:.2f}, τ={tau2:.0f}')
if np.isfinite(args.tmax):
    plt.axvline(args.tmax, color=MUT, lw=0.8, ls=':')
    plt.text(args.tmax * 1.2, x_all.min() + 0.15, 'граница подгонки', color=INK2, fontsize=8.5)
if args.tmin>0:
    plt.axvline(args.tmin, color=MUT, lw=0.8, ls=':')
    plt.text(args.tmin * 1.2, x_all.min() + 0.15, 'граница подгонки', color=INK2, fontsize=8.5)

plt.xscale('log')
plt.xlabel('макрошаги MC')
plt.ylabel('прирост x за декаду времени, % / декада')
plt.title('Плотность спектра времён релаксации', **tit) 
plt.ylim(0, None)
plt.legend(frameon=False, fontsize=8.5)
plt.grid(color=GRID, lw=0.6)

# C: x_inf - x(t) в log-log, наклон = -alpha
plt.subplot(133)
Ta, Ca = logbin(t_all, x_all, 40)
for ci_, col, lw in ((hi, MUT, 1.0), (xinf, B, 1.8), (lo, MUT, 1.0)):
    y = ci_ - Ca; ok_ = y > 0
    if len(Ta[ok_])>0:
        plt.plot(Ta[ok_], y[ok_], color=col, lw=lw)
        plt.text(Ta[ok_][-1] * 1.1, y[ok_][-1], f'c∞={ci_:.2f}', color=INK2, fontsize=8.5, va='center')
t_line = np.array([tau, t_all[-1]])
y0 = (xinf - x0) * (1 + tau / tau) ** (-alpha) * 0.7
plt.plot(t_line, y0 * (t_line / tau) ** (-alpha), color=OR, ls='--', lw=1.4)
plt.text(tau * 30, y0 * 1.05, f'наклон −α = −{alpha:.2f}', color=OR, fontsize=9)
plt.xscale('log')
plt.yscale('log')
plt.xlim(10, t_all[-1] * 4)
plt.xlabel('макрошаги MC')
plt.ylabel('c∞ − x(t), %')
plt.title('Степенной закон: прямая в log–log', **tit)
plt.grid(color=GRID, lw=0.6, which='both', alpha=0.7)

plt.savefig(outname, dpi=170)
plt.close()
print(f'рисунок сохранён: {outname}')
