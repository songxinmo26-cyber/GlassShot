"""Resolution-independent artwork used by the main window, HUD and demo."""
from __future__ import annotations
import ctypes
import math
import os

try:
    from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
except ImportError:
    from PySide2 import QtCore as C, QtGui as G, QtWidgets as W

Qt, R, P = C.Qt, C.QRectF, C.QPointF
INK, MUTED, BLUE = '#112336', '#435568', '#006ed6'
FAMILY = 'Microsoft YaHei UI' if os.name == 'nt' else 'Noto Sans CJK SC'


def color(c, a=255):
    v=G.QColor(c)
    if a!=255:
        v.setAlpha(int(max(0,min(255,a))))
    return v


def shade(c):
    return G.QBrush(c if not isinstance(c,str) else color(c))


def gradient(x,y,x2,y2,*stops):
    g=G.QLinearGradient(x,y,x2,y2)
    for i,c in enumerate(stops):
        g.setColorAt(i/(len(stops)-1),color(c) if isinstance(c,str) else c)
    return g


def pen(c,w=1):
    return G.QPen(color(c) if isinstance(c,str) else c,w,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin)


def box(p,r,rad,fill,stroke=None,sw=1):
    p.setPen(Qt.NoPen if stroke is None else pen(stroke,sw))
    p.setBrush(shade(fill) if fill else Qt.NoBrush)
    p.drawRoundedRect(R(*r),rad,rad)


def oval(p,x,y,rx,ry,fill):
    p.setPen(Qt.NoPen)
    p.setBrush(shade(fill))
    p.drawEllipse(P(x,y),rx,ry)


def line(p,a,b,c,w=1):
    p.setPen(pen(c,w))
    p.drawLine(P(*a),P(*b))


def path(p,pts,fill=None,edge=None,width=1,closed=False):
    q=G.QPainterPath(P(*pts[0]))
    for v in pts[1:]:
        if len(v)==2:
            q.lineTo(*v)
        elif len(v)==4:
            q.quadTo(*v)
        else:
            q.cubicTo(*v)
    if closed:
        q.closeSubpath()
    p.setPen(pen(edge,width) if edge else Qt.NoPen)
    p.setBrush(shade(fill) if fill else Qt.NoBrush)
    p.drawPath(q)


def shadow(p,r,rad,c='#352077',power=32,blur=12,dy=4):
    x,y,w,h=r
    for i in range(blur,0,-2):
        pad=i*.75
        box(p,(x-pad,y+dy-pad,w+2*pad,h+2*pad),rad+pad,
            color(c, max(1,round(power*3/blur*(1-i/(blur+1))**.65))))


def font(size,bold=False):
    f=G.QFont(FAMILY)
    f.setPixelSize(round(size))
    f.setBold(bold)
    f.setHintingPreference(G.QFont.PreferNoHinting)
    return f


def text(p,r,s,size=14,c=INK,bold=False,align='left',wrap=False):
    p.setPen(color(c) if isinstance(c,str) else c)
    p.setFont(font(size,bold))
    flags={'left':Qt.AlignLeft,'center':Qt.AlignHCenter,'right':Qt.AlignRight}[align] | Qt.AlignVCenter
    if wrap:
        flags=int(getattr(flags,'value',flags)) | int(getattr(Qt.TextWordWrap,'value',Qt.TextWordWrap))
    p.drawText(R(*r),flags,str(s))


def clip_round(p,r,rad):
    mask=G.QPainterPath()
    mask.addRoundedRect(R(*r),rad,rad)
    p.setClipPath(mask,Qt.IntersectClip)


