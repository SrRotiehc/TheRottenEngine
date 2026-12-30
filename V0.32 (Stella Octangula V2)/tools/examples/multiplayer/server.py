"""Servidor sem janela. Execute antes de game.py, encerre com Ctrl+C."""
import argparse
from pathlib import Path
import time

import tre as be


def join(state, player):
    state["positions"][str(player)] = [(player%5-2)*.7, 0., -6.]
    return state


def leave(state, player):
    state["positions"].pop(str(player),None)
    state["controls"].pop(str(player),None)
    return state


def on_input(state, player, message):
    # O cliente só informa a direção. O servidor calcula a posição.
    dx,dy = message.get("x"),message.get("y")
    if all(type(n) is int and -1<=n<=1 for n in (dx,dy)):
        state["controls"][str(player)] = [dx,dy]
    return state


def tick(state, dt):
    for player,(dx,dy) in state["controls"].items():
        pos = state["positions"][player]
        pos[0] = max(-3.,min(3.,pos[0]+dx*dt*2))
        pos[1] = max(-1.7,min(1.7,pos[1]+dy*dt*2))
    return state


def serve(host="127.0.0.1",port=7777,certs=None,nat=False):
    tls = be.mutualTLS(certs/"server.pem",certs/"server.key",certs/"ca.pem",server=True) if certs else None
    return be.startServer(port,host=host,state={"positions":{},"controls":{}},
                          onJoin=join,onLeave=leave,onInput=on_input,onTick=tick,tls=tls,nat=nat)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=7777)
    parser.add_argument("--certs",type=Path)
    parser.add_argument("--nat",action="store_true")
    args = parser.parse_args()
    with serve(**vars(args)) as server:
        print("Servidor",server.host,server.port,server.status(),flush=True)
        try:
            while server.status()["running"]:
                for event in server.poll():
                    print(event,flush=True)
                time.sleep(.1)
        except KeyboardInterrupt:
            pass
