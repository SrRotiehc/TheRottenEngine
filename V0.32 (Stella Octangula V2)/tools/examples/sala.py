"""TRE 0.32. Duas conexões locais. Mova o azul com WASD e o amarelo com as setas."""
from pathlib import Path
import sys
import tre as be

sys.path.append(str(Path(__file__).resolve().parents[1]/"networking"))
from grid_demo import create_server, wait_state
from tre_net import Client

smoke = "--smoke" in sys.argv
be.start(480,480,"Stella Octangula V2 | Sala local")
try:
    be.setFPS(60)
    servidor = be.own(create_server())
    porta = servidor.start()
    a = be.own(Client.connect(porta))
    b = be.own(Client.connect(porta))
    a.send_input({"dx":-1,"dz":0})
    b.send_input({"dx":1,"dz":0})
    def prontos(evento):
        return evento["state"]["positions"]=={str(a.id):[-1,0],str(b.id):[1,0]}
    estado = wait_state(a,prontos)["state"]
    assert wait_state(b,prontos)["state"]==estado
    jogadores = be.loadHud("circle",size=(12,12))
    while be.running() and not be.keyPressed("escape"):
        for cliente,teclas in ((a,("a","d","w","s")),(b,("left","right","up","down"))):
            for tecla,(dx,dz) in zip(teclas,((-1,0),(1,0),(0,-1),(0,1))):
                if be.keyPressed(tecla):
                    cliente.send_input({"dx":dx,"dz":dz})
            for evento in cliente.poll():
                if cliente is a and evento["type"]=="state":
                    estado=evento["state"]
        pontos = [estado["positions"][str(c.id)] for c in (a,b)]
        jogadores.renderInstances([(234+x*14,234+y*14) for x,y in pontos],
                                   colors=[(79,183,255),(255,198,83)])
        be.flip()
        if smoke:
            break
finally:
    be.quit()
