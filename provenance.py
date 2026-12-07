import subprocess, sys, os, json, datetime, pathlib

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
            "dirty": bool(_git(["status", "--porcelain"], cwd)),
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