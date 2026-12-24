import unittest
from threading import Event
import numpy as np
from capture import DemoSource, capture
from test_capture import Fast
from test_stitch import noise, lines
from stitch import Page, gray


class Directions(unittest.TestCase):
    def test_all_speeds_read_in_order(self):
        src=lines(4171,447,np.random.default_rng(12),.24,26)
        for speed in range(3):
            for mode in ['down','up','both']:
                with self.subTest(mode=mode,speed=speed):
                    ctl=Fast()
                    trial=DemoSource(src,ctl,mode)
                    result=capture(trial,ctl,lambda *args:None,speed,mode=mode)
                    self.assertFalse(result.warning,result.note)
                    np.testing.assert_array_equal(np.vstack(result.strip.parts),src)

    def test_bounce_fixed_bars(self):
        top,bot,body=noise(9,40,504),noise(8,47,504),noise(7,1243,504)
        at=lambda y: np.vstack([top,body[y:y+400],bot])
        start=previous=left=right=480
        page=Page(at(start))
        for y in (380,178,35,0,157,389,613,746,506,334,578,823,843,792):
            im=at(y)
            g=gray(im)
            direction=1 if y>previous else -1
            hit=page.match(g,direction)
            self.assertTrue(hit.ok)
            page.accept(im,g,hit,direction)
            previous=y
            left=min(left,y)
            right=max(right,y)
            expect=np.vstack([top,body[left:right+400],bot])
            np.testing.assert_array_equal(np.vstack(page.strip.parts),expect)
            self.assertEqual(page.strip.height,487+right-left)

    def test_keyboard_turn(self):
        src=noise(12,3210,320)
        ctl=Fast()
        ctl.reverse=Event()
        dirs=[]
        def progress(kind,value):
            dirs.append(value[-1])
            if len(dirs)==4:
                ctl.reverse.set()
        result=capture(DemoSource(src,ctl,'both'),ctl,progress,mode='down')
        self.assertEqual(set(dirs),{-1,1})
        np.testing.assert_array_equal(np.vstack(result.strip.parts),src[:result.strip.height])

    def test_both_starting_at_top(self):
        src=noise(123,1206,316)
        ctl=Fast()
        result=capture(DemoSource(src,ctl,'down'),ctl,lambda *_:None,mode='both')
        np.testing.assert_array_equal(np.vstack(result.strip.parts),src)

    def test_faster_profile(self):
        src=noise(787,4318,314)
        times=[]
        class Clock(Fast):
            elapsed=0
            def wait(self,delay=0):
                self.elapsed+=delay
        for speed in (0,1,2):
            ctl=Clock()
            result=capture(DemoSource(src,ctl,'up'),ctl,lambda *_:None,speed,mode='up')
            np.testing.assert_array_equal(np.vstack(result.strip.parts),src)
            times.append(ctl.elapsed)
        self.assertGreater(times[0],times[1])
        self.assertGreater(times[1],times[2])


class SmoothScroll(unittest.TestCase):
    """Virtual clock. Each wheel event takes 150 ms after a two-frame delay."""
    def test_deferred_inertia(self):
        src=lines(4420,480,np.random.default_rng(62),.21,23)
        class Clock(Fast):
            elapsed=0.
            def wait(self,delay=0):
                self.elapsed+=delay
        class Browser(DemoSource):
            def __init__(self,page,ctl,mode):
                super().__init__(page,ctl,mode)
                self.target=self.origin=self.y
                self.started=-1
            def scroll(self,steps):
                self.origin=self.y
                self.started=self.controls.elapsed
                self.target=min(len(src)-self.view,max(0,self.y+94*steps))
            def grab(self):
                u=min(1,max(0,(self.controls.elapsed-self.started-.032)/.15))
                self.y=round(self.origin+(self.target-self.origin)*(1-(1-u)**2))
                return self.page[self.y:self.y+self.view].copy()
        for mode in ('up','down','both'):
            clock=Clock()
            browser=Browser(src,clock,mode)
            result=capture(browser,clock,lambda *_:None,2,mode=mode)
            self.assertFalse(result.warning)
            np.testing.assert_array_equal(np.vstack(result.strip.parts),src)
