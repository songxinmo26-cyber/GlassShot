"""GlassShot · compact, always-on-top Windows capture bar."""
from __future__ import annotations

import ctypes
import math
import os
from pathlib import Path
import queue
import sys
import threading
import time
import traceback

import numpy as np

from capture import (enable_dpi, key_down, Controls, WindowsSource, DemoSource,
                     capture, auto_save, SessionKeys)
enable_dpi()

from art import (C,G,W,Qt,P,R,INK,MUTED,BLUE,color,gradient,box,oval,line,text,icon,
                 logo,glass,lens,native_blur,font)
from desktop import (painter,point,rgb_image,demo_page,Selector,Hud,hud_position,Viewer,SampleView)

from preferences import Preferences
from shortcuts import (DEFAULT_KEY, ACTIONS, ICON, COLD_KEYS, Binding, WinKeys, Instance,
                       desktop_link, desktop_path)

WIDTH, HEIGHT = 562, 68
MODES = ('camera','down','up','both')
SPEEDS = ('稳健','标准','极速')
MODE_LABELS = ('单张','下滚','上滚','双向')
OPTIONS = {
    'camera':'单张截图','down':'从当前位置向下截','up':'从当前位置向上截',
    'both':'从中间开始，先向上再向下','speed':'调整滚动速度','more':'更多选项',
    'close':'关闭工具栏','preview':'预览长图','copy':'复制图片','save':'另存为 PNG',
    'folder':'打开保存目录','home':'重新截图','pause':'暂停或继续  F7',
    'reverse':'切换滚动方向  F9','finish':'结束并保存  F8'
}


class Menu(W.QWidget):
    """Small transient panel. Qt.Popup closes on outside clicks and Escape."""
    def __init__(self, owner, key):
        super().__init__(owner,Qt.Popup|Qt.FramelessWindowHint|Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.owner=owner
        self.speed=key=='speed'
        if self.speed:
            self.rows=[('speed'+str(i),s,detail) for i,(s,detail) in enumerate(zip(
                SPEEDS,('慢加载页面','日常文档','静态长页')))]
        else:
            self.rows=[('copy_on','自动复制','copy'),('show_hud','悬浮预览','screen'),
                       ('directory','更改保存位置','folder'),('demo','试用双向滚动','play'),
                       ('settings','快捷键设置','keyboard'),
                       ('help','使用说明','long'),('min','收起工具栏','min'),('exit','退出应用','close')]
        self.active=owner.speed if self.speed else -1
        self.rh=48 if self.speed else 40
        self.setFixedSize(232 if self.speed else 248,20+self.rh*len(self.rows))
        g=owner.screen().availableGeometry()
        x=owner.x()+round(R(*owner.hitboxes[key]).right())
        y=owner.y()+owner.height()+8
        if y+self.height()>g.bottom():
            y=owner.y()-self.height()-8
        self.move(max(g.x(),min(g.right()-self.width(),x-self.width())),max(g.y(),y))
        self.blur=native_blur(self,21)

    def hideEvent(self,e):
        if self.owner.menu is self:
            self.owner.menu=None
            self.owner.hover=''
            self.owner.update()
        self.deleteLater()

    def item(self,e):
        i=math.floor((point(e).y()-10)/self.rh)
        return i if 0<=i<len(self.rows) else -1

    def mouseMoveEvent(self,e):
        self.active=self.item(e)
        self.setCursor(Qt.PointingHandCursor if self.active>=0 else Qt.ArrowCursor)
        self.update()

    def select(self,i):
        key=self.rows[i][0]
        if key in ('copy_on','show_hud'):
            self.owner.action(key)
            self.update()
        else:
            self.hide()
            self.owner.action(key)

    def mousePressEvent(self,e):
        i=self.item(e)
        if not self.rect().contains(point(e).toPoint()):
            self.hide()
        elif e.button()==Qt.LeftButton and i>=0:
            self.select(i)

    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Escape:
            self.hide()
        elif e.key() in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space) and self.active>=0:
            self.select(self.active)
        elif e.key() in (Qt.Key_Up,Qt.Key_Down,Qt.Key_Tab):
            self.active=(self.active+(-1 if e.key()==Qt.Key_Up else 1))%len(self.rows)
            self.update()

    def paintEvent(self,e):
        p=painter(self)
        width=self.width()
        glass(p,(0,0,width,self.height()),21,None,self.blur)
        for i,(key,label,extra) in enumerate(self.rows):
            cy=10+self.rh*(i+.5)
            selected=self.speed and self.owner.speed==i
            if self.active==i or selected:
                lens(p,(9,cy-self.rh/2+1,width-18,self.rh-2),14,selected)
            if self.speed:
                text(p,(25,cy-16,53,32),label,15,BLUE if selected else INK,True)
                text(p,(83,cy-16,97,32),extra,13,MUTED)
                if selected:
                    icon(p,'check',width-32,cy,20,BLUE,2.6)
            else:
                icon(p,extra,32,cy,19,INK,1.85)
                text(p,(55,cy-17,157,34),label,14,INK)
                if i<2:
                    on=getattr(self.owner,key)
                    box(p,(width-59,cy-11,37,22),11,'#0087f4' if on else '#97a8b9')
                    oval(p,width-48+(15 if on else 0),cy,8.8,8.8,'white')
        p.end()


