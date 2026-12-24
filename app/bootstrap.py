"""Windows setup. Keep dependencies in a per-user private virtual environment."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


def run(*args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def main():
    if os.name!='nt':
        raise SystemExit('此启动器适用于 Windows 10/11。')
    if sys.version_info<(3,10) or sys.maxsize<=2**32:
        raise SystemExit('请使用 64 位 Python 3.10 或更新版本，推荐 3.12 或 3.13。')
    root=Path(__file__).resolve().parent
    suffix='2.0'
    local=Path(os.environ.get('LOCALAPPDATA',Path.home()/'AppData'/'Local'))
    target=local/'GlassShot'/('runtime-'+suffix)
    python=target/'Scripts'/'python.exe'
    pythonw=target/'Scripts'/'pythonw.exe'
    if not python.is_file() or not pythonw.is_file():
        print('首次运行，正在创建独立的 Python 环境…',flush=True)
        run(sys.executable,'-m','venv',target)
    req=root/'requirements.txt'
    stamp=target/'ready-2.0.txt'
    if not stamp.exists() or stamp.read_bytes()!=req.read_bytes() or '--repair' in sys.argv:
        print('正在安装界面、截图和拼接所需的组件，请保持联网。',flush=True)
        run(python,'-m','pip','install','--disable-pip-version-check','--only-binary=:all:','-r',req)
        run(python,'-c','import numpy, mss, win32com.client; from PySide6 import QtCore,QtGui,QtWidgets')
        stamp.write_bytes(req.read_bytes())
    if '--build' in sys.argv:
        print('正在生成独立的 Windows 程序…',flush=True)
        run(python,'-m','pip','install','--disable-pip-version-check','pyinstaller>=6.10,<7')
        run(python,'-m','PyInstaller','--clean','--noconfirm','--onefile','--windowed',
            '--name','GlassShot','--add-data',str(root/'GlassShot.ico')+';.', '--icon',root/'GlassShot.ico','--collect-submodules','mss',
            '--exclude-module','PySide2','--exclude-module','PyQt5','--exclude-module','PyQt6',
            root/'glassshot.py',cwd=root)
        print('程序已生成',root/'dist'/'GlassShot.exe')
    elif '--test' in sys.argv:
        run(python,'-m','unittest','discover','-s','tests','-v',cwd=root)
    else:
        subprocess.Popen([str(pythonw),str(root/'launch.pyw')],cwd=root,close_fds=True)


if __name__=='__main__':
    try:
        main()
    except subprocess.CalledProcessError as err:
        print('启动未完成。请检查上方提示、网络连接及 Python 版本，然后重新运行。')
        raise SystemExit(err.returncode)
