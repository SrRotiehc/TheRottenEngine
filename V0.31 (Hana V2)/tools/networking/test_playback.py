"""Repeatable arrival jitter simulation. No sockets or rendering required."""
import unittest
from tre_physics import _playback, _blend


class Playback(unittest.TestCase):
    def test_jitter(self):
        for offset in (0,.05,.12):
            history=[]
            head=0
            for tick in range(1,121):
                stamp=offset+tick/60+(.009 if tick%3 else 0)
                history.append((stamp, {"x":tick},tick))
                a,b,t,new,delay,jitter=_playback(history[-12:],stamp,60,head)
                self.assertLessEqual(head,new)
                self.assertLessEqual(new,tick)
                self.assertTrue(0<=t<=1 and delay<=.25)
                self.assertLessEqual((1-t)*a["x"]+t*b["x"],tick)
                head=new
            self.assertGreater(jitter,0)
            self.assertEqual(_playback(history[-12:],stamp+1,60,head)[3],120)

    def test_teleport_and_wrap(self):
        self.assertEqual(_blend([0,0,350],[100,0,10],2,.5,50),[100,0,10])
        self.assertEqual(_blend([0,0,350],[1,0,10],2,.5,50)[2]%360,0)
