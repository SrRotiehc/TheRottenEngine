"""Generate private, short-lived test identities in a new directory, outside the project."""
import argparse
from pathlib import Path
import subprocess


def generate(folder):
    folder = Path(folder)
    folder.mkdir(mode=0o700)
    def run(*args):
        subprocess.run(["openssl",*args],cwd=folder,check=True,stdout=subprocess.DEVNULL)
    def request(name, *args):
        run("req","-new","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1","-nodes",
            "-keyout",name+".key","-subj","/CN="+name,*args)
    request("ca","-x509","-days","2","-out","ca.pem","-addext","basicConstraints=critical,CA:TRUE",
            "-addext","keyUsage=critical,keyCertSign,cRLSign","-addext","subjectKeyIdentifier=hash")
    for name in ("server","alice","bob"):
        request(name,"-out",name+".csr")
        purpose = "serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1" if name=="server" else "clientAuth"
        (folder/"extensions.cnf").write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
            "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\nextendedKeyUsage="+purpose+"\n")
        run("x509","-req","-in",name+".csr","-CA","ca.pem","-CAkey","ca.key","-CAcreateserial",
            "-days","1","-extfile","extensions.cnf","-out",name+".pem")
        (folder/(name+".csr")).unlink()
    (folder/"extensions.cnf").unlink()
    (folder/"ca.key").unlink()


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    generate(parser.parse_args().folder)