def icon(p,name,x,y,s=20,c=INK,stroke=1.9):
    """Hand-drawn 24-unit line symbols, including all window controls."""
    p.save()
    p.translate(x-s/2,y-s/2)
    p.scale(s/24,s/24)
    def tr(*ps):
        path(p,ps,edge=c,width=stroke)
    def ring(cx,cy,r):
        p.setPen(pen(c,stroke))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(P(cx,cy),r,r)
    if name in ('down','up','both'):
        if name=='up':
            p.translate(24,24)
            p.rotate(180)
        if name=='both':
            tr((8,3),(8,20))
            tr((3.8,7.6),(8,3),(12.2,7.6))
            tr((16,4),(16,21))
            tr((11.8,16.4),(16,21),(20.2,16.4))
        else:
            tr((12,2.6),(12,17))
            tr((5.7,10.9),(12,17.2),(18.3,10.9))
            tr((4.7,21),(19.3,21))
    elif name=='camera':
        tr((4.2,6.9),(7.4,6.9),(9,4),(15,4),(16.6,6.9),(19.8,6.9),
           (22,6.9,22,9.1),(22,17.8),(22,20,19.8,20),(4.2,20),
           (2,20,2,17.8),(2,9.1),(2,6.9,4.2,6.9))
        ring(12,13.1,4)
    elif name=='speed':
        path(p,[(3.2,18),(0,10.8,5.6,4.6,12,4.6),(18.4,4.6,24,10.8,20.8,18),
                (3.2,18)],edge=c,width=stroke)
        tr((12,14.4),(16.3,9.5))
        oval(p,12,14.35,1.55,1.55,c)
        for angle in (-90,-133,-176,0):
            a=math.radians(angle)
            tr((12+7.1*math.cos(a),14+7.1*math.sin(a)),(12+6*math.cos(a),14+6*math.sin(a)))
    elif name=='keyboard':
        box(p,(1.5,4.7,21,14.6),3,None,c,stroke)
        for i in range(5):
            for j in range(2):
                oval(p,5.4+3.3*i,9+j*3,.85,.85,c)
        tr((8,15.6),(16,15.6))
    elif name=='more':
        for xx in (5,12,19):
            oval(p,xx,12,1.65,1.65,c)
    elif name=='chevron':
        tr((6,9),(12,15),(18,9))
    elif name=='reverse':
        tr((4,8),(20,8),(16,4))
        tr((20,16),(4,16),(8,20))
    elif name=='eye':
        path(p,[(1.6,12),(6,-.6,18,-.6,22.4,12),(18,24.6,6,24.6,1.6,12)],edge=c,width=stroke)
        ring(12,12,3.5)
    elif name=='screen':
        box(p,(2,4,20,14),2.5,None,c,stroke)
        tr((8,21),(16,21))
        tr((12,18),(12,21))
    elif name in ('scan','app','shot'):
        for k in range(4):
            tr((3,8),(3,5),(3,3,5,3),(8,3))
            p.translate(24,0)
            p.rotate(90)
        if name=='app':
            oval(p,9,11,1.15,1.65,c)
            oval(p,15,11,1.15,1.65,c)
            tr((9.5,15),(12,17.2,14.5,15))
        elif name=='shot':
            ring(12,12,3.4)
        else:
            tr((5,12),(19,12))
    elif name=='long':
        box(p,(4.5,2.3,15,19.4),3.5,None,c,stroke)
        tr((9.4,9.2),(12,6.7),(14.6,9.2))
        tr((9.4,14.8),(12,17.3),(14.6,14.8))
    elif name=='folder':
        tr((2.3,8.6),(2.3,6),(2.3,4,4.5,4),(9.3,4),(11.8,6.6),(19.5,6.6),
           (21.6,6.6,21.6,8.7),(21.6,17.5),(21.6,20,19,20),(5,20),(2.3,20,2.3,17.4),(2.3,8.6))
        tr((2.8,10),(21,10))
    elif name=='copy':
        box(p,(8,8,13,13),2.7,None,c,stroke)
        tr((15.8,5),(15.8,3,13.7,3),(5.6,3),(3,3,3,5.6),(3,14),(3,16,5,16))
    elif name=='settings':
        ring(12,12,3.4)
        for k in range(6):
            tr((7.35,5.3),(8.65,4.45),(9.45,2.05),(14.55,2.05),(15.35,4.45),(16.65,5.3))
            p.translate(12,12)
            p.rotate(60)
            p.translate(-12,-12)
    elif name=='min':
        tr((5,12),(19,12))
    elif name=='close':
        tr((5.5,5.5),(18.5,18.5))
        tr((5.5,18.5),(18.5,5.5))
    elif name=='next':
        tr((9,6),(15,12),(9,18))
    elif name=='back':
        tr((14,5),(7,12),(14,19))
    elif name=='play':
        path(p,[(6,5),(6,2.9,8.2,4.2),(19,11),(20.6,12,19,13),(8.2,19.8),(6,21.1,6,19)],c,closed=True)
    elif name=='pause':
        for a in (5.3,14.1):
            box(p,(a,4,4.6,16),1.5,c)
    elif name=='stop':
        box(p,(4,4,16,16),4,c)
    elif name=='check':
        tr((4.6,12),(9.6,17.2),(19.6,6.9))
    elif name=='save':
        tr((12,3),(12,15))
        tr((7.2,10.5),(12,15.2),(16.8,10.5))
        tr((3.5,15),(3.5,18),(3.5,20.5,6,20.5),(18,20.5),(20.5,20.5,20.5,18),(20.5,15))
    elif name=='warn':
        ring(12,12,9.6)
        tr((12,7),(12,13))
        oval(p,12,16.8,1,1,c)
    elif name=='retry':
        tr((3,5),(3,10),(8,10))
        tr((3.5,10),(6,-1,21,1.6,21,12),(21,22,7,24,3.9,15.9))
    elif name=='zoom':
        ring(10,10,7.3)
        tr((15.7,15.7),(21,21))
        tr((7,10),(13,10))
        tr((10,7),(10,13))
    p.restore()


