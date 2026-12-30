# Stella Octangula V2 · Mouse 3D, materiais e multiplayer

[Projetos e gameplay](STELLA_GAMEPLAY.pt-BR.md) · [Frame Gen](STELLA_V2.pt-BR.md) · [Referência](../REFERENCE.md)

Na pasta da V0.32, abra um terminal por processo e prepare o caminho do módulo em cada um. No Linux x86-64 execute `export PYTHONPATH="$PWD/Compilations"`. No PowerShell x64 use `$env:PYTHONPATH = "$PWD\Compilations"` e troque `python3` por `python`. Para ARM64 use a subpasta `arm64`. Verifique a revisão local com `python3 -c "import tre; print(tre.__file__, tre.pick3D, tre.startServer)"`. O número 0.32 também aparece em compilações anteriores.

## Clicar e arrastar

Execute `python3 tools/examples/picking/main.py`. Passe o mouse sobre os objetos, clique para alternar metal e arraste para mover. R alterna raster e RT. [Código completo](../tools/examples/picking/main.py).

```python
import tre as be

be.start(960, 540)
be.setMouseCap(False)
caixa = be.loadModel("cube", pos=(0, 0, -4))
mouse = be.mouse3D([caixa], drag=True)
while be.running():
    evento = mouse.update()
    if evento["click"] is caixa:
        caixa.rotate(0, 30, 0)
    caixa.color((255, 170, 70) if mouse.hover is caixa else (90, 190, 255))
    caixa.render()
    be.flip()
be.quit()
```

- `be.pick3D([a,b])` devolve `(modelo, distância, ponto_xyz)` ou `None`. A interseção em C++ testa os triângulos das poses atuais, frente e verso, inclusive sem física. Use uma lista de candidatos curta em cenas grandes. A malha define a área. Buracos de textura, pixels transparentes, deformações de shader, LOD visual, billboards e objetos fora da lista não participam do teste.
- `be.pick3D(mask=1, distance=15)` consulta os colisores da física. A máscara só vale nessa variante. Para mirar pelo centro use `xy=(largura/2, altura/2)` com as dimensões de `be.resolution()`. A origem é o canto superior esquerdo. A projeção considera zoom, rotação, tremor e os planos de recorte.
- Crie o controlador uma vez. O dicionário de `update()` expõe `hit`, `hover`, `enter`, `leave`, `press`, `release`, `click` e `drag`. Um movimento acima de dois pixels inicia o arraste. A posição sugerida preserva o ponto de pega no plano da câmera inicial. Com `drag=False` aplique a posição pelo controlador de física do jogo. `mouse.held` indica o modelo capturado. `update(blocked=True)` impede cliques sob o menu e cancela a captura.

## Materiais e raios

```python
be.setPBR(caixa, metallic=.7, roughness=.28, occlusion=1.)
caixa.material(emission=.08)
be.setPostEffects(hdr=True, exposure=1.15)
be.setRayTracing(True, mode="hybrid", backend="gpu", width=960)
```

Faça essas chamadas depois de criar a janela e antes dos desenhos. Para avaliar o PBR/HDR raster primeiro, deixe o RT desligado. `setPBR` usa GGX com parâmetros em 0–1. `orm=` aceita uma textura completa da engine. Vermelho é oclusão, verde é rugosidade e azul é metalicidade. Cada canal multiplica o respectivo parâmetro, portanto use coeficientes iguais a 1 para adotar os valores do mapa. A importação automática de todos os canais glTF ainda é limitada. Para retirar o material use `be.setPBR(caixa, enabled=False)`.

O raster desktop usa um alvo RGBA16F com exposição e mapeamento de tons para saída SDR. O passe de RT entrega cor já limitada a RGBA8. Aplicar pós-processamento depois do RT não recupera altas luzes perdidas. A saída HDR10 do monitor fica fora deste pipeline.

| Recurso | Caminho disponível |
| --- | --- |
| Pose atual de modelos e animações | RT global. O motor deforma em CPU e atualiza a geometria ao mudar de pose. Malhas densas podem exigir reconstrução cara. |
| Instantâneo sem textura | `createRayScene` e `raytraceImage` capturam a pose atual. Recrie o instantâneo para mudar a pose. |
| Difusa por submaterial, recorte de alfa, normal, ORM, emissão, especular e brilho | RT global híbrido em OpenGL desktop. Até quatro combinações de textura, amostrador e limiar por lote e 32 configurações avançadas de material. Use `transparent=False` ou `alphaMode("cutout", .5)` em difusas. |
| Reflexo | Espelho com intensidade modulada por metalicidade e rugosidade. Os reflexos não têm distribuição estocástica de rugosidade. |
| Vulkan e RTX explícitos | Mantêm o caminho de ray queries para geometria compatível. Os materiais avançados exigem OpenGL. `backend="auto"` escolhe OpenGL para esses materiais. |
| Mistura aditiva, LOD, billboard, instâncias por fluxo, alfa contínuo por texel, excesso de mapas | O lote pode voltar ao raster para preservar profundidade e visibilidade. |

Depois de `flip()`, leia `be.rayTracingInfo()`. Confira `backend`, `fallback`, `fallbackIndex`, `textureSlots`, `surfaceSlots`, `geometryUpdates` e `materialUpdates`. O modo `hybrid` de RT e o modo `hybrid` de geração de quadros são independentes. Os raios entregam uma imagem de cena e não escrevem os vetores por objeto usados no raster.

