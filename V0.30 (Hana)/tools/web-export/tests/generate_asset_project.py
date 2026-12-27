"""Create tiny original browser test assets (host test dependency: Pillow)."""
from pathlib import Path
import base64
import json
import math
import shutil
import struct
import sys
import wave
from PIL import Image

project = Path(sys.argv[1])
assets = project / "assets"
assets.mkdir(parents=True, exist_ok=False)
shutil.copyfile(Path(__file__).with_name("asset_entry.py"), project / "main.py")
Image.new("RGB", (8, 8), (245, 10, 10)).save(assets/"red.jpg", quality=100)
Image.new("RGB", (8, 8), (20, 50, 240)).save(assets/"blue.webp", lossless=True)
buffer = struct.pack("<18f3H", -1,-1,0,1,-1,0,0,1,0,0,0,1,0,0,1,0,0,1,0,1,2)+b"\0\0"
gltf = {"asset":{"version":"2.0"},"scene":0,"scenes":[{"nodes":[0]}],"nodes":[{"mesh":0}],
        "meshes":[{"primitives":[{"attributes":{"POSITION":0,"NORMAL":1},"indices":2}]}],
        "buffers":[{"byteLength":len(buffer)}],
        "bufferViews":[{"buffer":0,"byteOffset":0,"byteLength":36,"target":34962},
                       {"buffer":0,"byteOffset":36,"byteLength":36,"target":34962},
                       {"buffer":0,"byteOffset":72,"byteLength":6,"target":34963}],
        "accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3","min":[-1,-1,0],"max":[1,1,0]},
                     {"bufferView":1,"componentType":5126,"count":3,"type":"VEC3"},
                     {"bufferView":2,"componentType":5123,"count":3,"type":"SCALAR"}]}
chunk=json.dumps(gltf,separators=(",",":")).encode()
chunk+=b" "*((-len(chunk))%4)
(assets/"triangle.glb").write_bytes(struct.pack("<4sII",b"glTF",2,12+8+len(chunk)+8+len(buffer))+
    struct.pack("<I4s",len(chunk),b"JSON")+chunk+struct.pack("<I4s",len(buffer),b"BIN\0")+buffer)
gltf["buffers"][0]["uri"]="data:application/octet-stream;base64,"+base64.b64encode(buffer).decode()
(assets/"triangle.gltf").write_text(json.dumps(gltf))
with wave.open(str(assets/"test.wav"),"wb") as w:
    w.setparams((1,2,22050,0,"NONE","not compressed"))
    w.writeframes(struct.pack("<11025h",*(int(1024*math.sin(i*2*math.pi*440/22050)) for i in range(11025))))
