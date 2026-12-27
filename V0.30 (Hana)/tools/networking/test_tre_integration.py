"""Optional actual TRE renderer integration; engine and a working SDL/GL context required."""
from pathlib import Path
import subprocess
import sys
from grid_demo import create_server, wait_state
from tre_net import Client

server = create_server()
port = server.start()
try:
    with Client.connect(port) as other:
        other.send_input({"dx": 1, "dz": 0})
        wait_state(other, lambda s: s["state"]["positions"].get(str(other.id)) == [1, 0])
        p = subprocess.run([sys.executable, str(Path(__file__).with_name("tre_client.py")),
                            "--port", str(port), "--smoke"], check=True, capture_output=True,
                           text=True, timeout=15)
        assert "TRE_NETWORK_RENDER_OK" in p.stdout, p.stdout
        print(p.stdout.strip())
finally:
    server.close()
