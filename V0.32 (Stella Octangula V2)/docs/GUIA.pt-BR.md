# TheRottenEngine V0.32 · Stella Octangula V2 em português

[Múltiplos scripts, exemplos e Frame Gen da V0.32](STELLA_V2.pt-BR.md) · [Jogabilidade e recursos gráficos](STELLA_GAMEPLAY.pt-BR.md) · [Mouse 3D, PBR, RT e multiplayer](STELLA_3D_REDE.pt-BR.md) · [Migração da V0.31](HANA_V2.pt-BR.md)

**Nunca usou a TRE?** Comece pelo [guia simplificado de primeiros passos](PRIMEIROS_PASSOS.pt-BR.md).

[Instalação](#instalação) · [Teclado](#teclado) · [Soma gradual](#soma-gradual) · [Jogo 2D](#jogo-2d) · [Física 3D](#física-3d) · [Câmera e mira](#câmera-e-mira) · [Sprites e texturas](#sprites-e-texturas) · [Salvamento](#salvamento) · [Upscaling e Frame Gen](#upscaling-e-frame-gen) · [Ray tracing e multiplayer](#ray-tracing-e-multiplayer) · [Diagnóstico](#diagnóstico) · [API completa](../REFERENCE.md)

## Instalação

Escolha o módulo de acordo com o sistema, a arquitetura **do Python** e sua versão. Use o CPython de 64 bits convencional com GIL. Para conferir o interpretador, execute `python -c "import sys, platform; print(sys.version, platform.machine())"` no mesmo ambiente que vai executar o jogo.

| Plataforma | Python 3.11 | Python 3.12 a 3.15 |
| --- | --- | --- |
| [Linux x86_64](../Compilations/) | `tre.cpython-311-x86_64-linux-gnu.so` | `tre.abi3.so` |
| [Windows x64](../Compilations/) | `tre.cp311-win_amd64.pyd` | `tre.pyd` |
| [Linux ARM64](../Compilations/arm64/) | `tre.cpython-311-aarch64-linux-gnu.so` | `tre.abi3.so` |
| [Windows ARM64](../Compilations/arm64/) | `tre.cp311-win_arm64.pyd` | `tre.pyd` |

Coloque o módulo ao lado de `jogo.py`. No Windows, inclua a `SDL2.dll` da mesma pasta e instale o runtime do Visual C++ da arquitetura escolhida. No Linux, use SDL2 2.0.16 ou mais recente e zlib. O desktop precisa de OpenGL 3.3 Core. Para Android, siga as [instruções de exportação](../README.md#android-apk-aab-and-xapk-export). O pacote inclui o próprio Python.

Cada exemplo abaixo é independente. Salve o bloco em `jogo.py` e execute `python jogo.py`. Se usar `import tre as be`, use `be.` no lugar de `tre.`. O nome do arquivo do jogo deve ser diferente de `tre.py`.

## Teclado

[Veja os 226 nomes do catálogo](INPUT.md#complete-catalog). Passe uma string por chamada. Nas teclas físicas, o nome indica a posição de referência do teclado americano. Em um ABNT2, o caractere impresso pode ser diferente.

| Ação | Exemplo | Resultado |
| --- | --- | --- |
| Andar enquanto segura W | `tre.keyDown("W")` | Verdadeiro enquanto a tecla estiver abaixada |
| Pular uma vez | `tre.keyPressed("Space")` | Verdadeiro no quadro em que a pressão foi detectada |
| Confirmar | `tre.keyPressed("Return")` | Enter principal |
| Confirmar pelo teclado numérico | `tre.keyPressed("Keypad Enter")` | Enter do teclado numérico |
| Voltar | `tre.keyPressed("Escape")` | Esc |
| Correr | `tre.keyDown("Left Shift") or tre.keyDown("Right Shift")` | Qualquer um dos dois Shift |
| Atalho Ctrl + S | `(tre.keyDown("Left Ctrl") or tre.keyDown("Right Ctrl")) and tre.keyPressed("S")` | Ctrl segurado e uma nova pressão de S |
| Navegar | `"Up"`, `"Down"`, `"Left"`, `"Right"` | Setas |
| Usar a fileira numérica | `"0"` a `"9"` | Diferente de `"Keypad 0"` a `"Keypad 9"` |
| Usar funções | `"F1"` a `"F24"` | F11 já alterna a tela cheia, assim como Alt + Return |

`"Enter"`, `"Esc"` e `"Ctrl"` isolados geram `ValueError` na configuração testada. As consultas não consomem a pressão. Duas chamadas a `keyPressed("Space")` no mesmo quadro leem o mesmo estado. `flip()` atualiza a entrada para a próxima iteração.

**Tecla de menu de contexto.** A SDL pode usar nomes diferentes dependendo do sistema e do ambiente gráfico. No teste com Ubuntu 24.04, X11 e SDL 2.30.0, `"Application"` gerou `ValueError`. No teste sem tela com SDL 2.32.4, `"Application"` e `"Menu"` representaram posições distintas. Depois de `tre.start()`, valide o nome com `tre.keyPressed()`, ofereça `"Menu"` como alternativa e mantenha um atalho como F10. Veja a [função de remapeamento](INPUT.md#remapping-and-chords).

## Soma gradual

`be.gradualAdd(255, 85)` cria uma função que começa em zero, soma 85 unidades por segundo de jogo e para em 255 depois de três segundos. Crie a função **antes do laço**. Se você a criar a cada quadro, ela sempre voltará ao zero.

```python
import tre as be

be.start(640, 360, "Soma gradual")
try:
    be.setFPS(60)
    brilho = be.gradualAdd(255, 85)
    while be.running() and not be.keyPressed("Escape"):
        if be.keyPressed("R"):
            brilho = be.gradualAdd(255, 85)
        valor = round(brilho())
        be.windowColor((valor, valor, valor))
        be.flip()
finally:
    be.quit()
```

A tela vai do preto ao branco. Aperte R para recomeçar. `brilho()` devolve o total atual e pode ser lido várias vezes no mesmo quadro. Para somar a uma variável existente, use `pontos += ganho(increment=True)`. Se `pontos` começar em 30 e `ganho = be.gradualAdd(10, 2)`, a soma termina em 40 após cinco segundos. A leitura incremental consome apenas a diferença desde a última leitura incremental. Depois do fim, devolve zero.

A velocidade deve ser positiva. Um primeiro valor negativo faz a contagem descer. `be.pause(True)` pausa a contagem e `be.timeScale()` controla a passagem do tempo. A engine já considera o tempo entre os quadros.

## Jogo 2D

Mova o círculo com WASD ou as setas. Toque no quadrado para marcar um ponto. O título mostra o placar. P pausa e retoma, R reinicia e Esc fecha. A normalização da direção evita acelerar na diagonal.

```python
import math
import random
import tre

tre.start(800, 450, "Pontos 0")
try:
    tre.setFPS(120)
    player = tre.loadHud("circle", size=(32, 32), color=(100, 215, 255))
    goal = tre.loadHud("square", size=(24, 24), color=(255, 194, 80))
    x, y, points = 400.0, 225.0, 0
    gx, gy = 640, 225
    while tre.running() and not tre.keyPressed("Escape"):
        if tre.keyPressed("P"):
            tre.pause(not tre.isPaused())
        if tre.keyPressed("R"):
            x, y, points = 400.0, 225.0, 0
            gx, gy = 640, 225
            tre.windowTitle("Pontos 0")
        if not tre.isPaused():
            down = tre.keyDown
            dx = (down("D") or down("Right")) - (down("A") or down("Left"))
            dy = (down("S") or down("Down")) - (down("W") or down("Up"))
            step = 240 * tre.deltaTime() / max(1, math.hypot(dx, dy))
            w, h = tre.resolution()
            x = max(16, min(w - 16, x + dx * step))
            y = max(16, min(h - 16, y + dy * step))
            near_x = max(abs(x - gx) - 12, 0)
            near_y = max(abs(y - gy) - 12, 0)
            if near_x ** 2 + near_y ** 2 <= 16 ** 2:
                points += 1
                tre.windowTitle(f"Pontos {points}")
                while True:
                    gx, gy = random.randint(12, w - 12), random.randint(12, h - 12)
                    if math.hypot(x - gx, y - gy) > 50:
                        break
        goal.pos(gx - 12, gy - 12)
        player.pos(x - 16, y - 16)
        goal.render()
        player.render()
        tre.flip()
finally:
    tre.quit()
```

As posições do exemplo representam o centro dos objetos. `hud.pos()` usa o canto superior esquerdo. Por isso o código subtrai metade de cada tamanho na hora de desenhar. O teste de contato calcula a distância do centro do círculo ao ponto mais próximo do quadrado.

## Física 3D

O mundo 3D usa Y positivo para cima. A câmera inicial fica em `(0, 0, 5)` e olha para Z negativo. O exemplo cria um piso e uma bola. Use A e D para conduzir a bola e Espaço para saltar. R reposiciona a bola. O piso permanece em uma variável durante todo o jogo.

```python
import tre

tre.start(960, 540, "Física 3D")
try:
    tre.setFPS(120)
    floor = tre.loadModel("cube", pos=(0, -1.25, 0), scale=(8, 0.5, 4))
    floor.addPhysics("static")
    ball = tre.loadSphere(radius=0.4, pos=(0, 0.5, 0), color=(255, 150, 55))
    ball.addPhysics("dynamic", mass=1, friction=0.6)
    while tre.running() and not tre.keyPressed("Escape"):
        if tre.keyPressed("R") or ball.pos()[1] < -6:
            ball.pos(0, 0.5, 0)
            ball.velocity(0, 0, 0)
            ball.angularVelocity(0, 0, 0)
        axis = tre.keyDown("D") - tre.keyDown("A")
        vy = ball.velocity()[1]
        ball.velocity(3 * axis, vy, 0)
        if tre.keyPressed("Space") and ball.isGrounded():
            ball.applyImpulse((0, 5, 0))
        floor.render()
        ball.render()
        tre.flip()
finally:
    tre.quit()
```

| Operação | Unidade e uso |
| --- | --- |
| `model.move(x=3, local=False, perSecond=True)` | Desloca três unidades por segundo no eixo X do mundo. A função aplica o tempo uma vez. Use em movimentos diretos, pois um salto de posição pode atravessar obstáculos. |
| `model.velocity(3, vy, 0)` | Define a velocidade em unidades por segundo. Preservar `vy` mantém a gravidade e o salto. |
| `model.rotate(y=90 * tre.deltaTime())` | Soma o ângulo deste quadro. O exemplo usa 90 graus por segundo. |
| `model.onCollisionEnter()` | Retorna e esvazia a lista de novas colisões. A primeira consulta inicia o rastreamento e inclui sobreposições existentes. |
| `model.onCollisionStay()` e `model.onCollisionExit()` | Retornam contatos mantidos ou encerrados. Consulte a cada passo de simulação. |

Um corpo com `sensor=True` detecta sobreposições sem empurrar os demais. Em um modelo preso por `attachTo()`, use física estática ou cinemática. Para a física 2D, as posições são em pixels e Y positivo aponta para baixo.

## Câmera e mira

Neste exemplo, a câmera treme com Espaço. O marcador acompanha o alvo na tela durante o efeito. O clique esquerdo testa a mira central usando a orientação lógica da câmera. Clique com o botão direito para aproximar ou afastar.

```python
import tre

tre.start(960, 540, "Mira")
try:
    tre.setFPS(120)
    target = tre.loadModel("cube", color=(70, 180, 255))
    target.addPhysics("static")
    dot = tre.loadHud("circle", size=(10, 10), color=(255, 255, 255))
    zoomed = False
    while tre.running() and not tre.keyPressed("Escape"):
        cam = tre.camera
        if tre.keyPressed("Space"):
            cam.shake(0.2, 0.4)
        if tre.mouseBTPressed("right"):
            zoomed = not zoomed
            cam.zoom(1.5 if zoomed else 1.0)
        if tre.mouseBTPressed("left"):
            hit = tre.raycast(cam.pos(), cam.forward(), 100)
            if hit is not None:
                model, distance, point = hit
                model.color((255, 120, 65))
        target.render()
        screen = cam.worldToScreen(target.pos())
        if screen is not None:
            x, y, depth = screen
            w, h = tre.resolution()
            if 0 <= x < w and 0 <= y < h:
                dot.pos(x - 5, y - 5)
                dot.render()
        tre.flip()
finally:
    tre.quit()
```

`worldToScreen()` retorna `None` atrás da câmera. Na frente, a profundidade é medida ao longo do eixo da visão. Para desfazer a projeção, use `cam.screenToWorld((x, y), depth)`. Passe `shake=False` nas duas funções para ignorar o tremor. Para uma mira que segue o mouse, consulte `mousePosXY()` e descarte posições nas barras pretas. Para girar a câmera, `mousePos()` fornece deslocamentos relativos já acumulados no quadro.

## Sprites e texturas

Uma folha com quatro colunas e duas linhas contém oito quadros, de 0 a 7, da esquerda para a direita e de cima para baixo. `margin` é a margem externa e `spacing` é o intervalo entre células, em pixels. A divisão deve caber exatamente nas dimensões da imagem.

Este exemplo gera quatro pixels coloridos em memória. As duas primeiras cores formam uma linha da folha. O HUD exibe os quatro quadros a cada segundo. Espaço alterna a textura do cubo sem recriar o corpo.

```python
import tre

tre.start(800, 450, "Sprite sheet")
try:
    tre.setFPS(60)
    pixels = bytes([255, 72, 60, 255, 60, 195, 255, 255,
                    245, 215, 55, 255, 100, 220, 100, 255])
    texture = tre.createTexture(2, 2, pixels)
    sheet = tre.spriteSheet(texture, 2, 2)
    icon = sheet.sprite(0, pos=(24, 24), size=(64, 64))
    clip = sheet.play(icon, frames=[0, 1, 2, 3], fps=4, loop=True)
    cube = tre.loadModel("cube", smooth=False)
    cube.addPhysics("static")
    enabled = False
    while tre.running() and not tre.keyPressed("Escape"):
        if tre.keyPressed("Space"):
            enabled = not enabled
            cube.texture(texture if enabled else None)
        cube.rotate(y=35 * tre.deltaTime())
        cube.render()
        icon.render()
        tre.flip()
finally:
    tre.quit()
```

Para usar uma imagem externa, substitua a criação da textura por `texture = tre.loadTexture("sprites.png")` e ajuste a grade. `cube.texture(None)` restaura o material original. Para mudar várias propriedades de uma vez, use `cube.material(color=(255, 200, 140), lit=True, opacity=1)`.

## Salvamento

O exemplo cria uma pasta temporária, grava e lê um JSON e remove a pasta ao terminar. Em um jogo instalado, escolha um diretório persistente com permissão de escrita, como o retornado por `tre.appDirectory("meujogo", create=True)`.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
import tre

with TemporaryDirectory() as folder:
    path = Path(folder) / "progresso.json"
    tre.saveGame(path, {"fase": 2, "chaves": ["azul", "verde"]})
    progress = tre.loadGame(path)
    assert progress["fase"] == 2
```

Use chaves de texto únicas. `1` e `"1"` viram o mesmo nome no JSON. A engine recusa a colisão antes de substituir o save anterior. A pasta pai deve existir. Consulte os [códigos de erro](../API.md#error-codes) para distinguir argumentos inválidos, recursos ausentes e falhas de leitura ou escrita.

## Upscaling e Frame Gen

A V0.32 adiciona os modos `pyramid`, `cascade` e [`hybrid` no desktop](STELLA_GAMEPLAY.pt-BR.md) e os multiplicadores 2×, 3× e 4×. Para começar, use `be.setFPS(60)` e `be.setFrameInterpolation(True, mode="flow", multiplier=2)`. Veja [como medir o ganho e escolher o modo](STELLA_V2.pt-BR.md#frame-gen).

O upscaling reduz a quantidade de pixels renderizados e reconstrói a imagem na resolução de saída. Por exemplo, para uma janela de 1920 × 1080 no desktop, adicione após `be.start(...)`:

```python
be.setResolution(1280, 720)
be.setUpscaling("temporal")
```

Escolha o modo com `be.setUpscaling(modo)`:

| Modo | Uso |
| --- | --- |
| `bilinear` | Filtro padrão. |
| `nearest` | Pixel art, sem suavização. |
| `fast` | Filtro espacial de quatro amostras. |
| `adaptive` | Filtro espacial com nitidez ajustável. |
| `temporal` | Reconstrução que aproveita quadros anteriores e estima movimento. |

A resolução interna precisa ser menor que a saída para que haja ampliação. Para ativar o Frame Gen (geração de quadros) de forma independente, chame:

```python
be.setFrameInterpolation(True, mode="flow")
```

O modo `flow` estima o movimento local e, por padrão, apresenta um quadro intermediário. Os modos `blend` e `guarded` são mais simples. Para movimentos rápidos, compare `pyramid` e `cascade`. O `cascade` reutiliza trajetórias por bloco entre os quadros extras. Em jogos 3D no desktop, teste também `hybrid` para usar o movimento dos objetos e separar o HUD. Não é necessário alterar as chamadas de `render()` ou `flip()`.

Para retornar à resolução nativa e aos filtros padrão:

```python
be.setFrameInterpolation(False)
be.setUpscaling()
be.setResolution()
```

Altere essas configurações antes de desenhar o quadro. Os algoritmos são próprios da TRE, sem DLSS, FSR ou modelo de IA. O ganho de desempenho depende da cena e da GPU; a geração de quadros pode aumentar a latência ou produzir rastros, e não aumenta a frequência da física ou da leitura de entradas.

- [Exemplo da bola](../tools/examples/bola.py): **U** alterna upscaling, **F** alterna Frame Gen e **R** alterna ray tracing.
- [Guia técnico: histórico temporal, nitidez e cortes de câmera](HANA_V2.pt-BR.md#upscaling-temporal-e-frame-gen).
- [API de upscaling](../REFERENCE.md#tre-setupscaling) e [API de Frame Gen](../REFERENCE.md#tre-setframeinterpolation).

## Ray tracing e multiplayer

Use a compilação da V0.32. Abra o terminal na pasta `V0.32 (Stella Octangula V2)` e deixe o módulo acessível ao Python. Em Linux x86_64, use `export PYTHONPATH="$PWD/Compilations"`. No PowerShell x64, use `$env:PYTHONPATH = "$PWD\Compilations"`. Para ARM64, troque a pasta por `Compilations/arm64`.

[Clique e arraste em 3D, RT animado, PBR/HDR e multiplayer integrado](STELLA_3D_REDE.pt-BR.md)

### Ativar o ray tracing no jogo inteiro

Após `be.start(...)`, chame `be.setRayTracing(True)` uma vez. Mantenha as chamadas de `render()` e `flip()` do seu jogo. Com a câmera já posicionada, você pode alternar com **R** e mudar a luz com **L**.

```python
import tre as be

be.start(960, 540, "Bola", True)
try:
    be.camera.pos(0, 5.5, 8)
    be.camera.pitch(30)
    piso = be.loadModel("plane", scale=5, rotation=(90, 45, 0))
    bola = be.loadModel("sphere", pos=(0, .5, 0), color=(255, 110, 55))
    rt = True
    be.setRayTracing(rt)
    while be.running() and not be.keyPressed("Escape"):
        if be.keyPressed("R"):
            rt = not rt
            be.setRayTracing(rt)
        if be.keyPressed("L"):
            be.lighting.sunColor((255, 140, 75))
            be.lighting.intensity(1.6)
        piso.render()
        bola.render()
        be.flip()
finally:
    be.quit()
```

Você pode testar o [exemplo da bola com física](../tools/graphics-feasibility/ball.py) com `python tools/graphics-feasibility/ball.py`. Mova a bola com WASD e pule com espaço.

O modo global acompanha a física, a câmera e a resolução ao usar F11. Os raios usam a resolução da área de desenho por padrão. Para reduzir só o custo dos raios, use `be.setRayTracing(True, width=1280)`. O HUD continua na resolução da área de desenho. Remova a antiga chamada manual de `scene.renderTexture` e o HUD que mostrava essa imagem.

Use `be.lighting.direction(-1, 1, .5)`, `be.lighting.ambient(.4)`, `be.lighting.exposure(1)` e `be.lighting.shadows(True)` antes do primeiro desenho do quadro. As cores de `sunColor`, `skyColor` e `groundColor` são tuplas RGB de 0 a 255. Uma luz de objeto criada com `modelo.light(...)` continua ativa nos dois modos. Para ajustar os reflexos sem alterar a iluminação, use `piso.reflectivity(.3)`.

Consulte `be.rayTracingInfo()` depois de `be.flip()`. O campo `backend` mostra o caminho usado. Se houver uma textura ou outro material incompatível, a engine desenha o lote inteiro em raster e informa o motivo em `fallback`. [Limites e desempenho](REALTIME.md#global-ray-tracing).

### Renderização manual em tempo real

Execute `python tools/graphics-feasibility/realtime.py`. Pressione **F11** para alternar a tela cheia. A tecla **1** usa a resolução da janela, **2** usa 640 pixels de largura e **3** usa 1280. A altura acompanha a proporção da janela. O título mostra o dispositivo, a resolução dos raios e o tamanho da área de desenho.

Para exigir uma GPU NVIDIA RTX e abrir em tela cheia, use `python tools/graphics-feasibility/realtime.py --backend rtx --fullscreen`. Para fixar a resolução dos raios, adicione `--width 1280 --height 720`. A opção `--backend gpu` usa OpenGL e mantém a imagem na GPU. O Vulkan usa memória visível pelo processador para transferir o resultado ao OpenGL.

Para controlar uma cena manualmente, coloque `scene.renderTexture(present=True)` dentro do laço, depois de posicionar a câmera. Desenhe o texto e os menus em seguida e chame `be.flip()` uma vez. Se o código antigo usava um HUD para exibir a cena, retire esse HUD para que a imagem antiga não cubra a nova.

| Objetivo | Chamada no laço |
| --- | --- |
| Usar a resolução atual, inclusive ao entrar e sair da tela cheia | `scene.renderTexture(present=True)` |
| Diminuir o custo dos raios sem diminuir a nitidez dos menus | `scene.renderTexture(width=1280, present=True)` |
| Fixar apenas os raios em 960 × 540 e preencher toda a janela | `scene.renderTexture(960, 540, present=True)` |
| Obter uma textura para um filtro ou uma miniatura | `frame = scene.renderTexture(320, 180)` |

A resolução automática acompanha `be.resolution()` a cada quadro. Se você já fixou a resolução geral ou ativou a resolução dinâmica, chame `be.setResolution()` uma vez antes de desenhar para voltar ao tamanho nativo. Para inspecionar a resolução dos raios, consulte `frame.size()` na textura retornada. Se optar por manter um HUD com filtros, atualize também `hud.size(be.resolution())` quando a janela mudar.

[O exemplo completo](REALTIME.md#a-live-view) cria a cena uma vez e atualiza a textura depois de mover a câmera. Defina `vidro.opacity(0.35)` antes de criar a cena. Nesse caso, a superfície transmite 65% da luz. Uma esfera fechada tem duas superfícies no caminho do raio. Recrie a cena depois de alterar a geometria ou os materiais. Use modelos sem textura. A cena manual conserva a pose capturada até você recriá-la.

### Manter as luzes ao alternar o renderizador

Ajuste o sol com `be.lighting.direction(-1, 1, 0.5)` ou com `sun_direction` em `lighting.txt`. A direção aponta da superfície para o sol no espaço do mundo. No modo global, as mudanças entram no próximo desenho. Em uma cena manual, use `scene.renderTexture(present=True)`. Se o seu código antigo passa `lightDirection=...`, remova esse argumento para seguir o sol da cena. Um valor explícito continua valendo só naquela chamada.

As luzes de `modelo.light(...)` acompanham a posição, a rotação e o deslocamento local do emissor nos dois modos. Mantenha uma referência ao emissor. A luz pode se mover sem recriar a cena de RT. Se você também incluiu a malha desse emissor na cena, recrie a cena para mover a malha visível. O sol projeta sombras. As luzes pontuais e os refletores seguem a mesma atenuação do raster, sem sombras próprias.

### Hospedar uma partida

Para o servidor integrado da V0.32, execute `python tools/examples/multiplayer/server.py` e abra `python tools/examples/multiplayer/game.py` em outro terminal. O [guia de rede](STELLA_3D_REDE.pt-BR.md#uma-partida-em-dois-scripts) explica TLS mútuo e NAT-PMP.

### Sincronizar a física com as ferramentas de hospedagem

1. No primeiro terminal rode `python tools/networking/physics_demo.py --host`.
2. No segundo, com o mesmo caminho de importação, rode `python tools/networking/physics_demo.py`.
3. Na janela do anfitrião aperte Espaço para impulsionar a bola e R para reposicioná-la. O cliente acompanha a simulação. Esc fecha a janela.

Para administrar salas sem janela, rode `python tools/networking/tre_host.py --console`. Digite `rooms` para listar partidas, `lock 1` para fechar a sala 1 a novos jogadores, `pause 1` para pausar a lógica da sala, `resume 1` para retomar e `kick 3` para desconectar o jogador 3. O servidor inicia em localhost. Para jogar pela rede, configure os certificados de cliente e servidor descritos no [guia de hospedagem](../tools/networking/HOSTING.md).

Para essa demonstração de salas e sincronização, use os módulos de `tools/networking`. Copie `tre_net.py`, `tre_host.py` e `tre_physics.py` ao lado do seu jogo. Use o mesmo identificador de corpo nos dois lados. Somente o anfitrião simula o movimento. A sincronização automática segue os quadros da engine e pode ser substituída por atualizações manuais.

## Diagnóstico

| Sintoma | O que verificar |
| --- | --- |
| `ModuleNotFoundError` ou falha ao importar | Confirme a versão e a arquitetura do Python, a pasta do módulo e, no Windows, a DLL. Use `print(tre.__file__)` após importar. |
| Uma tecla gera erro | Consulte o [catálogo](INPUT.md#complete-catalog). Use `Return`, `Escape` e o lado do modificador. |
| Movimento varia com o FPS | Aplique o tempo uma única vez. Com `perSecond=True` ou `velocity()`, a engine já cuida da passagem do tempo. |
| Um HUD muda de lugar | Leia `resolution()` e `safeArea()` após redimensionar. Um `setResolution(largura, altura)` manual desativa a resolução dinâmica daquela janela. |
| Colisão não ocorre | Confira `hasPhysics()`, as camadas e as máscaras dos dois corpos. Um modelo visual sem corpo não entra no raycast. |
| O jogo abre localmente e falha ao distribuir | Na pasta da V0.32, execute `python tools/tre_doctor.py --project CAMINHO --target linux --strict`. Troque o alvo por `windows` ou `android` quando necessário. Confira manualmente caminhos construídos em tempo de execução. |

[Referência das 614 chamadas](../REFERENCE.md) · [Mouse e controles](INPUT.md#mouse) · [Guia de compatibilidade](../tools/COMPATIBILITY.md) · [Relatar um problema](../FEEDBACK.md)