## Uma partida em dois scripts

Use [server.py](../tools/examples/multiplayer/server.py) no primeiro terminal e [game.py](../tools/examples/multiplayer/game.py) no segundo. Abra outro cliente para entrar com um segundo jogador. WASD move o cubo azul. Os demais aparecem em laranja.

```bash
python3 tools/examples/multiplayer/server.py
```

```bash
python3 tools/examples/multiplayer/game.py
```

O módulo desktop inclui o transporte implementado em Python com a biblioteca padrão. O servidor dispensa janela e `be.start()`. Trabalhe com `with be.startServer(...)` e `with be.connect(...)` para garantir o encerramento. Sem argumentos ambos usam TCP em 127.0.0.1, porta 7777. Os callbacks de servidor rodam em uma thread de simulação. Mantenha chamadas de janela e OpenGL na thread principal do cliente.

| Chamada | Papel |
| --- | --- |
| `startServer(state=..., onInput=..., onJoin=..., onLeave=..., onTick=...)` | Cada callback recebe cópia do estado e devolve o novo dicionário. Devolver `None` mantém o anterior. Use `onInput(estado, jogador, mensagem)`, `onJoin(estado, jogador)`, `onLeave(estado, jogador)` e `onTick(estado, segundos)`. |
| `client.send({"x": 1, "y": 0})` | Enfileira uma entrada JSON. O exemplo limita o envio a 20 Hz. O servidor valida os comandos e calcula o deslocamento. |
| `client.poll()` e `client.snapshot()` | Consulte eventos a cada quadro e leia o estado. Os vetores 2D/3D em `positions` com IDs como strings são interpolados para outros jogadores. Use `smooth=False` para a última amostra recebida. |
| `server.status()`, `server.poll()`, `server.snapshot()` | Jogadores, desempenho, endpoint externo, eventos e cópia do estado. |

O padrão é 30 ticks/s e oito clientes. Limites de 60 ticks/s, 32 clientes, 30 entradas/s por cliente, 2.048 bytes por mensagem de entrada e 12.288 bytes de estado. O transporte negocia compressão e deltas. Para salas, matchmaking e replicação de física consulte as [ferramentas adicionais](../tools/networking/HOSTING.md).

## Testar TLS mútuo localmente

O exemplo auxiliar usa o executável OpenSSL. Gere identidades temporárias em uma pasta nova, privada, fora do repositório. No primeiro terminal execute as duas linhas abaixo e no segundo execute o cliente. Use `--player bob` na segunda janela.

```bash
python3 tools/examples/multiplayer/dev_certs.py "$HOME/tre-teste"
python3 tools/examples/multiplayer/server.py --certs "$HOME/tre-teste"
```

```bash
python3 tools/examples/multiplayer/game.py --certs "$HOME/tre-teste" --player alice --name localhost
```

As identidades de teste expiram em um dia e o certificado de servidor só inclui localhost e 127.0.0.1. Para uma rede real, use uma CA confiável, certificados próprios para cada participante, finalidade de servidor ou cliente e SAN compatível com o nome ou IP esperado. Distribua a cada participante apenas sua chave privada, seu certificado e a CA pública. Mantenha chaves privadas fora de builds, repositórios e arquivos `.tre`. mTLS autentica certificados. As permissões e contas do jogo continuam sob responsabilidade do servidor.

## Atravessamento automático de NAT

Para hospedar em uma rede sob sua administração, indique a interface IPv4 privada do servidor e habilite `nat=True`. O exemplo aceita `--host`, `--port`, `--certs` e `--nat`. Use a identidade real do servidor.

```python
tls = be.mutualTLS("server.pem", "server.key", "ca.pem", server=True)
with be.startServer(7777, host="192.168.1.20", tls=tls, nat=True) as servidor:
    print(servidor.status()["endpoint"])
    input("Enter para encerrar")
```

- Sem `nat=True` a engine não solicita abertura de porta. Para acesso fora de loopback os dois lados exigem TLS mútuo. O cliente usa `be.connect(ip, porta, tls=be.mutualTLS(cert, chave, ca), serverName=nome)`. Use o IP e a porta efetivamente retornados. O nome é conferido com o certificado do servidor.
- A engine consulta a tabela de rotas local no Linux ou Windows. Passe `gateway="192.168.1.1"` para indicar o roteador explicitamente. O NAT-PMP solicita uma porta TCP temporária, renova após metade do prazo concedido e solicita remoção ao fechar. Uma falha inicial encerra o servidor. Uma falha de renovação aparece em `natError` e a engine tenta novamente.
- É necessário suporte a NAT-PMP no roteador. O endereço retornado pode ser privado, por exemplo em NAT duplo. CGNAT, bloqueios de firewall ou outro NAT podem impedir a entrada. O mapeamento não confirma alcance externo. A versão não inclui relay, TURN ou serviço de hospedagem. A validação automatizada usa um roteador simulado em loopback.

Referências de implementação · [SSL do Python](https://docs.python.org/3/library/ssl.html) · [RFC 6886](https://www.rfc-editor.org/rfc/rfc6886.html)
