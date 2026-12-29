"""Host-authoritative 2D/3D physics replication for TRE. No native calls on IO threads."""
from __future__ import annotations

import math
from collections import deque
import threading
import time

from tre_net import Client, ProtocolError, Server, _state_copy

LIMIT = 48


def _values(value, size):
    if size == 1:
        value = [value]
    if (type(value) not in (list, tuple) or len(value) != size or
            any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1e9 for v in value)):
        raise ProtocolError("invalid physics vector")
    return list(value)


def _read(body, dim):
    rot = 1 if dim == 2 else 3
    if not body.hasPhysics():
        raise ValueError("the host must track an active TRE physics body")
    values = (_values(body.pos(), dim) + _values(body.rotation(), rot)
              + _values(body.velocity(), dim) + _values(body.angularVelocity(), rot))
    return [round(n, 6) for n in values]


def _blend(a, b, dim, alpha, snap):
    if alpha >= 1 or sum((b[i]-a[i])**2 for i in range(dim)) >= snap**2:
        return b
    count = 1 if dim == 2 else 3
    result = b.copy()
    for i in range(dim+count):
        delta = b[i]-a[i]
        if i >= dim:
            delta = (delta+180) % 360-180
        result[i] = a[i]+alpha*delta
    return result


def _playback(history, now, tick_rate, last):
    """Estimate simulation time from host ticks. No synchronized clocks needed."""
    intervals = [(b[2]-a[2])/tick_rate for a,b in zip(history,history[1:])]
    jitter = sum(abs((b[0]-a[0])-dt) for a,b,dt in zip(history,history[1:],intervals))/max(1,len(intervals))
    delay = min(.25,max(1/tick_rate, sum(intervals)/max(1,len(intervals)))+2*jitter)
    newest = history[-1]
    target = min(newest[2],max(last,newest[2]+(now-newest[0]-delay)*tick_rate))
    for a,b in zip(history,history[1:]):
        if target<=b[2]:
            return a[1],b[1],max(0.,(target-a[2])/(b[2]-a[2])),target,delay,jitter
    return newest[1],newest[1],1.,target,delay,jitter