def native_blur(widget, radius):
    """Confine the OS backdrop to the visible capsule. No desktop image reads."""
    if os.name != 'nt' or W.QApplication.platformName()!='windows':
        return False
    # On unsupported Windows builds, keep the stronger optical tint.
    try:
        class Accent(ctypes.Structure):
            _fields_=[('state',ctypes.c_int),('flags',ctypes.c_int),
                      ('tint',ctypes.c_uint32),('animation',ctypes.c_int)]
        class Attr(ctypes.Structure):
            _fields_=[('id',ctypes.c_int),('ptr',ctypes.c_void_p),('size',ctypes.c_size_t)]
        shape=G.QPainterPath()
        shape.addRoundedRect(R(widget.rect()),radius,radius)
        widget.setMask(G.QRegion(shape.toFillPolygon().toPolygon()))
        api=ctypes.windll.user32.SetWindowCompositionAttribute
        api.argtypes=[ctypes.c_void_p,ctypes.POINTER(Attr)]
        api.restype=ctypes.c_int
        policy=Accent(3,0,0,0)
        attr=Attr(19,ctypes.addressof(policy),ctypes.sizeof(policy))
        return bool(api(int(widget.winId()),ctypes.byref(attr)))
    except (OSError,AttributeError,TypeError,RuntimeError):
        return False


def glow(p,x,y,rx,ry,c):
    p.save()
    p.translate(x,y)
    p.scale(rx,ry)
    g=G.QRadialGradient(0.,0.,1.)
    g.setColorAt(0,c)
    g.setColorAt(1,color(c.name(),0))
    oval(p,0,0,1,1,g)
    p.restore()


def rim(p,r,rad,brush,sw):
    p.setBrush(Qt.NoBrush)
    p.setPen(G.QPen(G.QBrush(brush),sw))
    p.drawRoundedRect(R(*r),rad,rad)


def glass(p,r,rad,light=None,blur=False):
    """Layered translucent glass: cool body, edge shading, two opposed glints."""
    x,y,w,h=r
    p.save()
    clip_round(p,r,rad)
    a=145 if blur else 198
    base=gradient(x,y,x+h*.11,y+h,color('#ffffff',a+35),color('#f9fdff',a),
                  color('#e8f5ff',a-8),color('#f7fbff',a+6))
    box(p,r,rad,base)
    glow(p,x+w*.19,y-1,w*.39,h*.69,color('#ffffff',96))
    glow(p,x+w*.83,y+h,w*.26,h*.49,color('#ffffff',89))
    if light is not None:
        glow(p,light.x(),light.y(),117,73,color('#ffffff',78))
    for i in range(7):
        pad=1.1+i*.68
        rim(p,(x+pad,y+pad,w-2*pad,h-2*pad),rad-pad,
            gradient(x,y,x+2,y+h,color('#6782aa',max(0,25-i*4)),color('#527290',2),
                     color('#3b6689',max(0,39-i*6))),1.05)
    rim(p,(x+.7,y+.7,w-1.4,h-1.4),rad-.7,gradient(x,y,x+w,y+h,
        color('white',255),color('white',129),color('white',232),color('white',150),color('white',251)),1.45)
    rim(p,(x+2,y+2,w-4,h-4),rad-2,gradient(x,y,x,y+h,
        color('#ffffff',180),color('#ffffff',4),color('#ffffff',92)),1.2)
    glow(p,x+rad*1.9,y+2,rad*3.,3.0,color('white',224))
    glow(p,x+w-rad*1.9,y+h-1.7,rad*3.1,2.7,color('white',178))
    p.restore()


def lens(p,r,rad,blue=False):
    x,y,w,h=r
    shadow(p,r,rad,'#2c507c',22,6,2)
    fill=gradient(x,y,x+6,y+h,color('#ffffff',242),
                  color('#e6f7ff' if blue else 'white',144),color('#ffffff',214))
    box(p,r,rad,fill)
    rim(p,r,rad,gradient(x,y,x+6,y+h,'#ffffff',color('white',126),'#ffffff'),1.2)
    glow(p,x+w*.4,y+2,w*.4,3.,color('white',215))


def logo(p,x,y,s):
    from shortcuts import ICON
    pixmap=G.QPixmap(str(ICON))
    if not pixmap.isNull():
        p.drawPixmap(R(x,y,s,s),pixmap,R(pixmap.rect()))
        return
    box(p,(x,y,s,s),s*.28,gradient(x,y,x+.65*s,y+s,'#50deff','#087eec','#2956cf'))
    icon(p,'both',x+s/2,y+s/2,s*.69,'#ffffff',2.5)
