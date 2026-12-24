import ctypes
import tempfile
import threading
import unittest
from pathlib import Path
import numpy as np

from capture import (WindowsSource, ChangedTarget, Controls, Cancelled, Outcome, DemoSource, capture, auto_save)
from stitch import Strip


class Fast:
    def __init__(self):
        self.abort=False

    def wait(self, delay=0):
        if self.abort:
            raise Cancelled()


class Scripted:
    def __init__(self, frames, lag=0, stop_when_done=False):
        self.frames=frames
        self.step=self.previous=0
        self.moves=[]
        self.t=0
        self.lag=lag
        self.stop_when_done=stop_when_done

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def prepare(self):
        pass

    def grab(self):
        self.t+=1
        return self.frames[self.previous if self.t<=self.lag else self.step]

    def scroll(self, steps):
        self.moves.append(steps)
        self.t=0
        if self.stop_when_done and self.step==len(self.frames)-1:
            raise Cancelled()
        self.previous=self.step
        self.step=min(self.step+1,len(self.frames)-1)


def ignore(*args):
    pass


class CaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=np.random.default_rng(1).integers(0,256,(1400,450,3),dtype=np.uint8)

    def test_retry_late_render(self):
        src=Scripted([self.doc[:400],self.doc[87:487]],lag=15)
        result=capture(src,Fast(),ignore)
        self.assertFalse(result.warning)
        self.assertEqual(len(src.moves),2)
        np.testing.assert_array_equal(np.vstack(result.strip.parts),self.doc[:487])

    def test_unreliable_overlap_keeps_previous_pixels(self):
        src=Scripted([self.doc[:400],self.doc[87:487],self.doc[800:1200]])
        result=capture(src,Fast(),ignore)
        self.assertTrue(result.warning)
        self.assertEqual(len(src.moves),2)
        np.testing.assert_array_equal(np.vstack(result.strip.parts),self.doc[:487])

    def test_stop_mid_session(self):
        result=capture(Scripted([self.doc[:400],self.doc[44:444]],stop_when_done=True),Fast(),ignore)
        self.assertIn('手动结束',result.note)
        self.assertEqual(result.strip.height,444)

    def test_stop_while_paused(self):
        ctrl=Controls()
        ctrl.toggle()
        self.assertTrue(ctrl.pause.is_set())
        end=threading.Timer(.02,ctrl.stop.set)
        end.start()
        try:
            with self.assertRaises(Cancelled):
                ctrl.wait()
        finally:
            end.join()

    def test_adaptive_steps(self):
        src=Scripted([self.doc[t:t+400] for t in (0,36,108,216,340)])
        out=capture(src,Fast(),ignore,speed=1)
        self.assertEqual(out.strip.height,740)
        self.assertEqual(src.moves[:3],[1,2,3])

    def test_single_no_scroll(self):
        src=Scripted([self.doc[:400]])
        out=capture(src,Fast(),ignore,single=True)
        self.assertEqual(src.moves,[])
        self.assertEqual(out.strip.count,1)

    def test_first_screen_only(self):
        out=capture(Scripted([self.doc[:400]]),Fast(),ignore)
        self.assertTrue(out.warning)
        self.assertEqual(out.strip.height,400)

    def test_save_and_failure(self):
        with tempfile.TemporaryDirectory() as td:
            target=Path(td)
            result=Outcome(Strip(self.doc[:400]))
            auto_save(result,target)
            self.assertTrue(result.path.is_file())
            fail=Outcome(result.strip)
            auto_save(fail,result.path)
            self.assertIsNone(fail.path)
            self.assertTrue(fail.warning)
            self.assertEqual(fail.strip.height,400)
            self.assertEqual(len(list(target.iterdir())),1)

    def test_no_writes_in_demo(self):
        ctrl=Fast()
        out=capture(DemoSource(self.doc,ctrl),ctrl,ignore)
        with tempfile.TemporaryDirectory() as td:
            auto_save(out,td)
            self.assertFalse(list(Path(td).iterdir()))
            np.testing.assert_array_equal(np.vstack(out.strip.parts),self.doc)


class BackendTests(unittest.TestCase):
    class Point(ctypes.Structure):
        _fields_=[('x',ctypes.c_long),('y',ctypes.c_long)]

    class User:
        def __init__(self):
            self.root=33
            self.params=[]

        def WindowFromPoint(self, pos):
            return self.root

        def GetAncestor(self, hwnd, flag):
            return hwnd

        def GetCursorPos(self, ptr):
            point=ctypes.cast(ptr,ctypes.POINTER(BackendTests.Point)).contents
            point.x,point.y=500,300
            return True

        def mouse_event(self,*args):
            self.params.append(args)

    def make(self):
        source=WindowsSource((200,100,600,400),Controls())
        source.target=33
        source.center=(500,300)
        source.point=self.Point
        source.user=self.User()
        return source

    def test_signed_wheel_delta(self):
        source=self.make()
        source.scroll(2)
        self.assertEqual(len(source.user.params),1)
        param=source.user.params[0]
        self.assertEqual(param[0],0x800)
        self.assertEqual(ctypes.c_int32(param[3]).value,-240)

    def test_changed_window_blocks_scroll(self):
        source=self.make()
        source.user.root=44
        with self.assertRaises(ChangedTarget):
            source.scroll(1)
        self.assertEqual(source.user.params,[])

    def test_bgra_conversion(self):
        class Monitor:
            def grab(self,region):
                return np.array([[[5,19,231,255]]],dtype=np.uint8)
        source=self.make()
        source.monitor=Monitor()
        source.region={}
        picture=source.grab()
        self.assertEqual(picture.tolist(),[[[231,19,5]]])
        self.assertTrue(Strip(picture).parts[0].flags.owndata)
