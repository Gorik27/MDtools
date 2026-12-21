import subprocess, sys, os, json, datetime, pathlib
import atexit, time
import fnmatch

def _prune_old(outdir, current, touched):
    """Убрать из старых записей файлы, перезаписанные текущим запуском.
    Запись без оставшихся файлов удаляется вместе с .diff."""
    pdir = pathlib.Path(outdir) / ".provenance"
    touched = set(touched)
    for jp in pdir.glob("*.json"):
        if jp.stem == current:
            continue
        try:
            rec = json.loads(jp.read_text())
        except (OSError, ValueError):
            continue
        files = set(rec.get("created", [])) | set(rec.get("modified", []))
        if not files:        # running/упавший запуск или ничего не писал: сравнивать нечего
            continue
        alive = {f for f in files
                 if f not in touched and (pathlib.Path(outdir) / f).exists()}
        if alive == files:   # новый запуск этих файлов не трогал
            continue
        if not alive:
            jp.unlink()
            if rec.get("diff_path"):
                (pdir / rec["diff_path"]).unlink(missing_ok=True)
        else:
            rec["created"] = [f for f in rec.get("created", []) if f in alive]
            rec["modified"] = [f for f in rec.get("modified", []) if f in alive]
            jp.write_text(json.dumps(rec, indent=2, default=str))

def _snapshot(root):
    """{относительный путь: (размер, mtime_ns)} для всех файлов, кроме .provenance."""
    snap = {}
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d != ".provenance"]
        for f in fn:
            p = os.path.join(dp, f)
            try:
                st = os.stat(p)
            except OSError:
                continue
            snap[os.path.relpath(p, root)] = (st.st_size, st.st_mtime_ns)
    return snap

def _write_record(outdir, name, status, created=(), modified=()):
    pdir = pathlib.Path(outdir) / ".provenance"
    pdir.mkdir(parents=True, exist_ok=True)
    i = get_info()
    diff = i.pop("diff", "")
    if diff:
        dp = pdir / f"{name}.diff"
        dp.write_text(diff)
        i["diff_path"] = dp.name
    i.update(status=status, created=list(created), modified=list(modified))
    (pdir / f"{name}.json").write_text(json.dumps(i, indent=2, default=str))

def _make_filter(track, ignore):
    """Вернуть keep(rel) -> bool. Маски: 'out.dat', '*.dat', 'traj/*', 'traj/' (вся папка).
    Маска без '/' сравнивается и с именем файла, и с полным относительным путём."""
    def as_list(x):
        if x is None:
            return []
        return [str(x)] if isinstance(x, (str, os.PathLike)) else [str(p) for p in x]

    track, ignore = as_list(track), as_list(ignore)

    def match(rel, pats):
        rel = pathlib.PurePath(rel).as_posix()
        base = rel.rsplit("/", 1)[-1]
        for p in pats:
            if p.endswith("/"):
                if rel.startswith(p):
                    return True
            elif fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(base, p):
                return True
        return False

    def keep(rel):
        if track and not match(rel, track):
            return False
        return not (ignore and match(rel, ignore))

    return keep


def track(outdir=".", files_to_track=None, files_to_ignore=None):
    """Вызвать в начале скрипта. Запись пишется сразу и дополняется при завершении."""
    outdir = pathlib.Path(outdir)
    keep = _make_filter(files_to_track, files_to_ignore)
    stem = pathlib.Path(sys.argv[0]).stem
    name = f"{stem}_{datetime.datetime.now():%Y%m%d_%H%M%S}"
    before = _snapshot(outdir)
    _write_record(outdir, name, "running")

    def _finish():
        after = _snapshot(outdir)
        created = sorted(k for k in after if k not in before and keep(k))
        modified = sorted(k for k in after
                          if k in before and after[k] != before[k] and keep(k))
        _write_record(outdir, name, "finished", created, modified)
        _prune_old(outdir, name, created + modified)

    atexit.register(_finish)

def _git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True,
                          text=True, check=True).stdout.strip()

def get_info(script=None):
    script = pathlib.Path(script or sys.argv[0]).resolve()
    cwd = script.parent
    try:
        info = {
            "commit": _git(["rev-parse", "HEAD"], cwd),
            "describe": _git(["describe", "--always", "--dirty", "--abbrev=12"], cwd),
            "dirty": bool(_git(["status", "--porcelain", "--untracked-files=no"], cwd)),
            "branch": _git(["rev-parse", "--abbrev-ref", "HEAD"], cwd),
            "diff": _git(["diff", "HEAD"], cwd),
        }
    except Exception as e:
        info = {"commit": "unknown", "describe": "unknown", "error": str(e)}
    info.update(
        time=datetime.datetime.now().isoformat(timespec="seconds"),
        argv=sys.argv,
        host=os.uname().nodename,
        python=sys.version.split()[0],
    )
    return info

def tag(path, suffix=True):
    """Добавить версию в имя файла: out.dat -> out.a1b2c3d4e5f6.dat"""
    p = pathlib.Path(path)
    v = get_info()["describe"]
    return str(p.with_name(f"{p.stem}.{v}{p.suffix}")) if suffix else str(p)

def header(comment="#"):
    """Строка-шапка для текстовых выходных файлов."""
    i = get_info()
    return f"{comment} code: {i['describe']}  run: {i['time']}\n"

def write_sidecar(outdir="."):
    """Полный отчёт о запуске + diff, если код был 'грязным'."""
    outdir = pathlib.Path(outdir) / ".provenance"
    pathlib.Path(outdir).mkdir(parents=True, exist_ok=True)
    i = get_info()
    diff = i.pop("diff", "")
    if diff:
        script = pathlib.Path(sys.argv[0]).resolve()
        diffpath = (outdir / f"uncommitted_{script.stem}.diff")
        i.update({"diff_path": diffpath.name})
        diffpath.write_text(diff)
    (outdir / "provenance.json").write_text(json.dumps(i, indent=2, default=str))