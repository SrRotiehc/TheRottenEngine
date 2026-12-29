"""Check an attached lab phone with an explicit serial and an unused probe package."""
import argparse
import re
import subprocess
import time
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--serial",required=True)
p.add_argument("--apk",required=True,type=Path)
p.add_argument("--gpu",choices=["Mali","Adreno"])
p.add_argument("--page-size",type=int,choices=[4096,16384])
args=p.parse_args()
def adb(*cmd):
    return subprocess.check_output(["adb","-s",args.serial,*cmd],text=True,errors="replace",timeout=150).strip()
package="org.tre.probe"
if adb("shell","pm","list","packages",package).splitlines().count("package:"+package):
    raise SystemExit("Probe already installed. Use a clean test device to avoid replacing user data.")
page=int(adb("shell","getconf","PAGE_SIZE"))
print("API",adb("shell","getprop","ro.build.version.sdk"),"page",page)
if args.page_size and page!=args.page_size:raise SystemExit("Unexpected page size")
if "Success" not in adb("install",str(args.apk.resolve(strict=True))):raise SystemExit("Installation failed")
try:
    print(adb("shell","am","start","-W","-n",package+"/.TreActivity"))
    pid=adb("shell","pidof",package+":tre")
    if not pid.isdecimal():raise SystemExit("No private game process")
    for _ in range(50):
        log=adb("logcat","-d","--pid="+pid,"-s","TREProbe")
        if "TRE_ANDROID_RENDER_OK" in log:break
        time.sleep(2)
    print(log)
    if "TRE_ANDROID_RENDER_OK" not in log:raise SystemExit("Pixel check failed")
    if args.gpu and not re.search("TRE_ANDROID_GL_CONTEXT_OK .*"+args.gpu,log,re.I):
        raise SystemExit("Requested GPU family did not render the test")
    adb("shell","input","keyevent","KEYCODE_HOME")
    time.sleep(2)
    adb("shell","am","start","-W","-n",package+"/.TreActivity")
    time.sleep(2)
    if not adb("shell","pidof",package+":tre").isdecimal():raise SystemExit("No game after resume")
finally:
    print(adb("uninstall",package))
