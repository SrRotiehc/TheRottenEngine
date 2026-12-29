"""Check the published files before the source build replaces them."""
import hashlib
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parents[1]
dist = root / "Compilations"
assert (dist / "LICENSE.txt").read_text(encoding="utf-8") == (root / "LICENSE").read_text(encoding="utf-8")
expected = {"tre.abi3.so", "tre.cpython-311-x86_64-linux-gnu.so",
            "tre.pyd", "tre.cp311-win_amd64.pyd", "SDL2.dll"}
manifest = (dist / "SHA256SUMS").read_text(encoding="ascii").splitlines()
assert {row.split()[1] for row in manifest} == expected
for row in manifest:
    digest, name = row.split()
    assert hashlib.sha256((dist / name).read_bytes()).hexdigest() == digest, name

sys.path.insert(0, str(dist))
import tre
import tre as be

is_311 = sys.version_info[:2] == (3, 11)
if sys.platform == "win32":
    filename = "tre.cp311-win_amd64.pyd" if is_311 else "tre.pyd"
else:
    filename = "tre.cpython-311-x86_64-linux-gnu.so" if is_311 else "tre.abi3.so"
assert tre is be and tre.__version__ == "0.30"
assert Path(tre.__file__).resolve() == (dist / filename).resolve()

# Keep the category tables and A–Z index in sync with the binary.
reference = (root.parent / "API.md").read_text(encoding="utf-8")
tables, index = reference.split("## Alphabetical index")
tables = tables.split("## Compatibility helpers")[0]
additions = (root / "API.md").read_text(encoding="utf-8")
hana_tables, hana_links = additions.split("## Alphabetical index")
tables += hana_tables
index += hana_links
owners = [tre] + [v for k, v in vars(tre).items() if not k.startswith("_") and isinstance(v, type)]
names = {f.__qualname__ for owner in owners for k, f in vars(owner).items()
         if not k.startswith("_") and callable(f) and not isinstance(f, type)}
anchors = {("tre." + name if "." not in name else name).lower()
           .replace("texturesource.", "source.").replace(".", "-") for name in names}
rows = re.findall(r'<a name="([^"]+)"></a>', tables)
links = re.findall(r'\]\(#([a-z0-9]+-[a-z0-9]+)\)', index)
assert len(names) == len(rows) == len(links)
assert set(rows) == set(links) == anchors, (anchors - set(rows), set(rows) - anchors)
print("PACKAGED_OK", sys.version.split()[0], filename, len(names))
