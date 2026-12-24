"""Capture thread and Windows input. The GUI only consumes queue messages."""
from __future__ import annotations

import ctypes
import datetime
import os
import time
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from stitch import Strip, Page, gray

# Per-session bounds include the first frame.
MAX_FRAMES = 100
MAX_PIXELS = 120_000_000
# Poll, earliest acceptance, quiet interval, max settle, coverage, wheel cap.
PROFILES = ((.033,.185,.088,.95,.28,3),
            (.022,.094,.056,.72,.42,5),
            (.016,.052,.032,.54,.56,8))


def enable_dpi():
    if os.name == 'nt':
        try:
            if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
                return
        except (AttributeError, OSError):
            pass
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass


def key_down(code):
    return bool(os.name == 'nt' and ctypes.windll.user32.GetAsyncKeyState(code) & 0x8000)


class Cancelled(Exception):
    pass


class ChangedTarget(Exception):
    pass


class Controls:
    def __init__(self):
        self.stop = threading.Event()
        self.pause = threading.Event()
        self.recenter = threading.Event()
        self.reverse = threading.Event()

    def toggle(self):
        if self.pause.is_set():
            self.recenter.set()
            self.pause.clear()
        else:
            self.pause.set()

    def wait(self, delay=0.):
        if self.stop.wait(max(0.,delay)):
            raise Cancelled()
        while self.pause.is_set():
            if self.stop.wait(.04):
                raise Cancelled()