class Window(W.QWidget):
    def __init__(self, ephemeral=False):
        super().__init__(None,Qt.Window|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowMinimizeButtonHint)
        self.setWindowTitle('流光长截图  ·  GlassShot')
        self.binding=None
        self.tray=None
        self.force_exit=False
        self.instance=None
        self.preferences=None
        self.key_error=''
        self.tray_notice=False
        self.pending=False
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedSize(WIDTH,HEIGHT)
        self.ephemeral=ephemeral
        self.settings=None if ephemeral else C.QSettings('GlassShot','GlassShot')
        self.hotkeys=None
        self.combo=self.read('hotkey/global',DEFAULT_KEY)
        self.cold=self.read('hotkey/desktop','')
        self.intent=self.read('hotkey/action','last')
        self.stay=bool(int(self.read('hotkey/tray',1)))
        if self.intent not in dict(ACTIONS):
            self.intent='last'
        if self.cold not in COLD_KEYS:
            self.cold=''
        default=Path(C.QStandardPaths.writableLocation(C.QStandardPaths.PicturesLocation)
                     or str(Path.home()/'Pictures'))/'流光长截图'
        self.folder=Path(self.read('folder',str(default)))
        self.mode=self.read('mode','down')
        if self.mode not in MODES:
            self.mode='down'
        self.speed=int(self.read('speed',2))%3
        self.copy_on=bool(int(self.read('copy',1)))
        self.show_hud=bool(int(self.read('hud',1)))
        self.view='home'
        self.hitboxes={}
        self.hover=self.down=self.focus=''
        self.drag=None
        self.light=None
        self.menu=None
        self.note=''
        self.expire=0.
        self.result=self.mini=None
        self.selectors=[]
        self.hud=self.controls=self.worker=self.sample=None
        self.inbox=queue.SimpleQueue()
        self.frame_stats=(0,0,0)
        self.direction=-1
        self.saving=self.stop_requested=self.closing=False
        self.springs={}
        self.last_tick=time.monotonic()
        g=W.QApplication.primaryScreen().availableGeometry()
        self.move(g.center().x()-WIDTH//2,g.y()+30)
        im=G.QPixmap(128,128)
        im.fill(Qt.transparent)
        p=painter(im)
        logo(p,0,0,128)
        p.end()
        appicon=G.QIcon(str(ICON))
        self.setWindowIcon(appicon if not appicon.isNull() else G.QIcon(im))
        W.QApplication.instance().setWindowIcon(self.windowIcon())
        self.blur=native_blur(self,24)
        self.timer=C.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(30)
        if not ephemeral:
            if os.name=='nt':
                self.binding=Binding(WinKeys(int(self.winId())))
                try:
                    self.combo=self.binding.apply(self.combo,self.cold)
                except ValueError as ex:
                    self.key_error=str(ex)
                    C.QTimer.singleShot(650,self.key_warning)
            if W.QSystemTrayIcon.isSystemTrayAvailable():
                self.install_tray()
            W.QApplication.instance().aboutToQuit.connect(self.shutdown)

    def key_warning(self):
        self.toast(self.key_error+' 请在 … → 快捷键设置 中修改。',6)

    def configure(self,name,intent,cold,stay):
        if intent not in dict(ACTIONS):
            raise ValueError('请选择按键动作。')
        if self.binding is None:
            raise OSError('全局快捷键需要 Windows 10 或 11。')
        link=desktop_link if cold!=self.cold or (cold and not desktop_path().is_file()) else None
        self.combo=self.binding.apply(name,cold,link)
        self.key_error=''
        self.intent=intent
        self.cold=cold
        self.stay=bool(stay)
        for key,v in (('global',self.combo),('desktop',cold),('action',intent),('tray',int(stay))):
            self.write('hotkey/'+key,v)
        self.refresh_tray()

    def nativeEvent(self,event_type,message):
        # Windows sends WM_HOTKEY even when the owner window is hidden.
        binding=getattr(self,'binding',None)
        if os.name=='nt' and binding is not None and binding.index:
            from ctypes import wintypes as wt
            msg=wt.MSG.from_address(int(message))
            if msg.message==0x0312 and msg.wParam==binding.index:
                if not self.pending:
                    self.pending=True
                    C.QTimer.singleShot(0,self.fire)
                return True,0
        return super().nativeEvent(event_type,message)

    def fire(self):
        self.pending=False
        if W.QApplication.activeModalWidget() or self.preferences:
            return
        if self.view not in ('home','result') or self.saving:
            return
        if self.menu:
            self.menu.hide()
        if self.intent=='show':
            self.reveal()
            return
        self.quick(self.mode if self.intent=='last' else self.intent)

    def quick(self,mode):
        if self.view not in ('home','result') or self.saving or W.QApplication.activeModalWidget():
            return
        if self.view=='result':
            if self.result and self.result.strip and not self.result.path and not self.result.demo:
                self.reveal()
                self.toast('当前截图尚未保存，请先另存为。')
                return
            self.action('home')
        self.action(mode)

    def reveal(self):
        if self.preferences:
            self.preferences.raise_()
            self.preferences.activateWindow()
            return
        if self.view in ('capturing','selecting'):
            return
        if not any(screen.availableGeometry().contains(self.frameGeometry().center())
                   for screen in W.QApplication.screens()):
            geo=W.QApplication.primaryScreen().availableGeometry()
            self.move(geo.center().x()-WIDTH//2,geo.y()+30)
        self.restore()

    def show_preferences(self):
        if self.view in ('capturing','selecting','demo') or self.saving or W.QApplication.activeModalWidget():
            return
        if self.preferences:
            self.preferences.raise_()
            return
        dialog=Preferences(self)
        self.preferences=dialog
        try:
            saved=dialog.exec() if hasattr(dialog,'exec') else dialog.exec_()
        finally:
            self.preferences=None
            dialog.deleteLater()
        if saved:
            self.toast('已保存  '+self.combo if not self.cold else '已保存运行键和桌面启动键。')

    def install_tray(self):
        self.tray=W.QSystemTrayIcon(self.windowIcon(),self)
        self.tray_menu=W.QMenu()
        self.tray_menu.setFont(font(14))
        def add(label,fn):
            a=self.tray_menu.addAction(label)
            a.triggered.connect(lambda checked=False: C.QTimer.singleShot(0,fn))
            return a
        add('显示工具栏',self.reveal)
        self.tray_menu.addSeparator()
        for key,label in zip(MODES,('单张截图','向下滚动','向上滚动','双向滚动')):
            add(label,lambda m=key:self.quick(m))
        self.tray_menu.addSeparator()
        self.pref_action=add('快捷键设置',self.show_preferences)
        add('打开截图文件夹',self.open_directory)
        self.tray_menu.addSeparator()
        add('退出 GlassShot',self.quit_app)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self.tray_clicked)
        self.refresh_tray()
        self.tray.show()

    def refresh_tray(self):
        if self.tray:
            name='未注册' if self.key_error else self.combo
            self.pref_action.setText('快捷键设置     '+name)
            self.tray.setToolTip('流光长截图 · GlassShot  '+name)

    def tray_clicked(self,reason):
        if reason in (W.QSystemTrayIcon.Trigger,W.QSystemTrayIcon.DoubleClick):
            self.reveal()

    def open_directory(self):
        if self.view in ('selecting','capturing'):
            return
        if not self.folder.is_dir():
            self.reveal()
            self.toast('还没有截图文件，请先完成一次截图。')
        else:
            G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(self.folder)))

    def collapse(self):
        if self.tray and self.tray.isVisible():
            self.hide()
            if not self.tray_notice:
                self.tray_notice=True
                self.tray.showMessage('流光长截图','已收至系统托盘，单击图标恢复。'+
                    ('' if self.key_error else '快捷键 '+self.combo),W.QSystemTrayIcon.Information,2500)
        else:
            self.showMinimized()

    def quit_app(self):
        if self.saving:
            self.toast('正在保存，请稍候再退出。')
            return
        if self.selectors:
            self.selected(None)
        self.force_exit=True
        if not self.close() and not self.closing:
            self.force_exit=False

    def shutdown(self):
        if self.binding:
            self.binding.close()
        if self.tray:
            self.tray.hide()
        if self.hotkeys:
            self.hotkeys.close()
            self.hotkeys=None
        if self.instance:
            self.instance.close()


    def read(self,name,default):
        return self.settings.value(name,default) if self.settings else default

    def write(self,name,value):
        if self.settings:
            self.settings.setValue(name,value)
            self.settings.sync()

    def toast(self,msg,duration=2.8):
        # Keep the controls usable even while reporting a save failure.
        self.note=msg
        self.expire=time.monotonic()+duration
        if not self.ephemeral:
            W.QToolTip.showText(self.mapToGlobal(C.QPoint(40,HEIGHT+3)),msg,self,C.QRect(),int(duration*1000))
        self.update()

    def go(self,view):
        self.view=view
        self.down=self.hover=self.focus=''
        self.light=None
        self.note=''
        self.hitboxes={}
        self.springs.clear()
        W.QToolTip.hideText()
        self.setCursor(Qt.ArrowCursor)
        self.update()

    def spring(self,name,goal):
        v=self.springs.setdefault(name,[float(goal),0.,float(goal)])
        v[2]=float(goal)
        return v[0]

    def tick(self):
        if self.instance and self.instance.activated():
            self.reveal()
        now=time.monotonic()
        dt=min(.048,now-self.last_tick)
        self.last_tick=now
        if self.note and now>self.expire:
            self.note=''
            self.update()
        if self.sample:
            self.sample.follow()
        if self.selectors and key_down(0x1b):
            self.selected(None)
        if self.hud and self.controls and self.hud.property('paused')!=self.controls.pause.is_set():
            self.hud.setProperty('paused',self.controls.pause.is_set())
            self.hud.update()
        while not self.inbox.empty():
            typ,data=self.inbox.get_nowait()
            if typ=='key' and self.view=='capturing':
                self.action(data)
            elif typ=='progress':
                self.frame_stats=data[:3]
                self.direction=data[4]
                if self.hud:
                    self.hud.feed(data)
                if self.view=='demo':
                    self.update()
            elif typ=='saving':
                self.saving=True
                if self.hud:
                    self.hud.update()
            elif typ=='done':
                self.complete(data)
            elif typ=='saved':
                self.saving=False
                path,error=data
                if error:
                    self.toast('保存失败，请换一个目录',4)
                else:
                    self.result.path=path
                    if self.result.note.startswith('自动保存失败'):
                        self.result.note='已另存到新位置'
                        self.result.warning=False
                    self.toast('已另存为 PNG')
                self.update()
        moving=False
        if self.isVisible():
            for v in self.springs.values():
                if abs(v[0]-v[2])<.002 and abs(v[1])<.01:
                    continue
                moving=True
                steps=max(1,math.ceil(dt/.007))
                for _ in range(steps):
                    v[1]+=((v[2]-v[0])*810.-v[1]*39.)*dt/steps
                    v[0]+=v[1]*dt/steps
        interval=16 if moving or self.view in ('capturing','demo','selecting') else (
            48 if self.isVisible() or self.saving else 200)
        if self.timer.interval()!=interval:
            self.timer.setInterval(interval)
        if moving:
            self.update()

    def button(self,p,key,x,w,symbol,label='',selected=False):
        r=(x,8,w,52)
        self.hitboxes[key]=r
        hot=key in (self.hover,self.focus) or (self.menu and key==('speed' if self.menu.speed else 'more'))
        f=self.spring('hot'+key,1. if hot else 0.)
        press=self.spring('press'+key,1. if self.down==key else 0.)
        mid=x+w/2
        p.save()
        p.translate(mid,34)
        p.scale(1-.075*press+.012*f,1-.095*press+.025*f)
        p.translate(-mid,-34)
        if selected:
            lens(p,r,17,True)
            box(p,(mid-11,54,22,3.3),1.65,gradient(mid-11,54,mid+11,54,'#25bfff','#0073ec'))
        elif f>.001:
            p.save()
            p.setOpacity(min(1.,f*.84))
            lens(p,r,17)
            p.restore()
        c=BLUE if selected or hot else INK
        if key=='close' and hot:
            c='#cb3341'
        if label:
            offset=-7 if key=='speed' else 0
            icon(p,symbol,mid-19+offset,33.5,21 if key!='speed' else 23,c,1.95)
            text(p,(mid-6+offset,15,39,37),label,15,c,True,'center')
            if key=='speed':
                icon(p,'chevron',mid+34,34,15,c,2.2)
        else:
            icon(p,symbol,mid,33.5,23 if key!='close' else 21,c,1.85)
        p.restore()

    def paintEvent(self,event):
        p=painter(self)
        try:
            self.hitboxes={}
            glass(p,(0,0,WIDTH,HEIGHT),24,self.light,self.blur)
            for x in (15,20):
                for y in (27,34,41):
                    oval(p,x,y,1.45,1.45,color('#29465d',128))
            if self.view=='home':
                for x in (91,348,498):
                    line(p,(x,19),(x,49),color('#375275',52),1.)
                    line(p,(x+1,19),(x+1,49),color('white',179),1.)
                for i,(x,w) in enumerate(((31,53),(99,78),(180,78),(261,78))):
                    key=MODES[i]
                    self.button(p,key,x,w,key,MODE_LABELS[i] if i else '',key==self.mode)
                self.button(p,'speed',356,95,'speed',SPEEDS[self.speed])
                self.button(p,'more',452,43,'more')
            elif self.view=='demo':
                paused=self.controls.pause.is_set()
                icon(p,'up' if self.direction<0 else 'down',54,34,24,BLUE)
                state='已暂停' if paused else ('正在上滚' if self.direction<0 else '正在下滚')
                text(p,(77,9,224,26),'演示  ·  '+state,14,INK,True)
                text(p,(77,33,200,24),'已拼接  '+str(self.frame_stats[1])+' px',13,MUTED)
                self.button(p,'pause',244,78,'play' if paused else 'pause','继续' if paused else '暂停')
                self.button(p,'reverse',327,78,'reverse','换向')
                self.button(p,'finish',409,78,'stop','结束',True)
            elif self.view=='result':
                s=self.result.strip
                warn=self.result.warning
                icon(p,'warn' if warn else 'check',52,34,23,'#ad5500' if warn else '#08775e',2.45)
                status='已保存' if self.result.path else '未保存'
                if self.result.path and warn:
                    status='已保存部分'
                if self.result.demo and not self.result.path:
                    status='演示结束'
                if not warn and s.count>1:
                    status+=f'  ·  {self.result.seconds:.1f} 秒'
                if self.saving:
                    status='正在保存…'
                text(p,(72,8,135,27),status,14,INK,True)
                text(p,(72,32,170,26),f'{s.width} × {s.height} px',13,MUTED)
                self.button(p,'preview',216,47,'eye')
                self.button(p,'copy',266,47,'copy')
                if not self.saving:
                    self.button(p,'save',316,47,'save')
                    self.button(p,'folder',366,47,'folder')
                    self.button(p,'home',419,80,'retry','再截',True)
            self.button(p,'close',505,49,'close')
            if self.focus in self.hitboxes:
                box(p,self.hitboxes[self.focus],16,None,BLUE,1.5)
        finally:
            p.end()

    def find(self,q):
        return next((k for k,r in self.hitboxes.items() if R(*r).contains(q)),'')

    def event(self,e):
        if e.type()==C.QEvent.ToolTip and hasattr(self,'hitboxes'):
            key=self.find(e.pos())
            tip=OPTIONS.get(key,'拖动工具栏')
            if self.view=='result' and not key and self.result:
                tip=self.result.note
            W.QToolTip.showText(e.globalPos(),tip,self)
            return True
        return super().event(e)

    @staticmethod
    def global_position(e):
        return e.globalPosition().toPoint() if hasattr(e,'globalPosition') else e.globalPos()

    def mouseMoveEvent(self,e):
        if self.drag is not None:
            self.move(self.global_position(e)-self.drag)
            return
        self.light=point(e)
        self.hover=self.find(self.light)
        self.setCursor(Qt.PointingHandCursor if self.hover else Qt.SizeAllCursor)
        self.timer.setInterval(16)
        self.update()

    def leaveEvent(self,e):
        self.hover=''
        self.light=None
        self.update()

    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton:
            return
        self.focus=''
        self.down=self.find(point(e))
        if not self.down:
            self.drag=self.global_position(e)-self.frameGeometry().topLeft()
        self.timer.setInterval(16)
        self.update()

    def mouseReleaseEvent(self,e):
        if e.button()!=Qt.LeftButton:
            return
        key=self.down
        self.drag=None
        self.down=''
        if key and self.find(point(e))==key:
            self.action(key)
        self.update()

    def focusNextPrevChild(self,next_):
        keys=list(self.hitboxes)
        if not keys:
            return False
        index=keys.index(self.focus) if self.focus in keys else (-1 if next_ else 0)
        self.focus=keys[(index+(1 if next_ else -1))%len(keys)]
        self.update()
        return True

    def keyPressEvent(self,e):
        if e.isAutoRepeat():
            return
        k=e.key()
        if k==Qt.Key_Comma and e.modifiers() & Qt.ControlModifier:
            self.show_preferences()
        elif k==Qt.Key_Escape:
            if self.view=='demo':
                self.action('finish')
            elif self.view=='result' and not self.saving:
                self.action('home')
            else:
                self.collapse()
        elif k in (Qt.Key_F7,Qt.Key_F8,Qt.Key_F9) and self.view=='demo':
            self.action({Qt.Key_F7:'pause',Qt.Key_F8:'finish',Qt.Key_F9:'reverse'}[k])
        elif k in (Qt.Key_Space,Qt.Key_Return,Qt.Key_Enter) and self.focus:
            self.action(self.focus)
        elif self.view=='home':
            key={Qt.Key_F6:self.mode,Qt.Key_Return:self.mode,Qt.Key_Up:'up',
                 Qt.Key_Down:'down',Qt.Key_B:'both',Qt.Key_S:'camera'}.get(k)
            if key:
                self.action(key)

    def action(self,key):
        if key=='close':
            self.close()
        elif key=='min':
            self.collapse()
        elif key=='exit':
            self.quit_app()
        elif key=='settings':
            self.show_preferences()
        elif key in MODES and self.view=='home':
            self.mode=key
            self.write('mode',key)
            self.select_area()
        elif key in ('speed','more') and self.view=='home':
            if self.menu:
                self.menu.hide()
            self.menu=Menu(self,key)
            self.menu.show()
        elif key.startswith('speed'):
            self.speed=int(key[-1])
            self.write('speed',self.speed)
        elif key=='help':
            W.QMessageBox.information(self,'流光长截图 · GlassShot',
                '点击工具后拖动框选，松开开始。双向会先上滚到顶，再下滚到底。\n\n'
                '全局快捷键  '+(self.combo if not self.key_error else '未注册')+
                '\n桌面启动键  '+(self.cold or '未开启')+'\n工具栏按 Ctrl + , 可设置快捷键。\n\n'
                '工具栏有焦点时\nS 单张　↑ 上滚　↓ 下滚　B 双向\nF6 重复上次模式　Esc 收起\n\n'
                '截取时\nF7 暂停或继续　F8 结束并保存　F9 改变方向\n鼠标离开选区会暂停，按 F7 可回到中心。\n\n'
                '请避开固定侧栏，尽量选足够高的区域。滚动过快或页面加载慢时，可改用稳健档。\n\n保存位置\n'+str(self.folder))
        elif key=='directory':
            directory=W.QFileDialog.getExistingDirectory(self,'选择保存位置',str(self.folder if self.folder.is_dir() else self.folder.parent))
            if directory:
                self.folder=Path(directory)
                self.write('folder',str(self.folder))
        elif key in ('copy_on','show_hud'):
            v=not getattr(self,key)
            setattr(self,key,v)
            self.write(dict(copy_on='copy',show_hud='hud')[key],int(v))
        elif key=='demo' and self.view=='home':
            self.start_job(demo=True)
        elif key in ('pause','reverse') and self.controls and not self.stop_requested and not self.saving:
            if key=='reverse':
                self.controls.recenter.set()
                self.controls.reverse.set()
                if self.controls.pause.is_set():
                    self.controls.toggle()
            else:
                self.controls.toggle()
            if self.hud:
                self.hud.update()
        elif key=='finish' and self.controls:
            self.stop_requested=True
            self.controls.stop.set()
        elif key=='home' and not self.saving and self.may_drop():
            self.result=self.mini=None
            self.go('home')
        elif key=='copy' and self.result:
            self.copy_image()
        elif key=='save' and not self.saving and self.result:
            self.save_as()
        elif key=='folder' and self.result:
            directory=self.result.path.parent if self.result.path else self.folder
            if not directory.exists() or not G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(directory))):
                self.toast('尚无保存目录，请先另存图片。')
        elif key=='preview' and self.result:
            if self.mini is None:
                self.mini=rgb_image(self.result.strip.preview(1250,18000))
            viewer=Viewer(self.mini,self)
            viewer.setAttribute(Qt.WA_DeleteOnClose)
            viewer.open()
        self.update()

    def may_drop(self):
        if self.result and not self.result.demo and self.result.strip and not self.result.path:
            answer=W.QMessageBox.question(self,'尚未保存','这张图还没有保存。确定要放弃吗？',
                                          W.QMessageBox.Yes|W.QMessageBox.No,W.QMessageBox.No)
            return answer==W.QMessageBox.Yes
        return True

    def select_area(self):
        if os.name!='nt':
            self.toast('实际截图需要 Windows 10 或 11，可先试试演示。',4)
            return
        self.timer.setInterval(16)
        self.hide()
        self.go('selecting')
        # Let the compositor retire the main window before showing overlays.
        C.QTimer.singleShot(62,self.show_selectors)

    def show_selectors(self):
        if self.view!='selecting':
            return
        try:
            for screen in W.QApplication.screens():
                self.selectors.append(Selector(screen,self.mode=="camera",self.selected,self.mode if self.mode!="camera" else "down"))
            if not self.selectors:
                raise RuntimeError('未找到显示器')
            self.selectors[0].activateWindow()
        except Exception as ex:
            self.selected(None)
            self.toast(str(ex)[:56],5)

    def selected(self,selection):
        if self.view!='selecting':
            return
        for overlay in self.selectors:
            overlay.hide()
            overlay.deleteLater()
        self.selectors.clear()
        if selection is None:
            self.go('home')
            self.restore()
        else:
            self.start_job(selection=selection)

    def start_job(self,selection=None,demo=False):
        self.frame_stats=(0,0,0)
        self.mini=None
        self.controls=controls=Controls()
        self.stop_requested=False
        self.saving=False
        mode="both" if demo else self.mode
        single=mode=="camera"
        self.direction=-1 if mode in ("up","both") else 1
        self.go('demo' if demo else 'capturing')
        if demo:
            source=DemoSource(demo_page(),controls,mode)
            self.sample=SampleView(self,source)
        else:
            rect,logical=selection
            source=WindowsSource(rect,controls,single)
            if not single and os.name=='nt':
                self.hotkeys=SessionKeys(self.inbox)
            if self.show_hud and not single:
                # Keep the monitor used for the selection first.
                screens=sorted(W.QApplication.screens(),key=lambda scr:not scr.geometry().intersects(logical))
                region=hud_position(logical,[scr.availableGeometry() for scr in screens])
                if region is not None:
                    self.hud=Hud(region,self)
        directory,speed=self.folder,self.speed
        need_preview=self.hud is not None and self.hud.height()>160
        def work():
            def post(kind,data=None):
                self.inbox.put((kind,data))
            result=capture(source,controls,post,speed,single,mode,need_preview)
            if result.strip and not demo:
                post('saving')
                auto_save(result,directory)
            post('done',result)
        self.worker=threading.Thread(target=work,name='GlassShot-Capture')
        self.worker.start()

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def complete(self,result):
        self.saving=False
        if self.sample:
            self.sample.close()
            self.sample.deleteLater()
            self.sample=None
        if self.hotkeys:
            self.hotkeys.close()
            self.hotkeys=None
        if self.hud:
            self.hud.close()
            self.hud.deleteLater()
            self.hud=None
        self.controls=None
        self.worker=None
        if self.closing and (result.demo or result.path or not result.strip):
            self.close()
            return
        self.closing=False
        self.result=result
        if result.strip is None:
            self.go('home')
            self.restore()
            self.toast(result.note[:55] or '已取消',5)
            return
        self.mini=None
        self.go('result')
        self.restore()
        if result.warning:
            self.toast(result.note,6)
        elif self.copy_on and not result.demo:
            self.copy_image(automatic=True)

    def copy_image(self,automatic=False):
        strip=self.result.strip
        if strip.pixels>42_000_000:
            self.toast('长图较大，已跳过复制，请直接使用 PNG 文件。',4)
            return
        try:
            data=strip.parts[0] if len(strip.parts)==1 else np.concatenate(strip.parts,axis=0)
            W.QApplication.clipboard().setImage(rgb_image(data))
            self.toast('已自动复制到剪贴板' if automatic else '已复制图片')
        except (MemoryError,RuntimeError):
            self.toast('复制失败，仍可保存 PNG 文件。')

    def save_as(self):
        name=self.result.path.name if self.result.path else 'GlassShot.png'
        chosen,_=W.QFileDialog.getSaveFileName(self,'另存为',str(self.folder/name),'PNG 图片 (*.png)')
        if chosen:
            path=Path(chosen)
            if path.suffix.lower()!='.png':
                path=Path(str(path)+'.png')
                if path.exists() and W.QMessageBox.question(self,'确认覆盖','该 PNG 文件已存在，是否覆盖？',
                    W.QMessageBox.Yes|W.QMessageBox.No,W.QMessageBox.No)!=W.QMessageBox.Yes:
                    return
            self.saving=True
            strip=self.result.strip
            def write():
                error=''
                try:
                    strip.save(path)
                except Exception as ex:
                    error=str(ex) or type(ex).__name__
                self.inbox.put(('saved',(path,error)))
            threading.Thread(target=write,name='GlassShot-Save').start()
            self.update()

    def closeEvent(self,event):
        if self.tray and self.stay and not self.force_exit and not self.closing and self.view in ('home','result'):
            self.collapse()
            event.ignore()
            return
        if self.saving:
            event.ignore()
            self.toast('正在保存，请稍候')
            return
        if self.controls is not None:
            self.closing=True
            self.controls.stop.set()
            event.ignore()
            return
        if not self.may_drop():
            event.ignore()
            return
        self.timer.stop()
        self.shutdown()
        event.accept()
        if not self.ephemeral:
            W.QApplication.quit()


def main():
    instance=Instance()
    if instance.duplicate:
        instance.close()
        return 0
    if os.name=='nt':
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('GlassShot.Flow.Desktop.2')
        except (AttributeError,OSError):
            pass
    app=W.QApplication(sys.argv)
    app.setApplicationName('GlassShot')
    app.setOrganizationName('GlassShot')
    app.setQuitOnLastWindowClosed(False)
    app.setFont(font(14))
    ui=Window()
    ui.instance=instance
    ui.show()
    return app.exec() if hasattr(app,'exec') else app.exec_()


if __name__=='__main__':
    try:
        sys.exit(main())
    except Exception:
        error=traceback.format_exc()
        if os.name=='nt':
            ctypes.windll.user32.MessageBoxW(None,error,'GlassShot 启动失败',0x10)
        else:
            raise
