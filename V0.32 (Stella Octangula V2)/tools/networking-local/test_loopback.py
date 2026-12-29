import asyncio
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from loopback import (
    HOST, MAX_INPUT, MAX_CLIENTS, MAX_INPUTS_PER_SECOND, MAX_OUTPUT,
    WORLD_LIMIT, LoopbackServer, LoopbackClient, decode, encode,
    read_message, close_stream,
)


class LoopbackTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = LoopbackServer()
        self.port = await self.server.start()
        self.clients = []
        self.raw = []

    async def asyncTearDown(self):
        for c in self.clients:
            await c.close()
        for _, w in self.raw:
            await close_stream(w)
        await self.server.close()

    async def client(self):
        c = await LoopbackClient.connect(self.port)
        self.clients.append(c)
        return c

    async def raw_client(self):
        r, w = await asyncio.open_connection(HOST, self.port, limit=MAX_OUTPUT)
        self.raw.append((r,w))
        return r,w

    async def msg(self,r):
        return await read_message(r, MAX_OUTPUT, 1)

    async def test_state_and_disconnect(self):
        self.assertEqual(self.server.server.sockets[0].getsockname()[0], HOST)
        a = await self.client()
        initial = await a.state()
        b = await self.client()
        joined = await a.state()
        self.assertEqual(joined, await b.state())
        self.assertGreater(joined["revision"],initial["revision"])
        await a.move(1,0)
        self.assertEqual(await a.state(),await b.state())
        await b.move(0,-1)
        final=await a.state()
        self.assertEqual(final,await b.state())
        self.assertEqual(final["players"],[
            {"id": a.identifier,"x":1,"z":0,"seq":1},
            {"id": b.identifier,"x":0,"z":-1,"seq":1},
        ])
        await b.close()
        left=await a.state()
        self.assertEqual(left["players"],[final["players"][0]])
        self.assertEqual(left["revision"],final["revision"]+1)
        # A fresh client receives a new ID rather than inheriting old state.
        c=await self.client()
        self.assertNotEqual(b.identifier,c.identifier)
        self.assertEqual(await a.state(),await c.state())

    async def test_bounded_authority(self):
        a=await self.client()
        await a.state()
        # More moves than available grid cells; server clamps to bounds.
        for _ in range(WORLD_LIMIT+2):
            await a.move(1,0)
            state=await a.state()
        self.assertEqual(state["players"][0]["x"],WORLD_LIMIT)
        self.assertEqual(state["players"][0]["z"],0)

    async def test_invalid_inputs_close(self):
        observer=await self.client()
        await observer.state()
        invalid=[
            (b'{"type":"input","seq":1,"dx":1,"dz":0,"x":999}\n',"invalid_input"),
            (b'{"type":"input","seq":2,"dx":1,"dz":0}\n',"invalid_input"),
            (b'{"type":"input","seq":1,"dx":true,"dz":0}\n',"invalid_input"),
            (b'{"type":"input","seq":1,"dx":1,"dz":1}\n',"invalid_input"),
            (b'{"type":"input","seq":1,"dx":1,"dx":0,"dz":0}\n',"invalid_message"),
            (b'{"type":"input","seq":1,"dx":NaN,"dz":0}\n',"invalid_message"),
            (b'{"x":' + b'0'*MAX_INPUT + b'}\n',"invalid_message"),
            (b'\xff\n',"invalid_message"),
        ]
        for payload,code in invalid:
            r,w=await self.raw_client()
            self.assertEqual((await self.msg(r))["type"],"welcome")
            joined=await observer.state()
            self.assertEqual(joined,await self.msg(r))
            w.write(payload)
            await w.drain()
            self.assertEqual(await self.msg(r),{"type":"error","code":code})
            self.assertEqual(await asyncio.wait_for(r.read(),1),b"")
            left=await observer.state()
            self.assertEqual(len(left["players"]),1)
            self.assertEqual(left["players"][0]["x"],0)

    async def test_rate_limit(self):
        r,w=await self.raw_client()
        await self.msg(r)
        await self.msg(r)
        # Send all requests immediately. Exactly 20 accepted then a close.
        w.write(b"".join(encode({"type":"input","seq":i,"dx":0,"dz":1})
                         for i in range(1,MAX_INPUTS_PER_SECOND+2)))
        await w.drain()
        for i in range(1,MAX_INPUTS_PER_SECOND+1):
            response=await self.msg(r)
            self.assertEqual(response["players"][0]["seq"],i)
        self.assertEqual(await self.msg(r),{"type":"error","code":"rate_limit"})
        self.assertEqual(await asyncio.wait_for(r.read(),1),b"")

    async def test_client_limit_and_active_shutdown(self):
        for _ in range(MAX_CLIENTS):
            await self.client()
        r,w=await self.raw_client()
        self.assertEqual(await self.msg(r),{"type":"error","code":"server_full"})
        self.assertEqual(await asyncio.wait_for(r.read(),1),b"")
        await asyncio.wait_for(self.server.close(),3)
        self.assertFalse(self.server.players)
        self.assertFalse(self.server.handlers)

    async def test_idle_timeout(self):
        server=LoopbackServer(idle_timeout=.1)
        try:
            port=await server.start()
            r,w=await asyncio.open_connection(HOST,port,limit=MAX_OUTPUT)
            self.raw.append((r,w))
            await self.msg(r)
            await self.msg(r)
            self.assertEqual(await self.msg(r),{"type":"error","code":"idle_timeout"})
            self.assertEqual(await asyncio.wait_for(r.read(),1),b"")
        finally:
            await server.close()

    def test_output_buffer_limit(self):
        class Transport:
            def get_write_buffer_size(self): return 16*1024
        class Writer:
            transport=Transport()
            closed=False
            def is_closing(self):return False
            def close(self):self.closed=True
            def write(self,d):raise AssertionError("write must be rejected")
        w=Writer()
        self.assertFalse(self.server._send(w,{"type":"state"}))
        self.assertTrue(w.closed)

    def test_json_parser(self):
        self.assertEqual(decode(b'{"type":"input"}\n',512),{"type":"input"})
        for bad in (b'[]\n',b'{"x":1}',b'{"x":Infinity}\n',b'{"x":1,"x":2}\n'):
            with self.assertRaises(ValueError):
                decode(bad,512)


if __name__ == "__main__":
    unittest.main()
