"""Qt overlays and preview helpers. Selection coordinates stay on one display."""
from __future__ import annotations
import ctypes
import os
import numpy as np
from art import (C,G,W,Qt,P,R,color,gradient,shadow,pen,box,oval,text,icon,clip_round,
                 INK,BLUE,MUTED,logo,native_blur,glass,lens)


def rgb_image(arr):
    h,w = arr.shape[:2]
    return G.QImage(arr.data,w,h,w*3,G.QImage.Format_RGB888).copy()


def point(ev):
    return ev.position() if hasattr(ev,'position') else ev.localPos()


def painter(widget):
    p=G.QPainter(widget)
    p.setRenderHint(G.QPainter.Antialiasing)
    p.setRenderHint(G.QPainter.SmoothPixmapTransform)
    return p


def demo_page():
    """An offline scrollable sample for the built-in preview."""
    page=G.QImage(620,3120,G.QImage.Format_RGB32)
    page.fill(color('#f4f8fd'))
    p=painter(page)
    logo(p,36,38,48)
    text(p,(105,38,440,48),'GlassShot   /   双向滚动演示',23,INK,True)
    text(p,(36,113,565,49),'从中间出发，按顺序拼好整页',32,INK,True)
    text(p,(36,171,560,32),'起点标记    ·    本页共 12 段',18,MUTED)
    for i,title in enumerate(('清晨','车站','河岸','鸟鸣','野餐','山林','湖面','灯塔','归途','晚霞','新月','星空')):
        y=236+228*i
        tone=['#037be1','#188674','#6e57ce','#c7694d'][i%4]
        box(p,(36,y,548,202),22,'white','#dde6f2')
        text(p,(59,y+13,79,61),f'{i+1:02}',32,tone,True)
        text(p,(149,y+13,212,61),title,24,INK,True)
        text(p,(360,y+13,190,61),f'{7+i:02}:{11*i%60:02}',19,MUTED,False,'right')
        for j in range(48):
            h=28+((i+3)*j*17+j*j*13+i*9)%68
            box(p,(61+j*10.3,y+135-h/2,6,h),3,color(tone,85+(j*7+i*9)%166))
    text(p,(36,2986,548,87),'12  段已完整显示    ·    终点',23,BLUE,True,'center')
    p.end()
    return np.frombuffer(page.constBits(),dtype=np.uint8).reshape(3120,620,4)[:,:,2::-1].copy()


def physical_monitor(widget):
    g = widget.geometry()
    d = widget.devicePixelRatioF()
    if os.name=='nt' and W.QApplication.platformName()=='windows':
        from ctypes import wintypes as wt
        class Info(ctypes.Structure):
            _fields_=[('size',wt.DWORD),('rect',wt.RECT),('work',wt.RECT),('flags',wt.DWORD)]
        u=ctypes.windll.user32
        u.MonitorFromWindow.argtypes=[wt.HWND,wt.DWORD]
        u.MonitorFromWindow.restype=wt.HANDLE
        u.GetMonitorInfoW.argtypes=[wt.HANDLE,ctypes.POINTER(Info)]
        m=u.MonitorFromWindow(int(widget.winId()),2)
        info=Info()
        info.size=ctypes.sizeof(info)
        if u.GetMonitorInfoW(m,ctypes.byref(info)):
            v=info.rect
            return v.left,v.top,v.right-v.left,v.bottom-v.top
    return g.x(),g.y(),round(g.width()*d),round(g.height()*d)


