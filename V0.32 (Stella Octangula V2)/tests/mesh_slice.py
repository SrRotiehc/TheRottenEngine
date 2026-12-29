"""Plane clipping creates open independent halves of static mesh geometry."""
import math
from pathlib import Path
import sys
import tempfile

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"Compilations"))
import tre as be


def verify(b=be,call=lambda f,*a,**kw:f(*a,**kw)):
    b.start(320,240,"TRE plane slice")
    try:
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            obj=folder/"square.obj"
            (folder/"square.mtl").write_text("newmtl red\nKd 1 0 0\nnewmtl green\nKd 0 1 0\n", encoding="utf-8")
            obj.write_text(
                "mtllib square.mtl\nv -1 0 0\nv 1 0 0\nv 1 1 0\nv -1 1 0\n"
                "vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nvn 0 0 1\nvn 0 1 0\n"
                "usemtl red\nf 1/1/1 2/2/2 3/3/2\n"
                "usemtl green\nf 1/1/1 3/3/2 4/4/1\n",encoding="utf-8")
            source=b.loadModel(str(obj),pos=(4,0,-5))
            original=source.vertices()
            faces=source.triangles()
            positive,negative=call(source.slicePlane,(0,0,0),(5,0,0))
            assert positive is not None and negative is not None
            assert positive is not negative and source is not positive
            assert positive.pos()==negative.pos()==source.pos()
            assert not positive.hasPhysics() and not negative.hasPhysics()
            assert len(positive.triangles())==len(negative.triangles())==3
            assert len(positive.vertices())==len(negative.vertices())==5
            assert source.vertices()==original and source.triangles()==faces
            for index,half in enumerate((positive,negative)):
                v=half.vertices()
                assert all((p[0]<=0 if index else p[0]>=0) for p in v)
                fn=folder/f"half{index}.obj"
                half.exportOBJ(str(fn))
                lines=fn.read_text(encoding="utf-8").splitlines()
                tex=[tuple(map(float,line.split()[1:])) for line in lines if line.startswith("vt ")]
                normals=[tuple(map(float,line.split()[1:])) for line in lines if line.startswith("vn ")]
                assert len(tex)==len(normals)==5
                crossing=[i for i,p in enumerate(v) if p[0]==0]
                assert len(crossing)==3
                for i in crossing:
                    assert math.isclose(tex[i][0],.5,abs_tol=1e-6)
                    assert math.isclose(normals[i][1],math.sqrt(.5),abs_tol=1e-6)
                    assert math.isclose(normals[i][2],math.sqrt(.5),abs_tol=1e-6)
                recovered=b.loadModel(str(fn))
                rebuilt=[[recovered.vertices()[i] for i in t] for t in recovered.triangles()]
                expected=[[v[i] for i in t] for t in half.triangles()]
                assert rebuilt==expected
            tangent,whole=source.slicePlane((1,0,0),(1,0,0))
            assert tangent is None and len(whole.triangles())==2
            outside,whole=source.slicePlane((3,0,0),(1,0,0))
            assert outside is None and len(whole.triangles())==2
            coplanar,empty=source.slicePlane((0,0,0),(0,0,1))
            assert empty is None and len(coplanar.triangles())==2
            positive.pos(10,0,-5)
            positive.setVertex(0,(3,0,0))
            assert negative.pos()==source.pos() and source.vertices()==original
            for args in (((0,0,0),(0,0,0)),((float("nan"),0,0),(1,0,0)),((0,0,0),(1,0,0),-1)):
                try:source.slicePlane(*args)
                except ValueError:pass
                else:raise AssertionError("invalid plane accepted")
            source.unload()
            negative.pos(0,0,-3)
            negative.render()
            b.flip()
    finally:
        b.quit()
    print("MESH_SLICE_OK")


if __name__=="__main__":
    verify()
