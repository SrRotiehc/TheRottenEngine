"""Static mesh extraction, material ownership and OBJ roundtrip regression."""
from pathlib import Path
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "Compilations"))
import tre as be


def verify(b=be, call=lambda f,*a,**kw:f(*a,**kw)):
    b.start(320, 240, "TRE mesh edit")
    try:
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            obj = directory/"original.obj"
            # Two faces with separate material batches, UVs and explicit normals.
            (directory/"original.mtl").write_text(
                "newmtl red\nKd 1 0 0\nnewmtl green\nKd 0 1 0\n",
                encoding="utf-8")
            obj.write_text(
                "mtllib original.mtl\nv -1 0 0\nv 1 0 0\nv 1 1 0\nv -1 1 0\n"
                "vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nvn 0 0 1\n"
                "usemtl red\nf 1/1/1 2/2/1 3/3/1\n"
                "usemtl green\nf 1/1/1 3/3/1 4/4/1\n", encoding="utf-8")
            source=b.loadModel(str(obj),pos=(0,0,-3))
            original_vertices=source.vertices()
            original_faces=source.triangles()
            selected=call(source.extractTriangles,[1,0])
            assert selected is not source
            assert selected.pos()==source.pos()
            assert not selected.hasPhysics()
            assert len(selected.triangles())==2 and len(selected.vertices())==4
            assert [[selected.vertices()[i] for i in t] for t in selected.triangles()]==[
                [original_vertices[i] for i in original_faces[j]] for j in (1,0)]
            # Independent transformations and geometry edits.
            selected.pos(4,0,-3)
            assert source.pos()==(0,0,-3)
            extracted=source.extractTriangles([0])
            extracted.setVertex(0,(-2,0,0))
            assert source.vertices()==original_vertices
            exported=directory/"output.obj"
            call(selected.exportOBJ,str(exported))
            lines=exported.read_text(encoding="utf-8").splitlines()
            assert sum(line.startswith("vt ") for line in lines)==4
            assert sum(line.startswith("vn ") for line in lines)==4
            assert sum(line.startswith("f ") and line.count("/") == 6 for line in lines)==2
            recovered=b.loadModel(str(exported))
            assert recovered.vertices()==selected.vertices()
            assert recovered.triangles()==selected.triangles()
            old=exported.read_bytes()
            try:selected.exportOBJ(str(exported))
            except FileExistsError:pass
            else:raise AssertionError("export overwrote existing file")
            assert exported.read_bytes()==old
            selected.exportOBJ(str(exported),overwrite=True)
            for action in (lambda:source.extractTriangles([]), lambda:source.extractTriangles([999]),
                           lambda:selected.exportOBJ(str(directory/"invalid.txt"))):
                try:action()
                except (ValueError,IndexError):pass
                else:raise AssertionError("invalid geometry operation accepted")
            # Extracted range material handles must remain valid after the
            # source object and its mesh are unloaded.
            source.unload()
            selected.pos(0,0,-3)
            selected.render()
            b.flip()
            actor=b.loadModel(str(root/"Scout.gltf"))
            for action in (lambda: actor.extractTriangles([0]),lambda:actor.exportOBJ(str(directory/"animated.obj"))):
                try:action()
                except ValueError:pass
                else:raise AssertionError("animated/skinned extraction or export accepted")
    finally:
        b.quit()
    print("MESH_EDIT_OK")


if __name__=="__main__":
    verify()