class PhysicsSync:
    """One publisher per Server, any number of client-side presentation bindings.

    A repeating engine timer runs after native physics during flip(). The same
    API also supports manual updates in fixed-step loops without a timer.
    """
    def __init__(self, endpoint, *, automatic=True, interpolate=True, snap=100.0, adaptive=False, tick_rate=60):
        if not isinstance(endpoint, (Server, Client)) or hasattr(endpoint, "rooms"):
            raise TypeError("use a Server, host.room(id) or Client")
        if type(automatic) is not bool or type(interpolate) is not bool:
            raise TypeError("automatic and interpolate must be bool")
        if type(snap) not in (float, int) or not 0 < snap <= 1e9:
            raise ValueError("snap must be a positive distance up to 1e9")
        if type(adaptive) is not bool or type(tick_rate) is not int or not 1<=tick_rate<=1000:
            raise ValueError("adaptive requires a bool and a host tick_rate of 1..1000")
        self.adaptive, self.tick_rate = adaptive, tick_rate
        self._playhead = self._delay = self._jitter = 0.
        self._errors = deque(maxlen=512)
        self._snaps = 0
        self._reconcile = {}
        self.endpoint = endpoint
        self.publisher = isinstance(endpoint, Server)
        self.interpolate, self.snap = interpolate, snap
        self._owner = threading.get_ident()
        self._tracked = {}
        self._timer = None
        self._closed = False
        self._token = object()
        self._next = 0
        if self.publisher:
            with endpoint._state_lock:
                if endpoint._physics_owner is not None:
                    raise ValueError("server already has a physics publisher")
                endpoint._physics_owner = self._token
        try:
            if automatic:
                import tre
                self._timer = tre.timer(1e-6, self.update, repeat=True)
        except BaseException:
            self.close()
            raise

    def _thread(self):
        if threading.get_ident() != self._owner:
            raise RuntimeError("physics bindings belong to their TRE thread")
        if self._closed:
            raise RuntimeError("closed physics binding")

    def stats(self):
        errors=sorted(self._errors)
        return {"delayMs":self._delay*1000, "jitterMs":self._jitter*1000,
                "correctionP95":errors[math.ceil(.95*len(errors))-1] if errors else 0.,
                "samples":len(errors), "snaps":self._snaps, "playhead":self._playhead}

    def track(self, name, body, *, reconcile=1.0):
        self._thread()
        if type(name) is not str or not 1 <= len(name.encode("utf-8")) <= 64:
            raise ValueError("body names must use 1..64 UTF-8 bytes")
        if name in self._tracked or len(self._tracked) >= LIMIT:
            raise ValueError("duplicate name or too many bodies")
        if any(b is body for b, _ in self._tracked.values()):
            raise ValueError("object already bound")
        dim = len(body.pos())
        if dim not in (2, 3):
            raise ValueError("expected a 2D or 3D body")
        if self.publisher:
            _read(body, dim)
        if type(reconcile) not in (float,int) or not 0<reconcile<=1:
            raise ValueError("reconcile must be in (0,1]")
        self._reconcile[name]=reconcile
        self._tracked[name] = (body, dim)
        self._next = 0
        return body

    def untrack(self, name):
        self._thread()
        self._next = 0
        self._reconcile.pop(name,None)
        return self._tracked.pop(name)[0]

    def update(self):
        self._thread()
        endpoint = self.endpoint
        now = time.monotonic()
        if self.publisher:
            if endpoint._stop.is_set():
                self.close()
                return
            if endpoint._paused or (endpoint._host and endpoint._host._paused):
                return
            if self._timer and now < self._next:
                return
            frame = {k:_read(body, dim) for k,(body,dim) in self._tracked.items()}
            _state_copy({"__tre_physics":frame})
            with endpoint._state_lock:
                endpoint._physics = frame
            self._next = now + 1/endpoint.tick_rate
            return
        if not endpoint.connected:
            self.close()
            return
        with endpoint._history_lock:
            history = tuple(endpoint._physics_history)
        if not history:
            self._playhead = 0.
            return
        if self.adaptive and self.interpolate:
            previous,latest,alpha,self._playhead,self._delay,self._jitter = _playback(
                history,now,self.tick_rate,self._playhead)
        else:
            stamp, latest = history[-1][:2]
            previous_time, previous = history[-2 if len(history)>1 else -1][:2]
            alpha = 1.0
            if self.interpolate and stamp > previous_time:
                alpha = min(1.0, max(0.0, (now-stamp)/(stamp-previous_time)))
        if any(type(data) is not dict or len(data)>LIMIT for data in (latest, previous)):
            raise ProtocolError("invalid replicated physics snapshot")
        # Validate the whole update before touching the first object.
        pending = []
        for key,(body,dim) in self._tracked.items():
            if key not in latest:
                continue
            length = 6 if dim == 2 else 12
            values = _values(latest[key], length)
            if key in previous and alpha < 1:
                values = _blend(_values(previous[key],length), values, dim, alpha, self.snap)
            if self.adaptive or self._reconcile[key]<1:
                local = _values(body.pos(),dim)
                error = math.dist(local,values[:dim])
                self._errors.append(error)
                if error>=self.snap:
                    self._snaps+=1
                elif self._reconcile[key]<1:
                    for i in range(dim):
                        values[i]=local[i]+(values[i]-local[i])*self._reconcile[key]
            pending.append((body, dim, values))
        for body,dim,values in pending:
            half = len(values)//2
            body.pos(*values[:dim])
            # Physics can report negative Euler angles. TRE setters take [0,360].
            body.rotation(*(angle % 360 for angle in values[dim:half]))
            if body.hasPhysics():
                body.velocity(*values[half:half+dim])
                body.angularVelocity(*values[half+dim:])

    def close(self):
        if self._closed:
            return
        self._thread()
        self._closed = True
        if self._timer:
            self._timer.cancel()
        if self.publisher:
            with self.endpoint._state_lock:
                if self.endpoint._physics_owner is self._token:
                    self.endpoint._physics = self.endpoint._physics_owner = None
        self._tracked.clear()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
