"""Abra uma ou mais janelas. WASD move o seu cubo azul."""
import argparse
from pathlib import Path
import time

import tre as be


def play(host="127.0.0.1",port=7777,certs=None,player="alice",name=None,smoke=False):
    tls = be.mutualTLS(certs/(player+".pem"),certs/(player+".key"),certs/"ca.pem") if certs else None
    with be.connect(host,port,tls=tls,serverName=name) as client:
        be.start(480 if smoke else 960,270 if smoke else 540,f"Stella · Jogador {client.id}")
        try:
            be.setFPS(60)
            be.windowColor((18,24,46))
            cubes = {}
            deadline = time.monotonic()+5
            next_input = 0.
            while be.running():
                if any(event["type"]=="disconnected" for event in client.poll()):
                    break
                now = time.monotonic()
                if now>=next_input:
                    client.send({"x":be.keyDown("D")-be.keyDown("A"),"y":be.keyDown("W")-be.keyDown("S")})
                    next_input = now+.05
                positions = client.snapshot().get("positions",{})
                for key in cubes.keys()-positions.keys():
                    cubes.pop(key).unload()
                for key,position in positions.items():
                    if key not in cubes:
                        color = (70,185,255) if key==str(client.id) else (255,163,90)
                        cubes[key] = be.loadModel("cube",scale=.5,color=color,rotation=(16,24,0))
                    cubes[key].pos(position)
                    cubes[key].render()
                be.flip()
                if smoke:
                    if str(client.id) in cubes:
                        print("MULTIPLAYER_GAME_OK",client.id)
                        return
                    if now>deadline:
                        break
            if smoke:
                raise RuntimeError("Missing multiplayer state")
        finally:
            be.quit()


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=7777)
    parser.add_argument("--certs",type=Path)
    parser.add_argument("--player",default="alice",choices=("alice","bob"))
    parser.add_argument("--name")
    parser.add_argument("--smoke",action="store_true")
    play(**vars(parser.parse_args()))