class Selector(W.QWidget):
    """One transparent overlay per display; use physical pixels for MSS."""
    def __init__(self,screen,single,done,mode="down"):
        super().__init__(None,Qt.FramelessWindowHint|Qt.Tool|Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.anchor=None
        self.here=P(0,0)
        self.done=done
        self.single=single
        self.mode=mode
        self.setGeometry(screen.geometry())
        self.winId()
        self.windowHandle().setScreen(screen)
        self.setGeometry(screen.geometry())
        self.show()
        self.physical=physical_monitor(self)

    def closeEvent(self,e):
        self.done(None)
        e.accept()

    def choice(self):
        r=R(self.anchor,self.here).normalized().intersected(R(self.rect()))
        x,y,w,h=self.physical
        sx=w/self.width()
        sy=h/self.height()
        x1,x2=round(r.left()*sx),round(r.right()*sx)
        y1,y2=round(r.top()*sy),round(r.bottom()*sy)
        return r,(x+x1,y+y1,x2-x1,y2-y1)

    def mousePressEvent(self,e):
        if e.button()==Qt.RightButton:
            self.done(None)
        elif e.button()==Qt.LeftButton:
            self.here=self.anchor=point(e)
            self.update()

    def mouseMoveEvent(self,e):
        self.here=point(e)
        self.update()

    def mouseReleaseEvent(self,e):
        if e.button()!=Qt.LeftButton or self.anchor is None:
            return
        self.here=point(e)
        r,b=self.choice()
        if b[2]<(12 if self.single else 100) or b[3]<(12 if self.single else 200):
            self.anchor=None
            self.update()
            return
        rect=C.QRect(self.mapToGlobal(r.topLeft().toPoint()),r.size().toSize())
        self.done((b,rect))

    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Escape:
            self.done(None)

    def paintEvent(self,e):
        p=painter(self)
        p.fillRect(self.rect(),color('#13132e',87))
        if self.anchor is None:
            w=min(540,self.width()-20)
            x=(self.width()-w)/2
            glass(p,(x,38,w,82),22)
            direction={'down':'向下滚动','up':'向上滚动','both':'先向上，再向下'}[self.mode]
            icon(p,'camera' if self.single else self.mode,x+36,78,26,BLUE)
            title='拖动框选，松开后截图' if self.single else '框选正文，松开后'+direction
            text(p,(x+65,48,w-73,30),title,16,INK,True)
            hint='最小 12 × 12 像素     ·     Esc 取消' if self.single else '100 × 200 起    ·    F7 暂停    ·    F8 保存    ·    F9 换向    ·    Esc 取消'
            text(p,(x+65,79,w-68,27),hint,13,MUTED)
        else:
            r,b=self.choice()
            p.setCompositionMode(G.QPainter.CompositionMode_Source)
            p.fillRect(r,color('#ffffff',1))
            p.setCompositionMode(G.QPainter.CompositionMode_SourceOver)
            p.setPen(pen('#39afff',2.5))
            p.drawRect(r)
            for pt in (r.topLeft(),r.topRight(),r.bottomLeft(),r.bottomRight()):
                oval(p,pt.x(),pt.y(),5,5,'#ffffff')
                oval(p,pt.x(),pt.y(),3,3,BLUE)
            width=198
            tx=max(3,min(r.x(),self.width()-width-4))
            ty=r.top()-46 if r.top()>48 else r.top()+10
            box(p,(tx,ty,width,35),11,'#162d48')
            small=b[2]<(12 if self.single else 100) or b[3]<(12 if self.single else 200)
            text(p,(tx,ty,width,35),f'{b[2]} × {b[3]} px'+('   太小' if small else ''),14,'white',True,'center')
        p.end()


def hud_position(selection, areas):
    # Do not let even a translucent shadow cross the capture boundary.
    for w,h in ((200,254),(200,111)):
        for area in areas:
            a=area.adjusted(8,8,-8,-8)
            if w>a.width() or h>a.height():
                continue
            for x,y in ((a.right()-w,a.top()),(a.left(),a.top()),
                        (a.right()-w,a.bottom()-h),(a.left(),a.bottom()-h)):
                box_=C.QRect(x,y,w,h)
                if not box_.intersects(selection.adjusted(-14,-14,14,14)):
                    return box_
    return None


class Hud(W.QWidget):
    """A non-activating glass strip outside the capture rectangle."""
    def __init__(self,rect,owner):
        super().__init__(None,Qt.FramelessWindowHint|Qt.Tool|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.owner=owner
        self.frame=None
        self.direction=1
        self.details='正在准备'
        self.hot=-1
        self.setGeometry(rect)
        self.blur=native_blur(self,21)
        self.show()

    def feed(self,data):
        w,h,n,arr,self.direction=data
        self.details=f'{w} × {h} px'
        self.frame=rgb_image(arr) if arr is not None else None
        self.update()

    def hit(self,q):
        if self.height()-59 <= q.y() < self.height()-8:
            for i in range(3):
                if 9+i*62<=q.x()<=66+i*62:
                    return i
        return -1

    def mouseMoveEvent(self,e):
        self.hot=self.hit(point(e))
        self.setCursor(Qt.PointingHandCursor if self.hot>=0 else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self,e):
        self.hot=-1
        self.update()

    def mousePressEvent(self,e):
        i=self.hit(point(e))
        if e.button()==Qt.LeftButton and i>=0:
            self.owner.action(('pause','reverse','finish')[i])

    def paintEvent(self,e):
        p=painter(self)
        h=self.height()
        paused=self.owner.controls and self.owner.controls.pause.is_set()
        glass(p,(0,0,200,h),21,None,self.blur)
        icon(p,'down' if self.direction>0 else 'up',25,26,19,BLUE)
        label='正在保存…' if self.owner.saving else ('已暂停' if paused else self.details)
        text(p,(46,7,149,38),label,14,INK,True)
        if h>160:
            r=(11,48,178,136)
            box(p,r,12,color('#ffffff',130))
            if self.frame is not None:
                p.save()
                clip_round(p,r,12)
                ih=178*self.frame.height()/self.frame.width()
                p.drawImage(R(11,184-ih if self.direction>0 else 48,178,ih),self.frame)
                p.restore()
        names=('play' if paused else 'pause','reverse','stop')
        labels=('继续' if paused else '暂停','换向','完成')
        for i in range(3):
            x=9+i*62
            if i==self.hot or i==2:
                lens(p,(x,h-59,57,50),14,i==2)
            c=BLUE if i==2 else INK
            icon(p,names[i],x+28.5,h-43,17,c)
            text(p,(x,h-35,57,25),labels[i],12,c,True,'center')
        p.end()


class Viewer(W.QDialog):
    def __init__(self,image,parent):
        super().__init__(parent)
        self.setWindowTitle('长图预览  ·  GlassShot')
        self.setWindowIcon(parent.windowIcon())
        available=parent.screen().availableGeometry()
        self.resize(min(available.width()-42,image.width()+52), min(available.height()-90,820,image.height()+52))
        self.setStyleSheet('background:#eef6ff;')
        self.area=W.QScrollArea()
        self.area.setAlignment(Qt.AlignCenter)
        self.area.setFrameShape(W.QFrame.NoFrame)
        label=W.QLabel()
        pic=G.QPixmap.fromImage(image)
        label.setPixmap(pic)
        label.resize(pic.size())
        self.area.setWidget(label)
        layout=W.QVBoxLayout(self)
        layout.addWidget(self.area)


class SampleView(W.QWidget):
    """Follow the demo's actual viewport, including the return through old rows."""
    def __init__(self, owner, source):
        super().__init__(owner, Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.source=source
        self.page=rgb_image(source.page)
        self.at=float(source.y)
        self.setFixedSize(344,284)
        self.follow()
        self.blur=native_blur(self,22)
        self.show()

    def follow(self):
        parent=self.parentWidget()
        a=parent.screen().availableGeometry()
        x=parent.x()+(parent.width()-self.width())//2
        y=parent.y()+parent.height()+10
        if y+self.height()>a.bottom():
            y=parent.y()-self.height()-10
        self.move(max(a.left(),min(x,a.right()-self.width())),max(a.top(),y))
        if abs(self.at-self.source.y)>.05:
            self.at+=.45*(self.source.y-self.at)
            self.update()

    def paintEvent(self,e):
        p=painter(self)
        glass(p,(0,0,self.width(),self.height()),22,None,self.blur)
        p.save()
        clip_round(p,(11,12,310,260),12)
        p.drawImage(R(11,12,310,260),self.page,R(0,self.at,620,520))
        p.restore()
        box(p,(328,24,4,236),2,color('#224e84',40))
        box(p,(328,24+197*self.at/2600,4,39),2,BLUE)
        p.end()
