"""Synthetic 60 Hz host and 120 Hz client. No network, graphics or wall clock required."""
from collections import deque
import json
import math
import random
from tre_physics import _playback


def simulate(base_ms,adaptive):
    rng=random.Random(31)
    def position(t):
        return math.sin(t*1.6)*4
    queue=deque()
    arrival=0.
    for tick in range(1,62*60+1):
        t=tick/60
        arrival=max(arrival+.00001,t+(base_ms+rng.uniform(0,18))*.001)
        queue.append((arrival,position(t),tick))
    window=deque(maxlen=12)
    cursor=0.
    error=[]
    pops=0
    last=None
    for i in range(62*120):
        now=i/120
        while queue and queue[0][0]<=now:
            window.append(queue.popleft())
        if len(window)<2:
            continue
        if adaptive:
            a,b,t,cursor,delay,jitter=_playback(list(window),now,60,cursor)
        else:
            (prior,a,_),(stamp,b,_)=window[-2],window[-1]
            t=min(1.,(now-stamp)/(stamp-prior))
        shown=a+(b-a)*t
        if now>=2:
            error.append(abs(shown-position(now)))
            # Excess over the known maximum physical displacement per frame.
            if abs(shown-last)>6.4/120+.08:
                pops+=1
        last=shown
    assert len(error)==7200
    return dict(baseMs=base_ms,adaptive=adaptive,p95WorldUnits=round(sorted(error)[6839],4),
                abruptCorrectionsPerMinute=pops)


if __name__=="__main__":
    print(json.dumps([simulate(ms,mode) for ms in (0,50,120) for mode in (False,True)],indent=2))
