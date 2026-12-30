# Migração da V0.31 · Hana V2 para a V0.32 · Stella Octangula V2

A V0.32 preserva as 540 funções e métodos públicos da V0.31 e adiciona 74. Para migrar um jogo, troque o módulo e atualize as assinaturas do editor. Você pode manter o loop atual e os scripts em um só arquivo. Os comandos abaixo partem de `V0.32 (Stella Octangula V2)` e usam CPython 64 bits com GIL.

[Referência de 614 funções e métodos](../REFERENCE.md) · [Assinaturas para o editor](../tre.pyi) · [Teclas e dispositivos](INPUT.md) · [Primeiros passos](PRIMEIROS_PASSOS.pt-BR.md) · [Guia original da V0.31](../../V0.31%20%28Hana%20V2%29/docs/HANA_V2.pt-BR.md)

## Usar a versão correta

A pasta [Compilations](../Compilations/) contém os módulos da V0.32 para Linux e Windows. O [teste de distribuição](https://github.com/SrRotiehc/TheRottenEngine/actions/workflows/stella-v2-packaged.yml?query=branch%3Amain) reúne os dois sistemas e as duas arquiteturas no pacote `TRE-V0.32-Stella-Octangula-V2-Builds`. Para obter wheels do Linux, veja as [compilações portáteis](https://github.com/SrRotiehc/TheRottenEngine/actions/workflows/stella-v2-portable.yml?query=branch%3Amain). Os artefatos do GitHub Actions expiram e podem exigir login.

No Linux x86_64 use `export PYTHONPATH="$PWD/Compilations"`. No PowerShell x64 use `$env:PYTHONPATH = "$PWD\Compilations"`. Para ARM64, acrescente a subpasta `arm64`. Se baixou a compilação Linux pelo GitHub Actions, a pasta de módulos do arquivo extraído se chama `raw`. É possível instalar a wheel compatível na pasta `wheels`. Os módulos nativos usam um arquivo específico para Python 3.11 e a ABI estável para 3.12–3.15. Mantenha `SDL2.dll` ao lado do módulo no Windows.

```sh
python -c "import tre; print(tre.__version__, tre.__file__)"
python tools/examples/bola.py
python tools/examples/plataforma.py
python tools/examples/arena.py
python tools/examples/sala.py
```

Confira se aparece `0.32` e se o caminho aponta para o arquivo que você acabou de instalar. Se houver uma cópia antiga de `tre` ao lado do script, ela pode ter preferência sobre o módulo novo. Para o preenchimento automático, mantenha `tre.pyi` junto do módulo ou copie a assinatura da raiz para a pasta do projeto. As wheels geradas pela versão já incorporam os tipos.

- [Bola](../tools/examples/bola.py) usa WASD, espaço, controle e toque. R alterna o RT global, U alterna o upscaling temporal e F alterna a interpolação por movimento. A luz e a câmera acompanham a mesma cena.
- [Plataforma](../tools/examples/plataforma.py) compara a colisão por malha com a caixa que envolve a plataforma. M muda o colisor e espaço solta as três bolas de novo.
- [Arena](../tools/examples/arena.py) usa as setas, um atlas e células sólidas. Os blocos laranja delimitam a arena.
- [Sala](../tools/examples/sala.py) abre um servidor local e conecta dois clientes. Use WASD e as setas para os dois jogadores. O encerramento libera as conexões.

Os quatro exemplos aceitam `--smoke` para executar uma verificação curta. Use os arquivos na estrutura da versão, pois a arena importa `tilemap.py` e a sala importa `networking`.

[Upscaling temporal e Frame Gen](#upscaling-temporal-e-frame-gen) · [Ray tracing e materiais](#ray-tracing-e-materiais)

## Renderização e apresentação

O padrão continua sendo rasterização na resolução da janela. O RT global usa os modelos que o jogo envia com `render()`. Configure as opções antes do primeiro desenho do quadro. Para uma janela de 1920 × 1080, este exemplo reduz a resolução interna a 1280 × 720 e reconstrói a imagem na apresentação.

```python
import tre as be

be.start(1920, 1080, "Stella Octangula V2", True)
try:
    be.setResolution(1280, 720)
    be.setUpscaling("temporal", sharpness=.25)
    be.warmup(upscaling=True, rayTracing=True)
    be.lighting.direction(-.4, -1, -.5)
    be.lighting.ambient(.4)
    bola = be.loadSphere(pos=(0, 0, -3), color=(255, 110, 55))
    rt = fg = False
    while be.running() and not be.keyPressed("escape"):
        if be.keyPressed("r"):
            rt = not rt
            be.setRayTracing(rt, mode="hybrid")
            be.setUpscaling("temporal", cut=True)
        if be.keyPressed("f"):
            fg = not fg
            be.setFrameInterpolation(fg, mode="flow")
        bola.render()
        be.flip()
finally:
    be.quit()
```

`setResolution()` volta a seguir a janela. `setDynamicResolution(True, targetFPS=60, minScale=.65)` permite ajuste automático. Para reduzir apenas os raios e manter o HUD na resolução normal, use `setResolution()` e `setRayTracing(True, width=1280)`. O filtro de apresentação atua quando o quadro interno inteiro é menor que a saída. `upscaleTexture` permite tratar uma imagem individualmente.

| Modo de escala | Quando testar |
| --- | --- |
| `bilinear` | Padrão de apresentação e referência de custo. |
| `nearest` | Pixel art com contornos duros, de preferência usando fator inteiro. |
| `fast` | Quatro amostras com pesos ajustados pelas diagonais e pelo contraste. |
| `adaptive` | Vizinhança maior e nitidez regulável de 0 a 1. Com nitidez zero elimina leituras adicionais. |
| `temporal` | Usa o filtro adaptativo no primeiro quadro. Nos seguintes, estima deslocamentos locais e reaproveita a imagem reconstruída anterior. |

### Upscaling temporal e frame gen

Ative cada recurso separadamente ou combine os dois. No exemplo da bola, **U** alterna entre resolução nativa e reconstrução temporal de 480 × 270 para 640 × 360, **F** alterna a interpolação e **R** alterna o ray tracing.

```python
be.setResolution(1280, 720)  # para uma janela de 1920 × 1080
be.setUpscaling("temporal", sharpness=.25, history=.625)
be.setFrameInterpolation(True, mode="flow")
```

Na combinação de `temporal` com `flow`, a engine compara dois quadros reais em blocos de 6 × 6 pixels da resolução interna. O shader procura correspondências nos dois sentidos, com refinamento de um quarto de pixel. Os dois recursos dividem o mesmo cálculo quando estão ativos na mesma janela. A busca começa em zero e cobre até 15 pixels inteiros por eixo em torno da estimativa inicial. O algoritmo é próprio e roda por shaders, sem modelo de IA ou SDK de fabricante.

- `temporal` traz a imagem anterior para a posição do quadro atual. A contribuição depende da cor, da concordância dos deslocamentos e dos limites de cor da vizinhança atual. `history` vai de 0 a 1 e limita o peso anterior. Use valores menores se perceber rastros. Com 0 a imagem usa apenas o filtro adaptativo. O histórico inclui um quadro interno real e até duas imagens RGBA8 na resolução de saída por janela. Na resolução nativa a ampliação é dispensada.
- `flow` estima o movimento de regiões diferentes e, com `multiplier=2`, apresenta um quadro intermediário antes do real. Em correspondências ruins dá preferência ao quadro atual. Quadros gerados não executam passos adicionais de física nem de entrada. A sincronização vertical pode reduzir a taxa da simulação. Meça o custo e a latência no seu equipamento.
- `blend` mantém a mistura simples. `guarded` rejeita amostras com grande divergência de cor ou alfa. Ambos aceitam um vetor global de movimento. Para `flow`, `motion` é uma estimativa inicial opcional limitada a ±15 pixels por eixo.
- `temporal`, `guarded` e `flow` reiniciam o histórico em saltos grandes de câmera ou zoom. A troca de resolução também o reinicia. Para trocar de cena, teletransportar ou alternar o RT, repita a configuração ativa com `cut=True` uma vez, antes de desenhar. Quando os dois recursos estão ligados, basta reiniciar um deles. Use `be.setFrameInterpolation(False)` para desligar o frame gen e `be.setUpscaling()` para voltar ao bilinear.
- `pyramid` procura movimento em três escalas. `cascade` acrescenta uma etapa para escolher trajetórias. No desktop, `hybrid` combina movimento dos objetos, profundidade e fluxo óptico e compõe o HUD separadamente.

Com `be.setFrameInterpolation(True, mode="hybrid", multiplier=3)`, a meta é apresentar duas imagens intermediárias e uma real. O multiplicador aceita 2, 3 ou 4. Compare `realFPS`, `presentFPS` e os intervalos entre apresentações. Consulte os [seis modos e suas limitações](STELLA_V2.pt-BR.md#frame-gen).

Nos modos anteriores ao `hybrid`, o HUD faz parte da imagem interpolada. Movimentos rápidos, superfícies que aparecem atrás de outras e padrões repetidos podem causar rastros ou falhas nas bordas. Para manter a interface fora da reconstrução, processe a textura do mundo separadamente e desenhe o HUD por último.

```python
# anterior e atual são texturas RGBA8 completas, com as mesmas dimensões.
ampliada = be.upscaleTexture(atual, 1920, 1080, "temporal", previous=anterior)
meio = be.interpolateFrames(anterior, atual, t=.5, mode="flow")
```

As duas chamadas retornam texturas independentes, sem apresentação automática. Em `upscaleTexture`, omita `previous` no primeiro quadro ou após um corte. Use o quadro anterior na resolução de entrada. O deslocamento é medido em pixels de origem, com Y positivo para baixo nas texturas e para cima na janela.

Consulte `be.renderStats()` após `flip()`. `motionPasses` conta os cálculos de movimento, `temporalFrames` conta reconstruções com histórico e `historyResets` conta reinícios. `interpolatedFrames` conta os envios extras e `intermediateSwapMs` mede a espera do envio intermediário. Com `flow`, `temporal` e o multiplicador padrão, uma apresentação intermediária só ocorre se houver histórico válido e tempo disponível.

## Ray tracing e materiais

- `strict` mantém a seleção de materiais simples. Na V0.32 o RT global acompanha a pose da animação. O modo `hybrid` permite quatro combinações de mapas, amostradores e limiares de alfa por lote no OpenGL desktop. Inclui texturas por submaterial, normais, emissão e GGX/ORM. Use `transparent=False` ou `modelo.alphaMode("cutout", .5)`. [Veja os limites](STELLA_3D_REDE.pt-BR.md#materiais-e-raios).
- Com `backend="auto"` o lote texturizado compatível usa OpenGL. Ao exigir `"vulkan"` ou `"rtx"`, uma textura incompatível devolve o lote ao raster. `rayTracingInfo()` informa o backend efetivo e `fallbackIndex`, contado a partir de zero na ordem da fila 3D. O valor −1 indica ausência de um objeto responsável.
- Trocar apenas a cor mantém a geometria. Mover um corpo rígido reaproveita a árvore OpenGL e ajusta os limites. Vulkan reutiliza a estrutura de aceleração de cada malha (BLAS) e atualiza as instâncias na estrutura de nível superior (TLAS). `meshBuilds`, `geometryBuilds`, `materialUpdates`, `materialUploads`, `refits` e `cacheHits` ajudam a distinguir o trabalho feito.
- Vulkan usa `transfer="direct"` por padrão. `transfer="pbo"` alterna dois buffers de envio OpenGL e apresenta o quadro atual. Ainda há memória de host. `waitMs` mede a espera da submissão Vulkan. `readbackMs` mede a cópia para o buffer no caminho PBO. O caminho direto combina essa leitura com `uploadMs`. No OpenGL puro `uploadMs` mede a atualização dos dados das malhas. Os tempos são medidos no host e não equivalem a consultas individuais de tempo da GPU.

## Colisão pela malha do modelo

Use `collider="mesh"` quando o formato exato de uma superfície importar para o jogo. Uma bola pode cair no buraco de uma plataforma, subir uma rampa inclinada ou atravessar uma porta aberta. Aberturas precisam existir na geometria. Um desenho transparente na textura continua tendo a superfície por baixo.

```python
# Depois de be.start(), crie os dois corpos uma vez.
cenario = be.loadModel("cenario.obj")
cenario.addPhysics("static", collider="mesh")

bola = be.loadModel("sphere", pos=(0, 3, 0))
bola.addPhysics("dynamic", collider="sphere", restitution=.3)
```

No [exemplo da plataforma](../tools/examples/plataforma.py), a bola vermelha passa pela abertura entre as duas bolas amarelas. Aperte **M** para alternar entre `mesh` e `box` e **espaço** para repetir. Para trocar o colisor de um modelo que já tem física, chame `removePhysics()` e depois `addPhysics()`. Isso cria um novo corpo. Reaplique os parâmetros e a velocidade que quiser preservar.

- **Forma.** A malha usa os triângulos do modelo pelos dois lados. Mova, gire e redimensione o próprio modelo. Não passe `size` nem `offset`. A caixa externa ajuda a descartar objetos distantes. O teste final usa os triângulos.
- **Contatos.** Aceita caixas, esferas, cápsulas e outras malhas. Funciona com `static`, `kinematic`, `dynamic`, grupos, sensores, máscaras, eventos, `isGrounded()`, `raycast()`, `raycastBatch()` e consultas de sobreposição. O colisor representa a superfície. Um objeto totalmente dentro de uma malha fechada só toca nela ao alcançar uma face.
- **Edições.** `setMesh()`, `setVertices()`, `replaceMesh()` e deformações explícitas atualizam o colisor. Para várias alterações prefira `setVertices()` a muitas chamadas de `setVertex()`. Objetos animados usam a malha base. A física não acompanha as poses individuais dos ossos, o nível de detalhe visual ou o deslocamento de um shader.
- **Custo.** A engine organiza os triângulos em uma árvore espacial local que pode ser reutilizada por cópias do mesmo modelo. Mover o corpo preserva a árvore. Editar a geometria exige reconstrução. Use malhas detalhadas principalmente no cenário. Uma esfera para a bola e uma cápsula para o personagem costumam ser mais baratas. Corpos dinâmicos com malha começam com a rotação travada e usam uma aproximação de caixa para a inércia quando destravados. Movimentos muito rápidos podem atravessar superfícies finas.

## Física, cenas e diagnóstico

A árvore de consultas inclui corpos estáticos e móveis. Mudanças em transformações e colisores invalidam os limites afetados. Para consultas simultâneas, `raycastBatch` continua evitando várias chamadas pela fronteira Python/C++. Em áreas com muita geometria repetida, distribua `staticInstances` por célula e crie colisores apenas onde necessários.

```python
be.setProfiler(frames=240, thresholdMs=16.67)
be.showProfiler(True)
# Depois de vários flip()
dados = be.profilerReport("perfil.json")
print(dados["p95Ms"], dados["slowFrames"])
be.setProfiler(False)
```

`frames` contém o tempo total, contadores agregados e `windows` com identificadores, resolução, contadores de desenho, cache e último lote de RT de cada janela. O cache é compartilhado. O gráfico evidencia quadros acima do limiar. `hudTextureBreaks`, `hudCapacityBreaks` e `hudStateBreaks` separam os motivos de interrupção dos lotes. A partir de 32 alternâncias de textura o relatório sugere um atlas. O perfil fica desligado na partida e só grava um arquivo quando solicitado.

```python
be.bindAction("pular", ["space", "gamepad_a", "touch:0.5,0,1,1"])
be.bindAction("direita", ["d", "axis:+leftx"])
be.bindAction("esquerda", ["a", "axis:-leftx"])
velocidade = 8 * be.actionAxis("esquerda", "direita")
mapa = be.inputMap(deadzone=.18)
mapa.bind("aceitar", ["return", "mouse:left"], context="menu")
mapa.context("menu")
mapa.save("controles.json")
```

`actionPressed`, `actionDown` e `actionReleased` usam o mapa global. `inputMap("controles.json")` carrega um mapa independente. `touch:` define esquerda, topo, direita e base em coordenadas de 0 a 1. `actionContext` troca o conjunto de comandos do mapa global.

```python
def entrar():
    global carga
    carga = be.preload("assets", perFrame=2)

be.registerScene("arena", entrar)
be.changeScene("arena")
# Continue chamando flip() durante o carregamento.
if carga.ready():
    recursos = carga.result()
else:
    print(carga.progress())
```

`loadScene("arena", entrar)` registra e entra de uma vez. `own(objeto, liberar)` registra uma função sem argumentos para a saída da cena, em ordem inversa. Sem função explícita usa `close`, `cancel` ou `unload`. `persistent=True` conserva até `quit()`. `unloadScene()` encerra a fase. Timers e cargas locais são encerrados na saída. Referências que o programa guardou por conta própria continuam sob seu controle.

`preload` também aceita uma lista JSON com entradas como `{"name":"parede","kind":"texture","path":"arte/parede.png","priority":10}`. Caminhos são relativos ao manifesto. Para pastas, as chaves são caminhos relativos com barras. Até quatro pedidos ficam em andamento. `perFrame` limita a quantidade de finalizações na thread gráfica, sem garantir um teto de milissegundos. A estimativa RGBA exclui malhas, áudio, mipmaps e sobrecarga do driver. Antes da primeira exibição, `be.warmup(lambda: parede.render())` aquece o material escolhido em um alvo raster temporário.

## HUD, mapas e edição

`be.setHudBatching(True)` agrupa comandos compatíveis na ordem enviada. Para preparar sprites do mesmo tamanho use `python tools/pack_atlas.py arte atlas.png` com Pillow instalado só na ferramenta. Ela gera PNG e JSON com a grade, nomes relativos, margem e custo RGBA. Passe `padding=1` a `be.atlas` para a margem padrão. Use `sprite.renderInstances(posicoes)` para cópias do mesmo sprite. Preserve a ordem de sobreposição nas imagens translúcidas.

- [Mapa em camadas](../tools/TILE_EDITOR.md) com `python tools/tilemap.py mapa.json`. Teclas 1–4 escolhem o bloco, Q/E alternam a camada, botão esquerdo pinta, direito apaga, U/I desfazem e refazem, F5 salva. O bloco 4 é sólido. `TileMap.load`, `solid(x,y,layer)` e `render` funcionam sem o editor. A edição invalida apenas o setor da célula.

## Rede e distribuição

Na V0.32, [servidor](../tools/examples/multiplayer/server.py) e [jogo](../tools/examples/multiplayer/game.py) usam `tre.startServer()` e `tre.connect()`. Rode os dois arquivos em terminais separados para testar localmente. Veja [TLS mútuo e mapeamento de porta por NAT-PMP](STELLA_3D_REDE.pt-BR.md) para conexões remotas.

`PhysicsSync(cliente, adaptive=True, tick_rate=60)` usa o histórico de até 12 estados com o instante de chegada e o tick do servidor. Informe a taxa real do servidor. `sync.track("bola", modelo, reconcile=.35)` aproxima a posição da réplica a cada atualização. Erros grandes usam `snap`. Consulte `sync.stats()` para o atraso, variação, correções e saltos. A autoridade continua no servidor. Evite simular a mesma física de novo na réplica.

```sh
python tools/tre_doctor.py --project MeuJogo
python tools/tre_doctor.py --server --project Servidor
python tools/tre_doctor.py --engine Compilations --archive jogo.tre --runtime
python tools/tre_doctor.py --engine Compilations --archive jogo.tre --smoke
```

A inspeção estática lista scripts, importações e avisos de caminhos. `--runtime` abre a janela para identificar o perfil gráfico. `--archive` usa o módulo escolhido e verifica o pacote sem executar o jogo. Só use `--smoke` em pacote confiável. A ferramenta executa o ponto de entrada com esse argumento a partir de outra pasta, com limite padrão de 30 segundos. Ajuste o tempo com `--smoke-timeout`. O jogo deve tratar a opção e terminar sozinho.

## Reprodução das medições

```sh
python tools/benchmark_v2.py --output report.json --captures capturas
python tools/benchmark_v2.py --output novo.json --baseline report.json
python tools/benchmark_display.py --output tela.json
python tools/benchmark_display.py --temporal --output temporal.json
python tools/benchmark_display.py --transfer vulkan --output envio.json
python tools/networking/benchmark_playback.py
```

O teste de versão usa três processos, cinco aquecimentos e 25 amostras por cenário. A comparação sinaliza para revisão uma piora de p95 superior a 15% em dois dos três processos. Compare apenas a mesma máquina, driver, perfil e versão de Python. Os testes funcionais verificam distâncias, cores, deslocamentos e cortes independentemente dos tempos. O teste de tela mede 720p e 1080p. Use `--transfer rtx` em equipamento RTX compatível para exigir esse backend. `--quick` usa dimensões pequenas para CI.

Consulte as [medições da V0.32](MEDICOES_STELLA.pt-BR.md) e o [histórico da V0.31](MEDICOES_V2.pt-BR.md).