class WindowsSource:
    def __init__(self, box, controls, single=False):
        self.box, self.controls, self.single = box,controls,single
        self.target = None

    def __enter__(self):
        if os.name != 'nt':
            raise RuntimeError('实屏捕获需要 Windows 10 或 11。你可以先试试内置演示。')
        from ctypes import wintypes as wt
        import mss
        self.point = wt.POINT
        self.user = ctypes.windll.user32
        self.user.WindowFromPoint.argtypes = [wt.POINT]
        self.user.WindowFromPoint.restype = wt.HWND
        self.user.GetAncestor.argtypes = [wt.HWND, wt.UINT]
        self.user.GetAncestor.restype = wt.HWND
        self.user.mouse_event.argtypes = [wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, ctypes.c_size_t]
        self.user.mouse_event.restype = None
        self.monitor = mss.mss()
        x,y,w,h = self.box
        self.region = dict(left=x, top=y, width=w, height=h)
        self.center = (x+w//2, y+h//2)
        return self

    def __exit__(self, *_):
        self.monitor.close()

    def _root(self, pos):
        hwnd = self.user.WindowFromPoint(self.point(*pos))
        return self.user.GetAncestor(hwnd, 2) if hwnd else None

    def prepare(self):
        self.controls.wait(.115)
        if self.single:
            return
        self.target = self._root(self.center)
        if not self.target:
            raise ChangedTarget('没有找到可滚动的窗口，请重新框选。')
        self.user.SetCursorPos(*self.center)
        self.controls.wait(.065)

    def _check(self, before_scroll=False):
        if self.single:
            return
        self.controls.wait()
        if self._root(self.center) != self.target:
            raise ChangedTarget('选区被其他窗口遮挡，已停止滚动。')
        pos = self.point()
        if not self.user.GetCursorPos(ctypes.byref(pos)):
            raise ChangedTarget('无法读取鼠标位置。')
        if (pos.x,pos.y) == (0,0):
            raise Cancelled()
        if self.controls.recenter.is_set():
            self.controls.recenter.clear()
            self.user.SetCursorPos(*self.center)
            pos.x, pos.y = self.center
        x,y,w,h = self.box
        if before_scroll and (not (x <= pos.x < x+w and y <= pos.y < y+h)
                              or self._root((pos.x,pos.y)) != self.target):
            # No wheel events are sent to a different window or to the HUD.
            self.controls.pause.set()
            self.controls.wait()
            self._check(True)

    def grab(self):
        self._check()
        # Keep the MSS buffer alive via the NumPy view. Only accepted rows
        # are copied by Strip, including the first full frame.
        return np.asarray(self.monitor.grab(self.region))[:, :, 2::-1]

    def scroll(self, steps):
        self._check(True)
        # A held launch chord can turn a vertical wheel into zoom or pan.
        deadline=time.monotonic()+5
        while any(key_down(k) for k in (0x10,0x11,0x12,0x5b,0x5c)):
            if time.monotonic()>=deadline:
                raise ChangedTarget('请松开组合键后重试，已停止滚动。')
            self.controls.wait(.025)
            self._check(True)
        self.controls.wait()
        self.user.mouse_event(0x0800, 0, 0, (-120*steps) & 0xffffffff, 0)


class DemoSource:
    """The demo uses the same registration and assembly as a real capture."""
    def __init__(self, page, controls, mode='down'):
        self.page, self.controls, self.y = page, controls, 0
        self.view = 520
        self.y = {'down':0, 'up':len(page)-self.view, 'both':(len(page)-self.view)//2}[mode]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def prepare(self):
        self.controls.wait(.18)

    def grab(self):
        return self.page[self.y:self.y+self.view].copy()

    def scroll(self, steps):
        self.y = max(0,min(len(self.page)-self.view,self.y+steps*98))


@dataclass
class Outcome:
    strip: Strip | None = None
    note: str = ''
    warning: bool = False
    path: Path | None = None
    demo: bool = False
    seconds: float = 0.


def _probe(frame):
    """About 160 by 110 samples, independent of desktop resolution."""
    h,w = frame.shape[:2]
    return frame[::max(1,h//110), :w-min(16,w//10):max(1,w//160)].astype(np.int16)


def _settle(source, control, before, profile):
    """Wait for actual movement followed by quiet, without converting full frames."""
    interval, minimum, quiet, timeout, _, _ = profile
    previous = before
    elapsed = stable = 0.
    # Use poll counts as a lower bound, so a single stalled display read
    # can't be mistaken for a sequence of stable frames.
    while elapsed < timeout:
        control.wait(interval)
        elapsed += interval
        frame = source.grab()
        sample = _probe(frame)
        changed = np.count_nonzero(np.abs(sample-before)>6) > max(2,sample.size*.0001)
        active = np.count_nonzero(np.abs(sample-previous)>6) > sample.size*.003
        stable = 0. if active else stable + interval
        if changed and elapsed >= minimum and stable >= quiet:
            break
        if not changed and elapsed >= max(.29,minimum*2) and stable >= .12:
            break
        previous = sample
    return frame


def capture(source, control, notify, speed=2, single=False, mode='down', preview=True):
    """Capture one shot, a single direction, or both from an arbitrary origin."""
    begin = time.monotonic()
    result = Outcome(demo=isinstance(source,DemoSource))
    profile = PROFILES[speed]
    target, cap = profile[-2:]
    direction = -1 if mode in ('up','both') else 1
    auto_turn = mode == 'both' and not single
    turn = getattr(control,'reverse',None)
    def progress():
        s = result.strip
        thumb = None
        if preview:
            thumb = s.preview(288,360,tail=direction>0,head=direction<0)
        notify('progress', (s.width,s.height,s.count,thumb,direction))
    try:
        with source:
            source.prepare()
            begin = time.monotonic()
            first = source.grab()
            page = Page(first)
            before = _probe(first)
            s = result.strip = page.strip
            progress()
            if single:
                result.note = '单张截图'
                return result
            del first
            initial = 2 if speed==2 and page.h>=600 else 1
            steps = initial
            estimates = []
            for _ in range(MAX_FRAMES*3):
                if s.count >= MAX_FRAMES:
                    break
                control.wait()
                if turn and turn.is_set():
                    turn.clear()
                    direction *= -1
                    auto_turn = False
                    steps = initial
                    estimates.clear()
                    progress()
                source.scroll(direction*steps)
                frame = _settle(source, control, before, profile)
                control.wait()
                current = gray(frame)
                hit = page.match(current,direction)
                # Confirm unchanged/ambiguous frames without scrolling again.
                if not hit.ok:
                    for delay in ((.16,.24),(.09,.15),(.052,.09))[speed]:
                        control.wait(delay)
                        frame = source.grab()
                        current = gray(frame)
                        hit = page.match(current,direction)
                        if hit.ok:
                            break
                if hit.still:
                    if auto_turn or (turn and turn.is_set()):
                        if turn:
                            turn.clear()
                        auto_turn = False
                        direction *= -1
                        steps = initial
                        estimates.clear()
                        progress()
                        continue
                    result.note = '画面不再移动'
                    if s.count == 1:
                        result.note = '未检测到滚动，已保留第一屏。请确认选区中心可以滚动。'
                        result.warning = True
                    return result
                if not hit.ok:
                    result.note = '重叠不够或内容重复，已停在可靠接缝。建议扩大选区或改为稳健。'
                    result.warning = True
                    return result
                if s.width * (s.height+page.added(hit,direction)) > MAX_PIXELS:
                    result.note = '已达像素上限，请分段截取。'
                    result.warning = True
                    return result
                page.accept(frame,current,hit,direction)
                before = _probe(frame)
                progress()
                # Estimate detent size from recent movement. A short step at a
                # boundary should never inflate the next scroll dramatically.
                estimates.append(hit.shift/steps)
                estimates = estimates[-4:]
                area = page.h-hit.top-hit.bottom
                desired = max(1,round(target*area/max(estimates)))
                if hit.score < .65:
                    desired = min(desired,max(1,steps-1))
                steps = min(cap,steps+(2 if speed==2 else 1),desired)
                del frame
            result.note = '已达到滚动次数上限，请分段截取。'
            result.warning = True
    except Cancelled:
        result.note = '手动结束'
    except Exception as exc:
        result.note = str(exc) or type(exc).__name__
        result.warning = True
    finally:
        result.seconds = time.monotonic()-begin
    return result


def auto_save(result, directory):
    if not result.strip or result.demo:
        return
    name = datetime.datetime.now().strftime('GlassShot_%Y%m%d_%H%M%S_%f.png')
    try:
        result.path = result.strip.save(Path(directory)/name)
    except Exception as exc:
        result.warning = True
        result.note = '自动保存失败，图像仍在内存中。请点“另存为”选择可写目录。' + str(exc)


class SessionKeys:
    """Temporarily reserve F7/F8/F9 so supported browsers don't receive them too."""
    def __init__(self, events):
        self.events = events
        self.exit = threading.Event()
        self.thread = threading.Thread(target=self.listen, daemon=True, name='GlassShot-Keys')
        self.thread.start()

    def close(self):
        self.exit.set()
        self.thread.join(.3)

    def listen(self):
        from ctypes import wintypes as wt
        u = ctypes.windll.user32
        codes = {0x76:'pause', 0x77:'finish', 0x78:'reverse'}
        registered = {k for k in codes if u.RegisterHotKey(None, k, 0x4000, k)}
        fallback = set(codes) - registered
        held = {k for k in fallback if key_down(k)}
        msg = wt.MSG()
        try:
            while not self.exit.wait(.016):
                while u.PeekMessageW(ctypes.byref(msg),None,0x312,0x312,1):
                    if msg.wParam in registered:
                        self.events.put(('key',codes[msg.wParam]))
                pressed = {k for k in fallback if key_down(k)}
                for k in pressed-held:
                    self.events.put(('key',codes[k]))
                held = pressed
        finally:
            for k in registered:
                u.UnregisterHotKey(None,k)
