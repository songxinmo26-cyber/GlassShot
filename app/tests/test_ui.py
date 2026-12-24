"""UI regression checks. Uses Qt's offscreen plugin and synthetic frames only."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest
import time
import numpy as np

from glassshot import (Window, W, G, C, P, Qt, R, Controls,
                       DemoSource, capture)
from desktop import demo_page, hud_position, Selector, Hud


class Fast:
    def wait(self, delay=0):
        pass


class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.ui=Window(ephemeral=True)
        self.ui.show()
        self.app.processEvents()

    def tearDown(self):
        self.ui.close()
        self.ui.deleteLater()
        self.app.processEvents()

    def click(self,key):
        ui=self.ui
        xy=R(*ui.hitboxes[key]).center()
        for kind,buttons in ((C.QEvent.MouseButtonPress,Qt.LeftButton),
                             (C.QEvent.MouseButtonRelease,Qt.NoButton)):
            ev=G.QMouseEvent(kind,xy,Qt.LeftButton,buttons,Qt.NoModifier)
            self.app.sendEvent(ui,ev)
        self.app.processEvents()

    def test_settings_and_modes(self):
        ui=self.ui
        self.assertEqual(ui.speed,2)
        self.click('speed')
        self.assertTrue(ui.menu.isVisible())
        ui.menu.select(0)
        self.assertEqual(ui.speed,0)
        self.click('more')
        ui.menu.select(0)
        self.assertFalse(ui.copy_on)
        ui.menu.select(1)
        self.assertFalse(ui.show_hud)
        ui.menu.hide()
        self.app.processEvents()
        self.assertIsNone(ui.menu)
        actions=[]
        ui.select_area=lambda: actions.append(ui.mode)
        for key in ('camera','down','up','both'):
            self.click(key)
        self.assertEqual(actions,['camera','down','up','both'])

    def test_mode_keyboard_shortcuts(self):
        actions=[]
        ui=self.ui
        ui.select_area=lambda:actions.append(ui.mode)
        for key in [Qt.Key_Up,Qt.Key_Down,Qt.Key_B,Qt.Key_F6,Qt.Key_S]:
            self.app.sendEvent(ui,G.QKeyEvent(C.QEvent.KeyPress,key,Qt.NoModifier))
        self.assertEqual(actions,['up','down','both','both','camera'])

    def test_preview_and_demo_page(self):
        page=demo_page()
        result=capture(DemoSource(page,Fast()),Fast(),lambda *args:None)
        self.assertFalse(result.warning,result.note)
        np.testing.assert_array_equal(np.vstack(result.strip.parts),page)
        self.ui.complete(result)
        self.app.processEvents()
        self.assertEqual(self.ui.view,'result')
        self.assertIn('preview',self.ui.hitboxes)
        self.click('copy')
        self.assertEqual(self.app.clipboard().image().height(),3120)
        self.click('home')
        self.assertEqual(self.ui.view,'home')

    def test_hud_stays_outside(self):
        primary=C.QRect(0,0,1920,1040)
        secondary=C.QRect(-1280,0,1280,960)
        self.assertIsNone(hud_position(primary,[primary]))
        for r in [primary,secondary,C.QRect(-1200,50,1100,900),C.QRect(0,0,1500,1030)]:
            hud=hud_position(r,[primary,secondary])
            self.assertIsNotNone(hud)
            self.assertFalse(hud.intersects(r))
            self.assertTrue(primary.contains(hud) or secondary.contains(hud))

    def test_hud_draws(self):
        self.ui.controls=Controls()
        for height in [111,254]:
            hud=Hud(C.QRect(0,0,200,height),self.ui)
            hud.feed((620,3120,12,demo_page(),-1))
            self.assertFalse(hud.grab().isNull())
            self.ui.controls.toggle()
            self.assertFalse(hud.grab().isNull())
            hud.close()
        self.ui.controls=None

    def test_scaled_selection(self):
        s=Selector(self.app.primaryScreen(),False,lambda x:None)
        s.resize(800,600)
        s.anchor=P(650,510)
        s.here=P(120,90)
        for ratio in [1.,1.25,1.5,2.]:
            s.physical=(-1920,12,round(800*ratio),round(600*ratio))
            rect,(x,y,w,h)=s.choice()
            self.assertEqual((x,y),(-1920+round(120*ratio),12+round(90*ratio)))
            self.assertEqual((w,h),(round(650*ratio)-round(120*ratio),round(510*ratio)-round(90*ratio)))
            self.assertFalse(s.grab().isNull())
        s.close()

    def test_pause_and_finish(self):
        self.click('more')
        self.ui.menu.select(3)
        self.app.processEvents()
        self.click('pause')
        self.assertTrue(self.ui.controls.pause.is_set())
        self.click('reverse')
        self.assertFalse(self.ui.controls.pause.is_set())
        self.assertTrue(self.ui.controls.reverse.is_set())
        end=time.monotonic()+3
        while not self.ui.frame_stats[2] and time.monotonic()<end:
            self.app.processEvents()
            time.sleep(.01)
        self.assertTrue(self.ui.frame_stats[2])
        self.click('finish')
        end=time.monotonic()+2
        while self.ui.view=='demo' and time.monotonic()<end:
            self.app.processEvents()
            time.sleep(.01)
        self.assertEqual(self.ui.view,'result')
        self.assertTrue(self.ui.result.demo)
        self.assertFalse(self.ui.result.path)
