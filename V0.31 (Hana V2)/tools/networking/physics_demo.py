"""Two-process demo. Start --host first, then a second copy without it."""
import argparse
import math
from contextlib import ExitStack

import tre
from tre_host import MatchHost, find_match
from tre_physics import PhysicsSync


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    tre.start(800,450,"TRE | " + ("host" if args.host else "replica"))
    try:
        with ExitStack() as stack:
            tre.setFPS(90)
            floor=tre.loadModel("cube",pos=(0,-1.3,0),scale=(6,.4,3),color=(95,120,170))
            ball=tre.loadSphere(pos=(0,1.0,0),color=(255,178,55))
            if args.host:
                host=stack.enter_context(MatchHost(max_rooms=1))
                host.start(args.port)
                # The host also joins as a regular player to create the room.
                player=stack.enter_context(find_match(host.port))
                endpoint=host.room(player.room_id)
                floor.addPhysics("static")
                ball.addPhysics("dynamic",restitution=.8)
                ball.velocity(1.5,0,0)
                print("Hosting on localhost",host.port,"room",player.room_id,flush=True)
            else:
                endpoint=stack.enter_context(find_match(args.port,deltas=True,compression=True))
                print("Joined room",endpoint.room_id,flush=True)
            binding=stack.enter_context(PhysicsSync(endpoint))
            binding.track("ball",ball)
            frame=0
            while tre.running() and not tre.keyPressed("Escape"):
                if args.host:
                    x,y,_=ball.pos()
                    if y < -3 or tre.keyPressed("R"):
                        ball.pos(0,1,0)
                        ball.velocity(1.5,0,0)
                    elif abs(x)>2.4:
                        ball.velocity(-math.copysign(1.5,x),ball.velocity()[1],0)
                    if tre.keyPressed("Space"):
                        ball.applyImpulse((0,4,0))
                elif not endpoint.connected:
                    break
                floor.render()
                ball.render()
                tre.flip()
                frame+=1
                if args.frames and frame>=args.frames:
                    break
    finally:
        tre.quit()


if __name__ == "__main__":
    main()
