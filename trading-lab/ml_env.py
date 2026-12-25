"""Set up the optional, isolated ML dependencies or test the frozen research code."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE / 'EURUSD_recall'
TARGET = Path.home()/'.venvs'/'trading-analyzer-312'
PY = TARGET / 'bin/python'
TAG = TARGET / '.trading-analyzer-managed'
MARK = 'trading-analyzer-312-v1'
PINS = ('numpy==2.3.5','pandas==2.2.3','scipy==1.17.0','scikit-learn==1.8.0')


def is312(exe):
    if not exe:
        return False
    return subprocess.run([str(exe),'-I','-c','import sys;sys.exit(sys.version_info[:2]!=(3,12))'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode==0


def install():
    if tuple((LAB/'requirements.txt').read_text().splitlines()) != PINS:
        sys.exit('Review the changed requirements before installing.')
    if os.path.lexists(TARGET):
        if TARGET.is_symlink() or TAG.is_symlink() or not TAG.is_file() or TAG.read_text()!=MARK:
            sys.exit('Existing environment was preserved. To test it, use --test --python /path/to/python3.12')
    else:
        native = next((e for e in (shutil.which('python3.12'),sys.executable,shutil.which('python3')) if is312(e)),None)
        conda = os.getenv('CONDA_EXE') or shutil.which('conda')
        if not native and not conda:
            sys.exit('Python 3.12 or Conda is needed for the optional model tests. The dashboard works independently.')
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        print('Creating the dedicated Python 3.12 environment in', TARGET, flush=True)
        if native:
            subprocess.run([native,'-I','-m','venv',str(TARGET)],check=True)
        else:
            subprocess.run([conda,'create','--yes','--prefix',str(TARGET),'python=3.12','pip'],check=True)
        with TAG.open('x') as f:
            f.write(MARK)
    if not PY.is_file() or not is312(PY):
        sys.exit('Dedicated Python 3.12 is unavailable. Check the environment before retrying.')
    prefix=subprocess.check_output([str(PY),'-I','-c','import sys;print(sys.prefix)'],text=True).strip()
    if Path(prefix).resolve()!=TARGET.resolve():
        sys.exit('The selected interpreter belongs to a different environment. Installation stopped.')
    subprocess.run([str(PY),'-I','-m','pip','--isolated','install','--only-binary=:all:',*PINS],check=True)


def verify(exe):
    if not exe.is_file() or not is312(exe):
        sys.exit('Run python3 -B trading-lab/ml_env.py --install from the repository root first.')
    check="from importlib.metadata import version; import sys;sys.exit(any(version(p.split('==')[0]) != p.split('==')[1] for p in sys.argv[1:]))"
    if subprocess.run([str(exe),'-I','-c',check,*PINS]).returncode:
        sys.exit('Pinned research libraries missing or different. Use --install for a dedicated environment.')
    env=os.environ.copy()
    for k in ('PYTHONHOME','PYTHONPATH'):
        env.pop(k,None)
    for opts in (['verify.py'],['-m','unittest','-v','test_followthrough']):
        subprocess.run([str(exe),'-s','-B',*opts],cwd=LAB,env=env,check=True)
    print('ML verification passed with',exe)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--install',action='store_true',help='Create the isolated ML environment, install and verify.')
    mode.add_argument('--test',action='store_true',help='Only verify. No pip install.')
    ap.add_argument('--python',type=Path,help='Use an existing Python 3.12 executable with --test.')
    args=ap.parse_args()
    if args.install and args.python:
        ap.error('--python is for --test only')
    try:
        if args.install:
            install()
        verify(args.python.expanduser().absolute() if args.python else PY)
    except (OSError,subprocess.CalledProcessError) as exc:
        sys.exit('ML setup or verification stopped. '+str(exc))
