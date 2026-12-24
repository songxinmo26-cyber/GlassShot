"""Windows shortcut and single-instance services. No keyboard hooks."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import string
import sys

DEFAULT_KEY = 'Ctrl+Alt+S'
DEFAULT_COLD = 'Ctrl+Alt+G'
ACTIONS = [('last','按上次模式直接框选'), ('show','呼出悬浮工具栏'),
           ('camera','单张截图'), ('down','向下滚动截图'), ('up','向上滚动截图'),
           ('both','双向滚动截图')]
MODS = {'Ctrl':2, 'Alt':1, 'Shift':4}
KEYS = {k:ord(k) for k in string.ascii_uppercase+string.digits}
KEYS.update({'F'+str(i):111+i for i in range(1,12)})
COLD_KEYS = ['Ctrl+Alt+'+k for k in string.ascii_uppercase+string.digits]
MARKER = 'GlassShot 2 · 流光长截图'
ICON = Path(__file__).resolve().with_name('GlassShot.ico')


def combo(s):
    """Canonical display order prevents distinct spellings from colliding."""
    parts=s.split('+')
    if len(parts)<2 or parts[-1] not in KEYS or not set(parts[:-1])<=set(MODS):
        raise ValueError('请按 Ctrl 或 Alt，再加字母、数字或 F1–F11。')
    mods=set(parts[:-1])
    if not mods.intersection(('Ctrl','Alt')) or len(mods)!=len(parts)-1:
        raise ValueError('请加上 Ctrl 或 Alt，避免影响正常输入。')
    name='+'.join([k for k in MODS if k in mods]+[parts[-1]])
    if name in ('Alt+F4','Ctrl+F4','Ctrl+Alt+F4'):
        raise ValueError('请避开关闭窗口的组合键。')
    return name, sum(MODS[m] for m in mods), KEYS[parts[-1]]


class WinKeys:
    def __init__(self, hwnd):
        self.hwnd=ctypes.c_void_p(hwnd)
        self.api=ctypes.windll.user32

    def register(self, index, mods, key):
        return bool(self.api.RegisterHotKey(self.hwnd,index,mods|0x4000,key))

    def unregister(self, index):
        self.api.UnregisterHotKey(self.hwnd,index)


class Binding:
    """Acquire the replacement before releasing the current registration."""
    def __init__(self, backend):
        self.backend=backend
        self.name=''
        self.index=0

    def apply(self, name, cold='', update_link=None):
        normalized,mods,key=combo(name)
        if normalized==cold:
            raise ValueError('两个快捷键需要不同，请更换其中一个。')
        if cold and cold not in COLD_KEYS:
            raise ValueError('桌面启动键只支持 Ctrl+Alt 加字母或数字。')
        changed=normalized!=self.name
        slot=0x3871 if self.index!=0x3871 else 0x3872
        if changed and not self.backend.register(slot,mods,key):
            raise ValueError(f'{normalized} 已被占用或被系统保留，请换一个组合。')
        try:
            if update_link is not None:
                if cold:
                    _,m,k=combo(cold)
                    if not self.backend.register(0x3873,m,k):
                        raise ValueError('桌面启动键已被占用，请试试另一个字母。')
                    self.backend.unregister(0x3873)
                update_link(cold)
        except Exception:
            if changed:
                self.backend.unregister(slot)
            raise
        if changed:
            self.close()
            self.name=normalized
            self.index=slot
        return normalized

    def close(self):
        if self.index:
            self.backend.unregister(self.index)
        self.name=''
        self.index=0


class Instance:
    """A second launch signals the first window in this Windows logon session."""
    def __init__(self):
        self.duplicate=False
        self.handle=None
        if os.name!='nt':
            return
        api=self.api=ctypes.WinDLL('kernel32',use_last_error=True)
        api.CreateEventW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_wchar_p]
        api.CreateEventW.restype=ctypes.c_void_p
        ctypes.set_last_error(0)
        h=api.CreateEventW(None,0,0,'Local\\GlassShot.Flow.v2.Activate')
        if h:
            self.duplicate=ctypes.get_last_error()==183
            self.handle=ctypes.c_void_p(h)
            if self.duplicate:
                api.SetEvent(self.handle)

    def activated(self):
        return bool(self.handle and self.api.WaitForSingleObject(self.handle,0)==0)

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle=None


def launch_target():
    if getattr(sys,'frozen',False):
        exe=Path(sys.executable)
        return exe,'',exe.parent,exe
    exe=ICON.parent.parent/'GlassShot.exe'
    if exe.is_file() and ICON.parent.name=='app':
        return exe,'',exe.parent,ICON
    python=Path(sys.executable).with_name('pythonw.exe')
    return python, '"'+str(ICON.with_name('launch.pyw'))+'"',ICON.parent,ICON


def desktop_path():
    from art import C
    directory=C.QStandardPaths.writableLocation(C.QStandardPaths.DesktopLocation)
    if not directory:
        raise OSError('无法找到桌面目录。')
    return Path(directory)/'GlassShot.lnk'


def desktop_link(key):
    """Only change a link this app owns and only on an explicit settings save."""
    from win32com.client import Dispatch
    return write_link(Dispatch('WScript.Shell'),desktop_path(),key)


def write_link(shell,dest,key):
    if not dest.parent.is_dir():
        raise OSError('无法找到桌面目录。')
    existed=dest.exists()
    if not key and not existed:
        return
    link=shell.CreateShortcut(str(dest))
    if existed and link.Description!=MARKER:
        raise OSError('桌面已存在同名快捷方式，请先将它改名。')
    if not key:
        if existed:
            dest.unlink()
        return
    if key not in COLD_KEYS:
        raise ValueError('桌面组合键格式不支持。')
    exe,args,folder,ico=launch_target()
    if not exe.is_file():
        raise OSError('找不到程序入口，请重新解压完整目录。')
    link.TargetPath=str(exe)
    link.Arguments=args
    link.WorkingDirectory=str(folder)
    link.IconLocation=str(ico)+',0'
    link.Description=MARKER
    link.Hotkey=key.upper()
    link.Save()
    if not dest.is_file():
        raise OSError('未能写入桌面快捷方式。')
