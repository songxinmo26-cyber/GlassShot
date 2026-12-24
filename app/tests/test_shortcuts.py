"""No desktop, system shortcuts, or live wheel input required."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import ctypes
from ctypes import wintypes as wt
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from glassshot import Window, W, G, C, Qt, Preferences
from preferences import number
from capture import WindowsSource, ChangedTarget
from shortcuts import (Binding, combo, DEFAULT_KEY, DEFAULT_COLD, MARKER,
                       ICON, write_link)


class Registry:
    def __init__(self):
        self.held={}
        self.busy=set()

    def register(self,slot,flags,code):
        chord=flags,code
        if chord in self.busy or chord in self.held.values():
            return False
        self.held[slot]=chord
        return True

    def unregister(self,slot):
        del self.held[slot]


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.keys=Registry()
        self.live=Binding(self.keys)
        self.live.apply(DEFAULT_KEY)
        self.first=self.live.index

    def test_keyboard_mapping(self):
        self.assertEqual(combo('Shift+Alt+Ctrl+F11'),('Ctrl+Alt+Shift+F11',7,122))
        self.assertEqual(combo('Alt+0'),('Alt+0',1,48))
        for bad in ('Alt+F4','Ctrl+F4','Shift+S','D','Ctrl+Ctrl+A','Alt+F12','Win+H','Alt+'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                combo(bad)

    def test_success_and_repeat(self):
        self.live.apply('Ctrl+Shift+D')
        self.assertNotEqual(self.first,self.live.index)
        self.live.apply('Shift+Ctrl+D')
        self.assertEqual(self.keys.held,{self.live.index:(6,68)})
        self.live.close()
        self.live.close()
        self.assertFalse(self.keys.held)

    def test_busy_keeps_old_registration(self):
        self.keys.busy.add((3,ord('G')))
        for name,cold in [(DEFAULT_COLD,''),('Alt+D',DEFAULT_COLD),('Alt+D','Alt+D')]:
            cb=Mock()
            with self.assertRaises(ValueError):
                self.live.apply(name,cold,cb)
            cb.assert_not_called()
            self.assertEqual(self.keys.held,{self.first:(3,83)})
            self.assertEqual(self.live.name,DEFAULT_KEY)

    def test_write_failure_preserves_running_key(self):
        cb=Mock(side_effect=OSError('denied'))
        with self.assertRaises(OSError):
            self.live.apply('Ctrl+Alt+D',DEFAULT_COLD,cb)
        cb.assert_called_once_with(DEFAULT_COLD)
        self.assertEqual(self.keys.held,{self.first:(3,83)})

    def test_only_touch_own_link(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'GlassShot.lnk'
            shell=Mock()
            link=shell.CreateShortcut.return_value
            link.Description='another application'
            path.write_bytes(b'untouched')
            for key in ('',DEFAULT_COLD):
                with self.assertRaises(OSError):
                    write_link(shell,path,key)
                self.assertEqual(path.read_bytes(),b'untouched')
            path.unlink()
            link.Save.side_effect=path.touch
            exe=Path(root)/'GlassShot.exe'
            exe.touch()
            with patch('shortcuts.launch_target',return_value=(exe,'',exe.parent,ICON)):
                write_link(shell,path,DEFAULT_COLD)
            self.assertEqual(link.Hotkey,'CTRL+ALT+G')
            self.assertEqual(link.TargetPath,str(exe))
            self.assertEqual(link.Description,MARKER)
            self.assertTrue(path.exists())
            write_link(shell,path,'')
            self.assertFalse(path.exists())

    def test_wheel_waits_until_keys_up(self):
        c=Mock()
        src=WindowsSource((10,10,350,400),c)
        src.user=Mock()
        src._check=Mock()
        with patch('capture.key_down',side_effect=[False,True]+[False]*5):
            src.scroll(-2)
        c.wait.assert_any_call(.025)
        src.user.mouse_event.assert_called_once_with(0x0800,0,0,240,0)
        self.assertEqual(src._check.call_count,2)

    def test_wheel_timeout_avoids_zoom(self):
        src=WindowsSource((10,10,350,400),Mock())
        src._check=Mock()
        src.user=Mock()
        with patch('capture.key_down',return_value=True),patch('capture.time.monotonic',side_effect=[1.,7.]):
            with self.assertRaises(ChangedTarget):
                src.scroll(2)
        src.user.mouse_event.assert_not_called()


class SettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.location=str(Path(self.temp.name)/'settings.ini')
        self.w=Window(True)
        self.w.settings=C.QSettings(self.location,C.QSettings.IniFormat)
        self.w.binding=Binding(Registry())
        self.w.binding.apply(self.w.combo)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.result=None
        self.w.view='home'
        self.w.saving=False
        self.w.close()
        self.w.settings=None
        self.w.deleteLater()
        self.app.processEvents()
        self.temp.cleanup()

    def dialog(self):
        d=Preferences(self.w)
        d.show()
        self.app.processEvents()
        self.assertTrue(d.editor.isVisible())
        self.assertEqual(d.editor.parent(),d)
        self.assertFalse(d.cold.isEnabled())
        d.editor.setFocus()
        return d

    def test_icon_resolutions(self):
        sizes={s.width() for s in G.QIcon(str(ICON)).availableSizes()}
        self.assertTrue({16,24,32,48,64,128,256}<=sizes)
        self.assertFalse(self.w.windowIcon().pixmap(16,16).isNull())

    def test_record_save_and_reload(self):
        d=self.dialog()
        self.app.sendEvent(d.editor,G.QKeyEvent(C.QEvent.KeyPress,number(Qt.Key_D),Qt.ControlModifier|Qt.ShiftModifier))
        self.assertEqual(d.editor.text(),'Ctrl+Shift+D')
        d.intent.setCurrentIndex(d.intent.findData('both'))
        d.create_link.setChecked(True)
        self.assertTrue(d.cold.isEnabled())
        d.cold.setCurrentText('Ctrl+Alt+T')
        d.stay.setChecked(False)
        with patch('glassshot.desktop_link') as link:
            d.commit()
            link.assert_called_once_with('Ctrl+Alt+T')
        self.assertFalse(d.isVisible())
        settings=C.QSettings(self.location,C.QSettings.IniFormat)
        self.assertEqual([str(settings.value('hotkey/'+k)) for k in ('global','desktop','action','tray')],
                         ['Ctrl+Shift+D','Ctrl+Alt+T','both','0'])
        self.assertEqual(self.w.combo,'Ctrl+Shift+D')
        self.assertFalse(self.w.stay)

    def test_cancel_or_conflict(self):
        d=self.dialog()
        self.app.sendEvent(d.editor,G.QKeyEvent(C.QEvent.KeyPress,number(Qt.Key_Z),Qt.NoModifier))
        self.assertEqual(d.editor.text(),DEFAULT_KEY)
        d.editor.setText('Ctrl+Alt+J')
        self.w.binding.backend.busy.add((3,ord('J')))
        d.commit()
        self.assertIn('占用',d.status.text())
        self.assertTrue(d.isVisible())
        d.defaults()
        self.assertEqual(d.editor.text(),DEFAULT_KEY)
        d.reject()
        self.assertEqual(self.w.combo,DEFAULT_KEY)
        self.assertFalse(self.w.settings.allKeys())

    def test_hotkey_action_while_hidden(self):
        actual=[]
        self.w.hide()
        self.w.select_area=lambda:actual.append(self.w.mode)
        for mode in ('last','up','last','both','camera','down','show'):
            self.w.intent=mode
            self.w.fire()
        self.assertEqual(actual,['down','up','up','both','camera','down'])
        self.assertTrue(self.w.isVisible())

    def test_windows_message_sent_twice_opens_one_selection(self):
        self.w.hide()
        self.w.select_area=Mock()
        self.w.intent='up'
        msg=wt.MSG()
        msg.message=0x0312
        msg.wParam=self.w.binding.index
        with patch('glassshot.os',SimpleNamespace(name='nt')):
            for i in range(2):
                self.assertEqual(self.w.nativeEvent(b'windows_generic_MSG',ctypes.addressof(msg)),(True,0))
            self.assertTrue(self.w.pending)
        self.app.processEvents()
        self.w.select_area.assert_called_once()
        self.assertFalse(self.w.pending)
        self.assertEqual(self.w.mode,'up')

    def test_missing_desktop_shortcut_can_be_recreated(self):
        self.w.cold=DEFAULT_COLD
        with patch('glassshot.desktop_path',return_value=Path(self.temp.name)/'missing.lnk'), \
             patch('glassshot.desktop_link') as update:
            self.w.configure(self.w.combo,'last',DEFAULT_COLD,True)
            update.assert_called_once_with(DEFAULT_COLD)

    def test_do_not_interrupt_current_capture_or_unsaved_result(self):
        self.w.select_area=Mock()
        for view in ('capturing','demo','selecting'):
            self.w.view=view
            self.w.fire()
        self.w.view='result'
        self.w.result=SimpleNamespace(strip=True,path=None,demo=False)
        self.w.fire()
        self.assertIn('尚未保存',self.w.note)
        self.w.select_area.assert_not_called()

    def test_tray_close_and_wake(self):
        self.w.tray=Mock()
        self.w.tray.isVisible.return_value=True
        self.w.close()
        self.assertFalse(self.w.isVisible())
        self.assertTrue(self.w.binding.index)
        self.w.tray.showMessage.assert_called_once()
        self.w.instance=Mock()
        self.w.instance.activated.return_value=True
        self.w.tick()
        self.assertTrue(self.w.isVisible())
        self.w.quit_app()
        self.assertEqual(self.w.binding.index,0)
        self.w.tray.hide.assert_called_once()

    def test_preferences_key(self):
        self.w.show_preferences=Mock()
        self.app.sendEvent(self.w,G.QKeyEvent(C.QEvent.KeyPress,number(Qt.Key_Comma),Qt.ControlModifier))
        self.w.show_preferences.assert_called_once()
