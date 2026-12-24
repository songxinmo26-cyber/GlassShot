"""Run via python -m unittest discover -s tests from the project folder."""
import struct
import tempfile
import time
import unittest
import zlib
from pathlib import Path

import numpy as np
from stitch import gray, register, Strip


def rep(v):
    return np.repeat(v[:,:,None], 3, axis=2).astype(np.uint8)


def noise(seed, h, w):
    return np.random.default_rng(seed).integers(0,256,(h,w,3),dtype=np.uint8)


def lines(h,w,rng,density=.18,pitch=25):
    a = np.full((h,w),248,np.uint8)
    for i in range(4,h-14,pitch):
        for j in range(10,int(rng.uniform(.37,.98)*w)-12,13):
            block = a[i:i+13,j:j+11]
            block[rng.random(block.shape)<density]=23
    return rep(a)


def match(a, b):
    return register(gray(a), gray(b))


class Registration(unittest.TestCase):
    def test_headers_and_irregular_steps(self):
        starts = [0,100,201,274,291,300,301]
        top, bottom, doc = noise(2,40,600), noise(3,30,600), noise(4,631,600)
        frames = [np.vstack([top,doc[i:i+330],bottom]) for i in starts]
        out = Strip(frames[0])
        for j, (a,b) in enumerate(zip(frames,frames[1:])):
            hit = match(a,b)
            self.assertTrue(hit.ok, hit)
            self.assertEqual(hit.shift, starts[j+1]-starts[j])
            out.extend(b,hit)
            self.assertFalse(np.shares_memory(out.parts[-1],b))
        np.testing.assert_array_equal(np.vstack(out.parts), np.vstack([top,doc,bottom]))
        self.assertEqual(sum(p.nbytes for p in out.parts), out.pixels*3)
        np.testing.assert_array_equal(out.preview(),np.vstack(out.parts))

    def test_footer_changes_height(self):
        doc = noise(9,1200,560)
        a = np.vstack([doc[:350],noise(5,50,560)])
        b = np.vstack([doc[115:445],noise(6,70,560)])
        c = np.vstack([doc[207:577],noise(7,30,560)])
        out = Strip(a)
        out.extend(b,match(a,b))
        np.testing.assert_array_equal(np.vstack(out.parts),np.vstack([doc[:445],b[-70:]]))
        out.extend(c,match(b,c))
        np.testing.assert_array_equal(np.vstack(out.parts),np.vstack([doc[:577],c[-30:]]))

    def test_repeated_cards(self):
        for seed in range(5):
            rng=np.random.default_rng(seed)
            doc=np.hstack([np.tile(lines(125,400,rng),(5,1,1)),lines(625,200,rng)])
            hit=match(doc[:400],doc[145:545])
            self.assertEqual((hit.ok,hit.shift),(True,145),hit)
            out=Strip(doc[:400])
            out.extend(doc[145:545], hit)
            np.testing.assert_array_equal(np.vstack(out.parts),doc[:545])

    def test_fully_ambiguous_never_guess(self):
        doc=np.tile(noise(11,100,280),(7,1,1))
        self.assertFalse(match(doc[:400],doc[120:520]).ok)

    def test_fixed_sidebar(self):
        for left in [90,150,300,360]:
            rng=np.random.default_rng(14)
            bar=rng.integers(0,256,(400,left,3),dtype=np.uint8)
            doc=lines(500,600-left,rng)
            hit=match(np.hstack([bar,doc[:400]]),np.hstack([bar,doc[100:]]))
            self.assertEqual((hit.ok,hit.shift),(True,100),hit)

    def test_smooth_gradient(self):
        g=rep(np.broadcast_to(np.arange(230,dtype=np.uint8)[:,None],(230,320)))
        m=match(g[:200],g[20:220])
        self.assertEqual((m.ok,m.shift),(True,20),m)

    def test_static_blank_and_unrelated(self):
        a=noise(6,300,340)
        self.assertTrue(match(a,a).still)
        self.assertFalse(match(a,noise(8,300,340)).ok)
        self.assertFalse(match(np.zeros_like(a),np.full_like(a,200)).ok)

    def test_animating_patch(self):
        a=noise(18,580,600)
        b=a[117:517].copy()
        b[70:190,100:330]=noise(91,120,230)
        hit=match(a[:400],b)
        self.assertEqual((hit.ok,hit.shift),(True,117),hit)

    def test_many_offsets(self):
        for d in [1,2,3,5,20,25,40,50,80,100,101,120,140,150,175,200,240,260,281,301]:
            doc=lines(400+d,600,np.random.default_rng(13))
            hit=match(doc[:400],doc[d:])
            self.assertEqual((hit.ok,hit.shift),(True,d),hit)

    def test_rgb_png_roundtrip(self):
        src=noise(25,615,501)
        out=Strip(src[:400])
        out.extend(src[215:],match(src[:400],src[215:]))
        with tempfile.TemporaryDirectory() as td:
            dest=Path(td)/'果冻.png'
            out.save(dest)
            data=dest.read_bytes()
            self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
            i=8
            chunks=[]
            while i<len(data):
                n,kind=struct.unpack('>I4s',data[i:i+8])
                if kind==b'IDAT':
                    chunks.append(data[i+8:i+8+n])
                i+=12+n
            decoded=np.frombuffer(zlib.decompress(b''.join(chunks)),np.uint8).reshape(615,-1)
            self.assertTrue(np.all(decoded[:,0]==0))
            np.testing.assert_array_equal(decoded[:,1:].reshape(src.shape),src)

if __name__=='__main__':
    unittest.main()
