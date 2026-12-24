"""Keyboard preferences. Normal Qt controls support keyboard-only operation."""
from __future__ import annotations
from art import C,G,W,Qt,BLUE,box,line,glass,native_blur
from shortcuts import DEFAULT_KEY,DEFAULT_COLD,COLD_KEYS,ACTIONS,combo


def number(flag):
    return int(getattr(flag,'value',flag))


class Choice(W.QComboBox):
    def paintEvent(self,e):
        super().paintEvent(e)
        p=G.QPainter(self)
        p.setRenderHint(G.QPainter.Antialiasing)
        x,y=self.width()-18,self.height()/2
        c='#325572' if self.isEnabled() else '#9cacc1'
        line(p,(x-4,y-2),(x,y+2),c,1.8)
        line(p,(x,y+2),(x+4,y-2),c,1.8)
        p.end()


class Check(W.QCheckBox):
    def paintEvent(self,e):
        super().paintEvent(e)
        p=G.QPainter(self)
        p.setRenderHint(G.QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(.52)
        y=(self.height()-18)/2
        on=self.isChecked()
        box(p,(1,y+1,16,16),4.3,'#0878e5' if on else 'white',
            BLUE if on or self.hasFocus() or self.underMouse() else '#92abc2',1.3)
        if on:
            line(p,(5,y+9),(8,y+12),'white',1.9)
            line(p,(8,y+12),(13,y+6),'white',1.9)
        p.end()


class Recorder(W.QLineEdit):
    def __init__(self,prefs):
        super().__init__(prefs.owner.combo,prefs)
        self.prefs=prefs
        self.setReadOnly(True)
        self.setAlignment(Qt.AlignCenter)
        self.setContextMenuPolicy(Qt.NoContextMenu)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName('运行中快捷键，按组合键更改')
        self.setFixedSize(187,41)

    def focusInEvent(self,e):
        super().focusInEvent(e)
        self.selectAll()
        self.prefs.hint('现在按一个组合键，例如 Ctrl + Shift + A。')

    def mousePressEvent(self,e):
        super().mousePressEvent(e)
        self.selectAll()

    def keyPressEvent(self,e):
        key=e.key()
        if key in (Qt.Key_Tab,Qt.Key_Backtab,Qt.Key_Escape,Qt.Key_Return,Qt.Key_Enter):
            return super().keyPressEvent(e)
        if e.isAutoRepeat() or key in (Qt.Key_Control,Qt.Key_Alt,Qt.Key_Shift,Qt.Key_Meta):
            return
        mods=number(e.modifiers())
        parts=[s for flag,s in ((Qt.ControlModifier,'Ctrl'),(Qt.AltModifier,'Alt'),
                     (Qt.ShiftModifier,'Shift')) if mods & number(flag)]
        if 65<=key<=90 or 48<=key<=57:
            base=chr(key)
        elif number(Qt.Key_F1)<=key<=number(Qt.Key_F11):
            base='F'+str(1+key-number(Qt.Key_F1))
        else:
            base=''
        try:
            if mods & (number(Qt.MetaModifier)|number(Qt.KeypadModifier)):
                raise ValueError('不支持 Windows 键或小键盘，请换一个组合。')
            name,_,_=combo('+'.join(parts+[base]))
            self.setText(name)
            self.prefs.hint('点击保存后生效。若新键冲突，原快捷键会保留。')
        except ValueError as error:
            self.prefs.hint(str(error),True)


class Preferences(W.QDialog):
    def __init__(self,owner):
        super().__init__(owner,Qt.Dialog|Qt.WindowStaysOnTopHint|Qt.FramelessWindowHint)
        self.owner=owner
        self.setWindowTitle('GlassShot · 快捷键设置')
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(488,481)
        self.drag=None
        self.setStyleSheet("""
        QLabel,QCheckBox {color:#172c40; background:transparent; font-size:14px;}
        QPushButton {border:1px solid rgba(255,255,255,195); border-radius:12px;
                     color:#263c54; background:rgba(255,255,255,183); font-size:14px;}
        QPushButton:hover {background:#ffffff;}
        QPushButton:pressed {background:#d6e8fa;}
        QPushButton:focus {border:1px solid #4096ef;}
        QPushButton#save {background:#0878e5; color:white; font-weight:bold; border:none;}
        QPushButton#save:hover {background:#0067d1;}
        QLineEdit,QComboBox {border:1px solid rgba(128,160,184,80); border-radius:11px;
           background:rgba(255,255,255,190); color:#122e47; font-size:14px; padding:0 9px;}
        QComboBox:disabled {color:#627486; background:rgba(235,240,249,148);}
        QLineEdit {font-size:16px; color:#075bbb; font-weight:bold; selection-background-color:#1679dc;}
        QLineEdit:focus,QComboBox:focus {border:2px solid #2484ed;}
        QComboBox QAbstractItemView {color:#16304b; background:white; selection-background-color:#cdeaff; selection-color:#132f4b;}
        QCheckBox {spacing:9px;}
        QCheckBox::indicator {width:18px; height:18px; background:transparent; border:none;}
        QComboBox::drop-down {border:none; width:34px; background:transparent;}
        QComboBox::down-arrow {image:none; width:0; height:0;}
        """)
        def label(msg,x,y,w,h,style=''):
            v=W.QLabel(msg,self)
            v.setGeometry(x,y,w,h)
            if style:
                v.setStyleSheet(style)
            return v
        def button(msg,x,y,width,fn):
            b=W.QPushButton(msg,self)
            b.setGeometry(x,y,width,41)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            return b
        pic=label('',24,20,46,46)
        pic.setScaledContents(True)
        pic.setPixmap(owner.windowIcon().pixmap(128,128))
        label('快捷键设置',83,15,265,32,'font-size:20px;font-weight:bold;color:#132b44;')
        label('GlassShot   /   流光长截图',84,45,270,23,'font-size:12px;color:#46637e;')
        button('×',423,20,41,self.reject).setStyleSheet('font-size:23px;color:#375372;')
        def panel(y,h):
            b=W.QFrame(self)
            b.setGeometry(18,y,452,h)
            b.setStyleSheet('QFrame {background:rgba(255,255,255,146);border:1px solid rgba(255,255,255,200);border-radius:18px;}')
        quiet='font-size:12px;color:#435c74;'
        panel(85,143)
        label('全局快捷键',36,99,180,26,'font-size:15px;font-weight:bold;')
        label('点击右侧，按下新的组合键',36,125,223,22,quiet)
        self.editor=Recorder(self)
        self.editor.move(264,103)
        label('按下后',36,163,112,50)
        self.intent=Choice(self)
        self.intent.setAccessibleName('按下全局快捷键后的操作')
        self.intent.setGeometry(203,168,248,40)
        for mode,desc in ACTIONS:
            self.intent.addItem(desc,mode)
        self.intent.setCurrentIndex(max(0,self.intent.findData(owner.intent)))
        panel(240,128)
        self.create_link=Check('创建带启动键的桌面图标',self)
        self.create_link.setGeometry(36,252,244,37)
        self.cold=Choice(self)
        self.cold.setAccessibleName('桌面启动快捷键')
        self.cold.setGeometry(288,252,163,38)
        self.cold.addItems(COLD_KEYS)
        self.cold.setCurrentText(owner.cold or DEFAULT_COLD)
        self.create_link.setChecked(bool(owner.cold))
        self.cold.setEnabled(self.create_link.isChecked())
        self.create_link.toggled.connect(self.cold.setEnabled)
        self.caption=label('',36,295,425,26,quiet)
        self.create_link.toggled.connect(self.describe)
        self.describe(self.create_link.isChecked())
        self.stay=Check('关闭工具栏时保留在系统托盘',self)
        self.stay.setGeometry(36,324,397,34)
        self.stay.setChecked(owner.stay)
        self.stay.setEnabled(owner.tray is not None or owner.ephemeral)
        self.status=label('',25,371,443,47,quiet)
        self.status.setWordWrap(True)
        button('恢复默认键',22,420,119,self.defaults)
        button('取消',247,420,92,self.reject)
        save=button('保存',349,420,116,self.commit)
        save.setObjectName('save')
        save.setDefault(True)
        self.hint(owner.key_error or '全局快捷键在应用运行时有效，收进托盘后也能用。',bool(owner.key_error))
        self.blur=native_blur(self,25)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus()

    def describe(self,checked):
        if self.owner.cold and not checked:
            self.caption.setText('保存后移除本应用创建的桌面快捷方式。')
        else:
            self.caption.setText('完全退出后也能启动应用。已运行时会呼出工具栏。')

    def hint(self,message,warning=False):
        self.status.setStyleSheet('font-size:13px;color:'+('#a93b29;' if warning else '#355e83;'))
        self.status.setText(message)

    def defaults(self):
        self.editor.setText(DEFAULT_KEY)
        self.intent.setCurrentIndex(0)
        self.cold.setCurrentText(DEFAULT_COLD)
        self.hint('已还原预设按键，点击保存生效。')

    def commit(self):
        try:
            self.owner.configure(self.editor.text(),self.intent.currentData(),
                                 self.cold.currentText() if self.create_link.isChecked() else '',
                                 self.stay.isChecked())
        except (ValueError,OSError) as exc:
            self.hint(str(exc),True)
            return
        except Exception:
            self.hint('桌面图标创建失败，请检查桌面写入权限和 Windows 脚本组件。',True)
            return
        self.accept()

    def showEvent(self,e):
        super().showEvent(e)
        parent=self.owner
        area=parent.screen().availableGeometry()
        visible=parent.isVisible() and not parent.isMinimized()
        center=parent.frameGeometry().center() if visible else area.center()
        x=max(area.left(),min(area.right()-self.width()+1,center.x()-244))
        y=center.y()-self.height()//2
        if visible:
            if parent.y()+parent.height()+14+self.height()<=area.bottom()+1:
                y=parent.y()+parent.height()+14
            elif parent.y()-14-self.height()>=area.top():
                y=parent.y()-14-self.height()
        y=max(area.top(),min(area.bottom()-self.height()+1,y))
        self.move(x,y)

    def paintEvent(self,e):
        p=G.QPainter(self)
        p.setRenderHint(G.QPainter.Antialiasing)
        glass(p,(0,0,self.width(),self.height()),25,None,getattr(self,'blur',False))
        p.end()

    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton and e.pos().y()<78:
            self.drag=self.owner.global_position(e)-self.pos()

    def mouseMoveEvent(self,e):
        if self.drag is not None:
            self.move(self.owner.global_position(e)-self.drag)

    def mouseReleaseEvent(self,e):
        self.drag=None
