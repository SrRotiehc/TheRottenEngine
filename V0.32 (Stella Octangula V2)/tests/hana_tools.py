"""Exercise the editor interchange, atlas, example, archive and independent launcher."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import tre as be
from tilemap import TileMap
from pack_atlas import pack

ROOT = Path(__file__).resolve().parents[1]


def test_map(tmp):
    board = TileMap()
    board.set(-1,0,1,solid=True)
    board.set(17,3,0,layer=2)
    board.set(17,3,1,layer=1)
    board.save(tmp/"map.json")
    board = TileMap.load(tmp/"map.json")
    assert board.solid(-1,0) and board.get(17,3,2)==(0,False)
    sprites = [be.loadHud("square",size=(24,24)) for _ in range(2)]
    board.render(sprites)
    cached = board._cache.copy()
    board.set(17,3,None,layer=1)
    assert len(board._cache)==2 and board._cache[2,1,0] is cached[2,1,0]
    board.undo()
    assert board.get(17,3,1)==(1,False)
    board.redo()
    assert board.get(17,3,1) is None
    be.flip()


def test_atlas(tmp):
    src=tmp/"sprites"
    src.mkdir()
    for i,c in enumerate([(255,127,10,255),(12,200,243,124)]):
        be.saveImage(str(src/f"{i}.png"),3,3,bytes(c)*9)
    page = pack(src,tmp/"atlas.png")
    atlas = be.atlas(str(tmp/page["image"]),page["columns"],page["rows"],padding=page["padding"])
    be.setHudBatching(True)
    frames = []
    for sprites in ([be.loadHud(str(src/f"{i}.png")) for i in range(2)],
                    [atlas.sprite(0),atlas.sprite(1)]):
        for j in range(2048):
            sprites[j%2].render(pos=(j%64*2,j//64*2))
        frames.append(be.captureFrame()[2])
        be.flip()
    assert frames[0]==frames[1]
    assert be.renderStats()["hudDraws"]==1, be.renderStats()


def packaged(tmp,engine,mesa=None):
    src=tmp/"project"
    src.mkdir()
    source=(ROOT/"tools/examples/bola.py").read_text(encoding="utf-8")
    if mesa:
        # The smoke runner is a child process. Capture its blocked call
        # before the parent times out, including window and driver startup.
        source="import faulthandler\nfaulthandler.dump_traceback_later(120, exit=True)\n"+source
        source=source.replace("import tre as be",f'import tre as be\nbe.setGPU("mesa",path={str(mesa.resolve())!r})')
    (src/"main.py").write_text(source,encoding="utf-8")
    archive=tmp/"game.tre"
    be.packProject(src,archive)
    shutil.rmtree(src)
    cmd=[sys.executable,"-ISB",str(ROOT/"tools/tre_doctor.py"),"--engine",str(engine),
         "--archive",str(archive),"--smoke"]
    if mesa:
        # Software rendering and a cold shader cache on the Windows runner
        # can exceed the default deadline. Keep the same game and assertions.
        cmd.extend(["--smoke-timeout", "150"])
    else:
        cmd.append("--runtime")
    result=subprocess.run(cmd,cwd=tmp,capture_output=True,text=True)
    assert not result.returncode,(result.stdout,result.stderr)
    report=json.loads(result.stdout)
    assert report["entry"]=="main.py" and report["version"]=="0.32" and report["smoke"]["returnCode"]==0


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--engine",type=Path,required=True)
    parser.add_argument("--mesa",type=Path,help="Trusted test-only opengl32.dll on Windows")
    args=parser.parse_args()
    engine=args.engine.resolve()
    if args.mesa:
        be.setGPU("mesa",path=str(args.mesa.resolve(strict=True)))
    assert Path(be.__file__).resolve().parent==engine
    with tempfile.TemporaryDirectory() as directory:
        tmp=Path(directory)
        be.start(144,96,"Tools")
        try:
            be.setSmoothing(False)
            test_map(tmp)
            test_atlas(tmp)
        finally:
            be.quit()
        packaged(tmp,engine,args.mesa)
    print("TRE_TOOLS_OK")
