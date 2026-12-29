"""Inspect, preview or extract a verified .tre project; never execute it."""
import argparse
import json
from pathlib import Path
import struct
import sys
import unicodedata
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from run_project import load_engine

TEXT_LIMIT=64*1024
PNG_LIMIT=4*1024*1024
PNG_DIMENSION=512
PNG_SIGNATURE=b"\x89PNG\r\n\x1a\n"


def safe_text(value, multiline=False):
    """Keep terminal/Tk previews readable without embedded control sequences."""
    return "".join(
        c if (multiline and c in "\n\t") or unicodedata.category(c) not in ("Cc","Cf","Cs")
        else ("\\u%04x" % ord(c) if ord(c)<=0xffff else "\\U%08x" % ord(c))
        for c in str(value)
    )


def print_manifest(manifest):
    files=manifest["files"]
    print(f"TRE project v{manifest['version']} | {len(files)} files | "
          f"{sum(record['size'] for record in files.values()):,} bytes")
    print("Entry: "+safe_text(manifest["entry"]))
    shown=set()
    for name,record in sorted(files.items()):
        parts=name.split("/")
        for i in range(1,len(parts)):
            directory="/".join(parts[:i])
            if directory not in shown:
                print("  "*(i-1)+safe_text(parts[i-1])+"/")
                shown.add(directory)
        marker=" [entry]" if name==manifest["entry"] else ""
        print("  "*(len(parts)-1)+safe_text(parts[-1])+marker+
              f" — {record['size']:,} bytes — sha256:{record['sha256']}")


def png_metadata(data):
    if len(data)<33 or data[:8]!=PNG_SIGNATURE or data[8:16]!=b"\x00\x00\x00\x0dIHDR":
        return None
    if zlib.crc32(data[12:29])!=struct.unpack_from(">I",data,29)[0]:
        return None
    width,height,depth,color,compression,filter_type,interlace=struct.unpack_from(">IIBBBBB",data,16)
    if not width or not height:
        return None
    return width,height,depth,color,compression,filter_type,interlace


def jpeg_metadata(data):
    """Dimensions from bounded JPEG marker headers, not a JPEG decoder."""
    if not data.startswith(b"\xff\xd8"):
        return None
    offset=2
    sof={0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf}
    while offset<len(data):
        if data[offset]!=0xff:
            return None
        while offset<len(data) and data[offset]==0xff:
            offset+=1
        if offset>=len(data):
            return None
        marker=data[offset]
        offset+=1
        if marker in (0xda,0xd9):
            return None
        if marker==0x01 or 0xd0<=marker<=0xd8:
            continue
        if offset+2>len(data):
            return None
        size=struct.unpack_from(">H",data,offset)[0]
        if size<2 or offset+size>len(data):
            return None
        if marker in sof and size>=8:
            bits,height,width=struct.unpack_from(">BHH",data,offset+2)
            if width and height:
                return width,height,bits
        offset+=size
    return None


