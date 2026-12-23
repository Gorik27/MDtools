# Open Parent Script (`open-parent-script`)

Расширение для VS Code, для работы с системой контроля происхождений результатов.

Добавляет в контекстное меню файла пункты:
- **Provenance: Open parent script** (`openParentScript.open`) - открывает текущую версию скрипта, создавшего или изменившего этот файл.
- **Provenance: Open snapshot** (`openParentScript.openSnapshot`) - воссоздает и открывает скрипт, в той версии, которая создала или изменила этот файл.

Работает локально и в Remote-SSH (`"extensionKind": ["workspace"]`).

## Состав папки

```text
/media/user/HDD/Projects/MDtools/open-parent-script/
├── package.json                  # Манифест расширения, команда и меню
├── extension.js 
├── install.sh # Установка и обновление (локально и Remote-SSH)
└── README.md
```

## Как работает расширение

### Команда `Provenance: open parent script`
Команда **Provenance: open parent script** доступна в контекстном меню проводника (`explorer/context`, кроме папок) и в контекстном меню вкладки редактора (`editor/title/context`, включая вкладки предпросмотра изображений).
1. От папки выбранного файла расширение поднимается вверх до корня воркспейса (или диска) и ищет каталог `.provenance/`.
2. Читает все `*.json` внутри `.provenance/` и проверяет поля `modified` и `created` по строгому нормализованному относительному пути от корня проекта (папки с `.provenance/`), без запасного сравнения по `basename`.
3. Из подходящей записи берёт поле `argv`, пропускает интерпретатор и флаги и извлекает путь к скрипту. Относительный путь резолвится от корня проекта, папки целевого файла и корня воркспейса. Симлинки раскрываются в реальный путь скрипта (`fs.realpathSync`), чтобы работали записи запусков через симлинки вроде `mdmcplot -> plot_gpumd_mc_and_thermo.py`.
4. Совпадения сортируются по полю `time` (от свежих к старым). Если прогон один — скрипт открывается сразу. Если несколько — появляется `QuickPick` с именем скрипта, временем, флагом `dirty`, полем (`modified` / `created`) и именем JSON-файла.

### Команда `Provenance: Open run snapshot`

Открывает виртуальный документ (только для чтения, без `git checkout` и без изменений рабочей копии репозитория) с кодом скрипта ровно в том состоянии, в котором запускался расчёт:

1. Находит запись запуска в `.provenance/*.json` тем же способом, что и `Provenance: open parent script` (если запусков несколько — предлагает выбрать нужный через `QuickPick`).
2. Раскрывает симлинк скрипта в реальный путь, определяет корень Git-репозитория (`git -C <scriptDir> rev-parse --show-toplevel`) и вычисляет относительный путь скрипта внутри него.
3. Извлекает базовую версию файла из коммита `commit` командой `git -C <repoRoot> show <commit>:<relPath>`.
4. Если в записи указано `"dirty": true`, ищет файл с незакоммиченным патчем:
   - по явному полю в JSON (`diff`, `diff_path`, `diffpath`, `patch`, `patch_path`);
   - по имени JSON-файла в `.provenance/`: `<stem>.diff`, `<stem>.patch`, `<stem>.git.diff` (например, `fit_mc_20261218_124124.diff`);
   - запасным поиском по шаблону `<script>_YYYYMMDD_HHMMSS.diff` в пределах 5 минут от времени запуска `time` (или `mtime` JSON-файла).
5. Если патч найден, вырезает из него секцию нужного файла (`diff --git ...`) и применяет её во временной директории через `git apply --recount --whitespace=nowarn`, не затрагивая репозиторий скриптов.
6. Подставляет результат в виртуальную вкладку по схеме `provenance-snapshot:` с именем вида `<shortCommit>-<script>` или `<shortCommit>+dirty-<script>` и стандартной подсветкой синтаксиса по расширению файла. Если при `dirty: true` патч не найден или не применился, показывается предупреждение и открывается чистая версия из `commit`.


### Ожидаемый формат записи в `.provenance/*.json`

```json
{
  "commit": "4a64a087d45c00bfd7cf7ef53446159a64b6a5ea",
  "describe": "4a64a087d45c",
  "dirty": true,
  "branch": "main",
  "time": "2026-12-16T18:26:20",
  "argv": [
    "/media/user/HDD/Projects/MDtools/fit_mc.py"
  ],
  "host": "user-lumine",
  "python": "3.13.3",
  "status": "finished",
  "created": [],
  "modified": [
    "mcmd.out",
    "thermo.out"
  ]
}
```

## Первичная установка

### Режим симлинков (основной, без Node.js и `.vsix`)

```bash
chmod +x /media/user/HDD/Projects/MDtools/open-parent-script/install-open-parent-script.sh
/media/user/HDD/Projects/MDtools/open-parent-script/install-open-parent-script.sh
```

Убедитесь, что в обоих каталогах созданы именно симлинки (строки начинаются с `l`, `lrwxrwxrwx`), а не обычные директории (`d`):

```bash
ls -la ~/.vscode/extensions ~/.vscode-server/extensions 2>/dev/null | grep open-parent-script
```

Ожидаемый вид:

```text
lrwxrwxrwx ... open-parent-script -> /media/user/HDD/Projects/MDtools/open-parent-script
```

После этого выполните в палитре команд VS Code: `Developer: Reload Window`.

## Алгоритм обновления версии

### Если расширение подключено симлинками

1. Внесите правки в `extension.js` и/или `package.json`.
2. Если менялся `package.json` (например, `title` команды, условия `when` или пункты меню), увеличьте поле `"version"` (например, `0.2.0` -> `0.2.1`), чтобы VS Code не использовал закэшированный манифест.
3. Проверьте, что в `~/.vscode/extensions` и `~/.vscode-server/extensions` лежат симлинки, а не скопированные папки:
   ```bash
   ls -la ~/.vscode/extensions ~/.vscode-server/extensions 2>/dev/null | grep open-parent-script
   ```
4. Выполните в VS Code `Developer: Reload Window`. Если в Remote-SSH название или меню не обновились, выполните `Remote-SSH: Kill VS Code Server on Host...` и подключитесь заново.
5. Закоммитьте и запушьте изменения. Коллегам достаточно сделать `git pull` и `Developer: Reload Window`.

