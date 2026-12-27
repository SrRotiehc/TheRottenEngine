"""Host-only Android packaging input tests; no SDK or project execution."""
from pathlib import Path
import sys
import tempfile
import zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools/android"))
from prepare_project import prepare,project_api
hana=ROOT/"src/Hana.py"
api=project_api(hana)
with tempfile.TemporaryDirectory() as temporary:
    root=Path(temporary)
    source=root/"trusted";source.mkdir()
    (source/"nested").mkdir()
    (source/"main.py").write_text("raise RuntimeError('the host packer must never run project code')\n")
    (source/"nested"/"asset.txt").write_text("checked asset")
    archive=root/"game.tre"
    api["packProject"](source,archive,entry="main.py")
    assert prepare(source,root/"directory",hana=hana)=="main.py"
    assert prepare(archive,root/"archive",hana=hana)=="main.py"
    assert (root/"directory/project.zip").read_bytes()==(root/"archive/project.zip").read_bytes()
    for call in (
        lambda:prepare(archive,root/"wrong",entry="other.py",hana=hana),
        lambda:prepare(archive,root/"archive",hana=hana),
    ):
        try:call()
        except (ValueError,FileExistsError):pass
        else:raise AssertionError("invalid entry or overwrite accepted")
    with zipfile.ZipFile(root/"bad.tre","w") as z:
        z.writestr("../outside","malicious")
    try:prepare(root/"bad.tre",root/"bad",hana=hana)
    except ValueError:pass
    else:raise AssertionError("unsafe project accepted")
print("ANDROID_PROJECT_INPUT_OK")