def png_thumbnail(data):
    """Decode only a bounded 8-bit RGB/RGBA PNG subset to synthetic PPM.

    No arbitrary external codecs, interlace, large dimensions, palette,
    embedded profiles, animation or metadata processing. Tk only sees the
    generated PPM bytes, not the untrusted original PNG.
    """
    meta=png_metadata(data)
    if meta is None or len(data)>PNG_LIMIT:
        return None
    width,height,depth,color,compression,filter_type,interlace=meta
    if (width>PNG_DIMENSION or height>PNG_DIMENSION or depth!=8 or color not in (2,6) or
        compression or filter_type or interlace):
        return None
    channels=3 if color==2 else 4
    stride=width*channels
    expected=height*(stride+1)
    offset=8
    compressed=bytearray()
    seen_data=False
    after_data=False
    ended=False
    chunks=0
    while offset+12<=len(data):
        chunks+=1
        if chunks>4096:
            return None
        length=struct.unpack_from(">I",data,offset)[0]
        end=offset+12+length
        if end>len(data):
            return None
        kind=data[offset+4:offset+8]
        body=data[offset+8:end-4]
        if zlib.crc32(kind+body)!=struct.unpack_from(">I",data,end-4)[0]:
            return None
        if kind==b"IHDR":
            if offset!=8 or length!=13:
                return None
        elif kind==b"IDAT":
            if after_data:
                return None
            compressed.extend(body)
            seen_data=True
        elif kind==b"IEND":
            if length or not seen_data or end!=len(data):
                return None
            ended=True
            break
        else:
            # Do not render formats with separate transparency, animation or
            # any unknown critical chunk. Ignore harmless ancillary metadata.
            if kind in (b"tRNS",b"acTL",b"fcTL",b"fdAT") or not (kind[0]&32):
                return None
            after_data=seen_data
        offset=end
    if not ended or not compressed:
        return None
    try:
        decoder=zlib.decompressobj()
        raw=decoder.decompress(compressed,expected+1)
    except zlib.error:
        return None
    if len(raw)!=expected or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        return None

    result=bytearray(width*height*3)
    prior=bytearray(stride)
    cursor=out=0
    for y in range(height):
        method=raw[cursor]
        cursor+=1
        if method>4:
            return None
        row=bytearray(raw[cursor:cursor+stride])
        cursor+=stride
        if method:
            for i in range(stride):
                a=row[i-channels] if i>=channels else 0
                b=prior[i]
                c=prior[i-channels] if i>=channels else 0
                if method==1:
                    predictor=a
                elif method==2:
                    predictor=b
                elif method==3:
                    predictor=(a+b)//2
                else:
                    p=a+b-c
                    pa,pb,pc=abs(p-a),abs(p-b),abs(p-c)
                    predictor=a if pa<=pb and pa<=pc else b if pb<=pc else c
                row[i]=(row[i]+predictor)&255
        if channels==3:
            result[out:out+stride]=row
            out+=stride
        else:
            for x in range(width):
                i=x*4
                alpha=row[i+3]
                bg=192 if (x//8+y//8)%2 else 128
                for c in row[i:i+3]:
                    result[out]=(c*alpha+bg*(255-alpha)+127)//255
                    out+=1
        prior=row
    return f"P6\n{width} {height}\n255\n".encode("ascii")+result


def preview_file(path, image=False):
    path=Path(path)
    size=path.stat().st_size
    with path.open("rb") as stream:
        data=stream.read(TEXT_LIMIT+1)
        if data.startswith(PNG_SIGNATURE):
            meta=png_metadata(data)
            if meta is None:
                return "PNG: invalid or incomplete header",None
            width,height,depth,color,*_=meta
            description=f"PNG • {width} × {height} • {depth}-bit channels • color type {color} • {size:,} bytes"
            picture=None
            if image and size<=PNG_LIMIT and width<=PNG_DIMENSION and height<=PNG_DIMENSION:
                stream.seek(0)
                picture=png_thumbnail(stream.read(PNG_LIMIT+1))
            if image and picture is None:
                description+="\nOnly small, non-interlaced 8-bit RGB/RGBA PNGs can be displayed. Metadata only."
            return description,picture
        if data.startswith(b"\xff\xd8"):
            meta=jpeg_metadata(data)
            description=f"JPEG • {size:,} bytes"
            if meta:
                width,height,bits=meta
                description+=f" • {width} × {height} • {bits}-bit samples"
            else:
                description+=" • dimensions unavailable in bounded header"
            return description+"\nMetadata only; no JPEG decoding.",None
    truncated=len(data)>TEXT_LIMIT
    sample=data[:TEXT_LIMIT]
    if b"\x00" not in sample:
        import codecs
        try:
            text=codecs.getincrementaldecoder("utf-8")().decode(sample,final=not truncated)
        except UnicodeError:
            pass
        else:
            if truncated:
                text+="\n[Preview truncated at 64 KiB.]"
            return f"UTF-8 text • {size:,} bytes\n\n"+safe_text(text,multiline=True),None
    return f"Binary file • {size:,} bytes\nFirst {min(len(sample),64)} bytes:\n"+sample[:64].hex(" "),None


def build_gui(engine, initial=None):
    # Optional dependency: native Tk support is not necessary for the CLI.
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk
    try:
        root=tk.Tk()
    except tk.TclError as error:
        raise RuntimeError("Tk GUI requires a local display. Use inspect/extract/preview in the terminal.") from error
    root.title("TRE Project Inspector")
    root.geometry("1000x650")
    root.minsize(720,420)
    top=ttk.Frame(root,padding=10)
    top.pack(fill="x")
    status=tk.StringVar(value="Choose a .tre project. No project code will run.")
    state={"archive":None,"manifest":None,"project":None,"items":{},"photo":None,"stamp":None}
    footer=ttk.Label(root,textvariable=status,padding=10,wraplength=900)
    footer.pack(side="bottom",fill="x")
    panes=ttk.Panedwindow(root,orient="horizontal")
    panes.pack(fill="both",expand=True,padx=10,pady=(0,4))
    left=ttk.Frame(panes)
    right=ttk.Frame(panes,padding=8)
    panes.add(left,weight=3)
    panes.add(right,weight=2)
    tree=ttk.Treeview(left,columns=("size","hash"),show="tree headings",selectmode="browse")
    tree.heading("#0",text="Project files")
    tree.heading("size",text="Bytes")
    tree.heading("hash",text="SHA-256 (prefix)")
    tree.column("#0",width=260,minwidth=160)
    tree.column("size",width=85,minwidth=75,anchor="e")
    tree.column("hash",width=125,minwidth=100)
    tree.grid(row=0,column=0,sticky="nsew")
    vertical=ttk.Scrollbar(left,orient="vertical",command=tree.yview)
    vertical.grid(row=0,column=1,sticky="ns")
    tree.configure(yscrollcommand=vertical.set)
    horizontal=ttk.Scrollbar(left,orient="horizontal",command=tree.xview)
    horizontal.grid(row=1,column=0,sticky="ew")
    tree.configure(xscrollcommand=horizontal.set)
    left.rowconfigure(0,weight=1)
    left.columnconfigure(0,weight=1)
    details=tk.Text(right,wrap="word",height=10,relief="flat",state="disabled")
    details.grid(row=0,column=0,sticky="nsew")
    detail_scroll=ttk.Scrollbar(right,orient="vertical",command=details.yview)
    detail_scroll.grid(row=0,column=1,sticky="ns")
    details.configure(yscrollcommand=detail_scroll.set)
    photo_label=ttk.Label(right,anchor="center")
    photo_label.grid(row=1,column=0,columnspan=2,sticky="ew")
    right.rowconfigure(0,weight=1)
    right.columnconfigure(0,weight=1)

    def show(text, picture=None):
        details.configure(state="normal")
        details.delete("1.0","end")
        details.insert("1.0",text)
        details.configure(state="disabled")
        state["photo"]=None
        photo_label.configure(image="")
        if picture is not None:
            try:
                state["photo"]=tk.PhotoImage(data=picture,format="PPM")
                photo_label.configure(image=state["photo"])
            except tk.TclError:
                details.configure(state="normal")
                details.insert("end","\nImage display is unavailable in this Tk build.")
                details.configure(state="disabled")

    def close_project():
        if state["project"] is not None:
            state["project"].close()
            state["project"]=None

    def stamp(path):
        stat=path.stat()
        return stat.st_size,stat.st_mtime_ns

    def check_current():
        if stamp(state["archive"])!=state["stamp"]:
            raise RuntimeError("Archive changed on disk. Reopen it before preview or extraction.")

    def open_archive(path):
        status.set("Verifying the archive (no code execution)…")
        root.update_idletasks()
        try:
            path=Path(path).resolve(strict=True)
            before=stamp(path)
            manifest=engine.projectInfo(path)
            if stamp(path)!=before:
                raise RuntimeError("Archive changed during verification. Reopen it.")
            close_project()
        except (OSError,ValueError,RuntimeError) as error:
            status.set("Could not open project.")
            messagebox.showerror("TRE archive error",safe_text(error,multiline=True),parent=root)
            return
        state.update(archive=path,manifest=manifest,items={},stamp=before)
        tree.delete(*tree.get_children())
        folders={}
        for name,record in sorted(manifest["files"].items()):
            parent=""
            parts=name.split("/")
            for i in range(1,len(parts)):
                key="/".join(parts[:i])
                if key not in folders:
                    folders[key]=tree.insert(parent,"end",text=safe_text(parts[i-1])+"/",open=True)
                parent=folders[key]
            label=safe_text(parts[-1])+(" [entry]" if name==manifest["entry"] else "")
            item=tree.insert(parent,"end",text=label,values=(f"{record['size']:,}",record["sha256"][:12]+"…"))
            state["items"][item]=name
        status.set(f"{safe_text(path.name)} — {len(manifest['files'])} verified files — entry: {safe_text(manifest['entry'])}")
        show("Select a file to see metadata, then choose Preview selected.\n"
             "Nothing in this project has been executed.")

    def choose():
        path=filedialog.askopenfilename(parent=root,title="Open TRE archive",filetypes=[("TRE projects","*.tre")])
        if path:
            open_archive(path)

    def selected():
        selection=tree.selection()
        return state["items"].get(selection[0]) if selection else None

    def metadata(name):
        record=state["manifest"]["files"][name]
        return safe_text(name)+f"\n{record['size']:,} bytes\nSHA-256: {record['sha256']}\n"

    def selection_changed(_event):
        name=selected()
        if name:
            show(metadata(name))

    def preview():
        name=selected()
        if not name:
            return
        try:
            check_current()
            if state["project"] is None:
                status.set("Preparing verified preview files…")
                root.update_idletasks()
                state["project"]=engine.openProject(state["archive"])
            description,picture=preview_file(state["project"].asset(name),image=True)
            show(metadata(name)+"\n"+description,picture)
            status.set("Bounded preview; no project code was executed.")
        except (OSError,ValueError,RuntimeError) as error:
            messagebox.showerror("Preview error",safe_text(error,multiline=True),parent=root)

    def extract():
        if state["archive"] is None:
            return
        parent=filedialog.askdirectory(parent=root,title="Select parent directory for new extraction folder",mustexist=True)
        if not parent:
            return
        name=simpledialog.askstring("Extract TRE project","Name of the new extraction folder:",
                                    initialvalue=state["archive"].stem,parent=root)
        if not name:
            return
        if name in (".","..") or any(c in name for c in "/\\:\0"):
            messagebox.showerror("Invalid folder","Provide a single new folder name.",parent=root)
            return
        status.set("Verifying and extracting to a new folder…")
        root.update_idletasks()
        try:
            check_current()
            destination=engine.extractProject(state["archive"],Path(parent)/name)
            status.set("Extracted: "+safe_text(destination))
            messagebox.showinfo("Extraction complete",safe_text(destination),parent=root)
        except (OSError,ValueError,RuntimeError) as error:
            status.set("Extraction failed. Existing destinations were not replaced.")
            messagebox.showerror("Extraction error",safe_text(error,multiline=True),parent=root)

    def close():
        try:
            close_project()
        finally:
            root.destroy()

    ttk.Button(top,text="Open .tre…",command=choose).pack(side="left",padx=(0,8))
    preview_button=ttk.Button(top,text="Preview selected",command=preview)
    preview_button.pack(side="left",padx=(0,8))
    ttk.Button(top,text="Extract to new folder…",command=extract).pack(side="left")
    tree.bind("<<TreeviewSelect>>",selection_changed)
    root.protocol("WM_DELETE_WINDOW",close)
    if initial:
        root.after_idle(lambda:open_archive(initial))
    return root,{"tree":tree,"state":state,"details":details,"preview":preview_button,"close":close}


def gui(engine, initial=None):
    root,_=build_gui(engine,initial)
    root.mainloop()


def main():
    # Redirected Windows consoles may not encode every Unicode filename.
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path,default=ROOT/"Compilations",help="Trusted host Hana compilation")
    commands=parser.add_subparsers(dest="command",required=True)
    inspect=commands.add_parser("inspect",help="Verify then show file tree, sizes and hashes")
    inspect.add_argument("archive",type=Path)
    inspect.add_argument("--json",action="store_true")
    extract=commands.add_parser("extract",help="Verify and extract to a new persistent folder")
    extract.add_argument("archive",type=Path)
    extract.add_argument("destination",type=Path)
    preview=commands.add_parser("preview",help="Show bounded UTF-8 text or image/binary metadata")
    preview.add_argument("archive",type=Path)
    preview.add_argument("member")
    window=commands.add_parser("gui",help="Open optional local Tk project browser")
    window.add_argument("archive",type=Path,nargs="?")
    args=parser.parse_args()
    try:
        engine=load_engine(args.engine)
        if args.command=="inspect":
            manifest=engine.projectInfo(args.archive)
            if args.json:
                print(json.dumps(manifest,indent=2,ensure_ascii=True))
            else:
                print_manifest(manifest)
        elif args.command=="extract":
            if not callable(getattr(engine,"extractProject",None)):
                raise RuntimeError("This Hana module lacks persistent extraction; use an updated compilation.")
            print(safe_text(engine.extractProject(args.archive,args.destination)))
        elif args.command=="preview":
            with engine.openProject(args.archive) as project:
                description,_=preview_file(project.asset(args.member))
                print(description)
        else:
            if not callable(getattr(engine,"extractProject",None)):
                raise RuntimeError("This Hana module lacks persistent extraction; use an updated compilation.")
            gui(engine,args.archive)
    except ImportError as error:
        parser.exit(2,"TRE project inspector: "+safe_text(error)+
                    "\nTk is optional; use inspect/extract/preview if unavailable.\n")
    except (OSError,ValueError,RuntimeError) as error:
        parser.exit(2,"TRE project inspector: "+safe_text(error,multiline=True)+"\n")


if __name__=="__main__":
    main()
