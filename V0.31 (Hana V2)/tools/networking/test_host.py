"""Room isolation and controls over real sockets. No renderer required."""
import unittest

from tre_net import Client, Server, ProtocolError
from tre_host import MatchHost, find_match, command
from tre_physics import PhysicsSync, _blend
from test_network import until, wait_state


def game(room, mode, region):
    def add(state, peer, payload):
        state["count"] += 1
        return state
    return {"initial_state":{"count":0}, "on_input":add}


class HostingTests(unittest.TestCase):
    def test_rooms(self):
        with MatchHost(game, players=2, max_rooms=4, modes=("race","coop"),
                       regions=("br","eu"), skill_gap=100) as host:
            port = host.start()
            def join(mode="race",region="br",skill=100,room=None):
                return find_match(port, mode=mode, region=region, skill=skill, room=room,
                                  compression=True,deltas=True)
            with join() as a, join(skill=200) as b, join() as c, join("coop") as d, join(region="eu") as e:
                self.assertEqual(a.room_id,b.room_id)
                self.assertEqual(len({a.room_id,c.room_id,d.room_id,e.room_id}),4)
                a.send_input({"key":"go"})
                ready = wait_state(b,lambda s:s["state"]["count"]==1)
                self.assertEqual(ready["players"], [a.id,b.id])
                other = wait_state(c,lambda s:True)
                self.assertEqual(other["state"],{"count":0})
                self.assertEqual(other["players"],[c.id])
                isolated = host.room(a.room_id)
                self.assertEqual(isolated.status()["reserved"],2)
                self.assertEqual(len(host.rooms()),4)
                for options in ({"skill":201},{"room":a.room_id},{"mode":"unknown"}):
                    with self.assertRaises((EOFError, OSError, ProtocolError)):
                        join(**options)
                self.assertTrue(host.kick(a.id))
                until(lambda:not a.connected)
                until(lambda:isolated.status()["reserved"]==1)
                with join(room=b.room_id) as again:
                    self.assertEqual(again.room_id,b.room_id)
                isolated.set_accepting(False)
                with self.assertRaises((EOFError, OSError, ProtocolError)):
                    join(room=b.room_id)
                self.assertTrue(b.connected)
                host.close_room(c.room_id)
                until(lambda:not c.connected)
                self.assertTrue(d.connected)
                self.assertTrue(e.connected)

    def test_paused_and_legacy(self):
        with Server(**game(0,"",""),tick_rate=40) as s:
            port = s.start()
            with Client.connect(port) as c:
                self.assertIsNone(c.room_id)
                s.pause()
                seq=c.send_input({})
                state=wait_state(c,lambda m:m["acks"][str(c.id)]==seq)
                self.assertEqual(state["state"]["count"],0)
                s.pause(False)
                c.send_input({})
                wait_state(c,lambda m:m["state"]["count"]==1)
                s.set_accepting(False)
                with self.assertRaises((OSError, EOFError, ProtocolError)):
                    Client.connect(port)
                self.assertTrue(c.connected)
                s.set_accepting(True)
                with self.assertRaises((OSError, EOFError, ProtocolError)):
                    find_match(port)
        self.assertFalse(s.running)

    def test_console(self):
        with MatchHost() as host:
            with find_match(host.start()) as c:
                room = c.room_id
                self.assertEqual(command(host,"rooms")[0]["room"], room)
                self.assertFalse(command(host,f"lock {room}")["accepting"])
                self.assertTrue(command(host,"pause")["paused"])
                self.assertFalse(command(host,"resume")["paused"])
                self.assertTrue(command(host,f"kick {c.id}"))
                with self.assertRaises(ValueError):
                    command(host,"unknown")
                self.assertEqual(command(host,"quit"),"stopped")

    def test_lifecycle(self):
        with MatchHost(empty_timeout=0) as host:
            port=host.start()
            with self.assertRaises((OSError, EOFError, ProtocolError)):
                Client.connect(port)
            with find_match(port) as first:
                with first.reconnect() as again:
                    self.assertNotEqual(first.id,again.id)
            until(lambda:not host.rooms())
            with self.assertRaises(ValueError):
                find_match(port,skill=True)
            with self.assertRaises(ValueError):
                find_match(port,mode="bad mode")

    def test_physics_binding(self):
        class Body:
            def __init__(self):
                self.x=0
            def pos(self,*args):
                if args:self.x=args[0]
                return (self.x,5)
            def rotation(self,*args):return 20
            def velocity(self,*args):return (1,2)
            def angularVelocity(self,*args):return 3
            def hasPhysics(self):return True
        draw = Body()
        with Server(deltas=True,compression=True) as s:
            with Client.connect(s.start(),deltas=True,compression=True) as c:
                with PhysicsSync(s,automatic=False) as tx, PhysicsSync(c,automatic=False,interpolate=False) as rx:
                    obj=tx.track("p",Body())
                    rx.track("p",draw)
                    with self.assertRaises(ValueError):
                        PhysicsSync(s,automatic=False)
                    obj.x=33
                    tx.update()
                    wait_state(c,lambda m:"__tre_physics" in m["state"])
                    rx.update()
                    self.assertEqual(draw.x,33)
                    tx.untrack("p")
                    tx.update()
                    wait_state(c,lambda m:m["state"].get("__tre_physics")=={})
                until(lambda:"__tre_physics" not in s.snapshot()["state"])
        self.assertEqual(_blend([0,0,359,0,0,0],[0,0,1,0,0,0],2,.5,100)[2],360)
        self.assertEqual(_blend([0,0,0,0,0,0],[101,0,1,0,0,0],2,.25,100)[0],101)


if __name__ == "__main__":
    unittest.main()
