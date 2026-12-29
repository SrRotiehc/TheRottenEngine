# V0.31 · Hana V2

Versão de desenvolvimento da TheRottenEngine na branch `dev/v0.31`. A série V0.30 continua na pasta anterior. Os comandos abaixo partem de `V0.31 (Hana V2)` e usam CPython 64 bits com GIL.

[Referência de 540 funções e métodos](../REFERENCE.md) · [Assinaturas para o editor](../tre.pyi) · [Teclas e dispositivos](INPUT.md) · [Começando](PRIMEIROS_PASSOS.pt-BR.md)

## Usar a versão correta

A pasta [Compilations](../Compilations/) contém os arquivos deste desenvolvimento. O [pacote testado da revisão 27b2bcb1](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52463944791/artifacts/18119299288) inclui os módulos e as assinaturas de tipos. O GitHub pode solicitar login e os artefatos expiram. Os mesmos módulos permanecem na branch. O [teste de distribuição](https://github.com/SrRotiehc/TheRottenEngine/actions/workflows/hana-v2-packaged.yml?query=branch%3Adev%2Fv0.31) reúne os dois sistemas e as duas arquiteturas no artefato `TRE-V0.31-Hana-V2-Builds` quando os testes dos pacotes passam.

No Linux x86_64 use `export PYTHONPATH="$PWD/Compilations"`. No PowerShell x64 use `$env:PYTHONPATH = "$PWD\Compilations"`. Para ARM64, acrescente a subpasta `arm64`. Se baixou a compilação Linux pelo GitHub Actions, a pasta de módulos do arquivo extraído se chama `raw`. É possível instalar a wheel compatível na pasta `wheels`. Os módulos nativos usam um arquivo específico para Python 3.11 e a ABI estável para 3.12–3.15. Mantenha `SDL2.dll` ao lado do módulo no Windows.

```sh
python -c "import tre; print(tre.__version__, tre.__file__)"
python tools/examples/bola.py
python tools/examples/arena.py
python tools/examples/sala.py
```

Confira se aparece `0.31`. Se houver uma cópia antiga de `tre` ao lado do script, ela pode ter preferência sobre o módulo novo. Para o preenchimento automático, mantenha `tre.pyi` junto do módulo ou copie a assinatura da raiz para a pasta do projeto. As wheels geradas pela versão já incorporam os tipos.

- [Bola](../tools/examples/bola.py) usa WASD, espaço, controle e toque. R alterna o RT global. A luz e a câmera acompanham a mesma cena.
- [Arena](../tools/examples/arena.py) usa as setas, um atlas e células sólidas. Os blocos laranja delimitam a arena.
- [Sala](../tools/examples/sala.py) abre um servidor local e conecta dois clientes. Use WASD e as setas para os dois jogadores. O encerramento libera as conexões.

Os três exemplos aceitam `--smoke` para executar uma verificação curta. Use os arquivos na estrutura da versão, pois a arena importa `tilemap.py` e a sala importa `networking`.

## Renderização e apresentação

O padrão continua sendo rasterização na resolução da janela. O RT global usa os modelos que o jogo envia com `render()`. Configure as opções antes do primeiro desenho do quadro. Para uma janela de 1920 × 1080, este exemplo reduz a resolução interna a 1280 × 720 e reconstrói a imagem na apresentação.

```python
import tre as be

be.start(1920, 1080, "Hana V2", True)
try:
    be.setResolution(1280, 720)
    be.setUpscaling("fast", sharpness=.25)
    be.warmup(upscaling=True, rayTracing=True)
    be.lighting.direction(-.4, -1, -.5)
    be.lighting.ambient(.4)
    bola = be.loadSphere(pos=(0, 0, -3), color=(255, 110, 55))
    rt = fg = False
    while be.running() and not be.keyPressed("escape"):
        if be.keyPressed("r"):
            rt = not rt
            be.setRayTracing(rt, mode="hybrid")
        if be.keyPressed("f"):
            fg = not fg
            be.setFrameInterpolation(fg, mode="guarded")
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

Cada janela guarda seu próprio filtro e histórico. `setFrameInterpolation(True, mode="guarded")` apresenta um quadro intermediário e um real por par válido. A simulação, a entrada e a física continuam uma vez por `flip()`. Há custo de GPU e espera de apresentação. Com sincronização vertical os dois envios podem limitar a taxa da simulação. O contador `interpolatedFrames` mede envios extras e `intermediateSwapMs` mede a espera do envio intermediário.

O modo `blend` preserva o comportamento anterior. `guarded` rejeita amostras com grande divergência de cor ou alfa e usa a imagem mais recente nas regiões descobertas. Reinicia o histórico ao redimensionar, trocar de modo ou detectar saltos grandes de orientação, posição ou campo de visão. Para teleporte ou corte explícito chame `be.setFrameInterpolation(True, cut=True, mode="guarded")` uma vez antes de desenhar. Uma imagem composta já inclui o HUD. Movimentos independentes ainda podem deixar rastros. Trata-se de interpolação espacial e temporal própria, sem integração com DLSS, FSR ou geração por IA.

`interpolateFrames(a, b, .5, motion=(4, 2), mode="guarded")` cria uma textura intermediária. O deslocamento é global e medido em pixels da imagem de origem. Na API de texturas Y cresce para baixo. Na apresentação da janela o vetor está no espaço do framebuffer, com Y positivo para cima. Para UI separada, interpole apenas a camada do mundo e componha o HUD depois.

## Ray tracing e materiais

- `strict` é o modo padrão. `hybrid` permite até quatro combinações de textura difusa, amostrador e limiar de alfa por lote no OpenGL desktop. Use `transparent=False` para superfície opaca ou `modelo.alphaMode("cutout", .5)` para recorte. Reflexos e sombras respeitam o recorte. Imagens com alfa contínuo, pele animada e mapas normais continuam sujeitos ao retorno do lote inteiro ao raster. As cenas explícitas de `createRayScene` conservam as restrições originais.
- Com `backend="auto"` o lote texturizado compatível usa OpenGL. Ao exigir `"vulkan"` ou `"rtx"`, uma textura incompatível devolve o lote ao raster. `rayTracingInfo()` informa o backend efetivo e `fallbackIndex`, contado a partir de zero na ordem da fila 3D. O valor −1 indica ausência de um objeto responsável.
- Trocar apenas a cor mantém a geometria. Mover um corpo rígido reaproveita a árvore OpenGL e ajusta os limites. Vulkan reutiliza a estrutura de aceleração de cada malha (BLAS) e atualiza as instâncias na estrutura de nível superior (TLAS). `meshBuilds`, `geometryBuilds`, `materialUpdates`, `materialUploads`, `refits` e `cacheHits` ajudam a distinguir o trabalho feito.
- Vulkan usa `transfer="direct"` por padrão. `transfer="pbo"` alterna dois buffers de envio OpenGL e apresenta o quadro atual. Ainda há memória de host. `waitMs` mede a espera da submissão Vulkan. `readbackMs` mede a cópia para o buffer no caminho PBO. O caminho direto combina essa leitura com `uploadMs`. No OpenGL puro `uploadMs` mede a atualização dos dados das malhas. Os tempos são medidos no host e não equivalem a consultas individuais de tempo da GPU.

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

- [Editor de cenas](../tools/SCENE_EDITOR.md) com `python tools/scene_editor.py --scene fase.json`. U desfaz, I refaz, N encaixa a posição em passos de 0,5. O arquivo preserva identificadores e transformações e reconstrói os colisores estáticos.
- [Mapa em camadas](../tools/tilemap.py) com `python tools/tilemap.py mapa.json`. Teclas 1–4 escolhem o bloco, Q/E alternam a camada, botão esquerdo pinta, direito apaga, U/I desfazem e refazem, F5 salva. O bloco 4 é sólido. `TileMap.load`, `solid(x,y,layer)` e `render` funcionam sem o editor. A edição invalida apenas o setor da célula.

## Rede e distribuição

`PhysicsSync(cliente, adaptive=True, tick_rate=60)` usa o histórico de até 12 estados com o instante de chegada e o tick do servidor. Informe a taxa real do servidor. `sync.track("bola", modelo, reconcile=.35)` aproxima a posição da réplica a cada atualização. Erros grandes usam `snap`. Consulte `sync.stats()` para o atraso, variação, correções e saltos. A autoridade continua no servidor. Evite simular a mesma física de novo na réplica.

```sh
python tools/tre_doctor.py --project MeuJogo
python tools/tre_doctor.py --server --project Servidor
python tools/tre_doctor.py --engine Compilations --archive jogo.tre --runtime
python tools/tre_doctor.py --engine Compilations --archive jogo.tre --smoke
```

A inspeção estática lista scripts, importações e avisos de caminhos. `--runtime` abre a janela para identificar o perfil gráfico. `--archive` usa o módulo escolhido e verifica o pacote sem executar o jogo. Só use `--smoke` em pacote confiável. A ferramenta executa o ponto de entrada com esse argumento a partir de outra pasta, com limite de 30 segundos. O jogo deve tratar a opção e terminar sozinho.

## Reprodução das medições

```sh
python tools/benchmark_v2.py --output report.json --captures capturas
python tools/benchmark_v2.py --output novo.json --baseline report.json
python tools/benchmark_display.py --output tela.json
python tools/benchmark_display.py --transfer vulkan --output envio.json
python tools/networking/benchmark_playback.py
```

O teste de versão usa três processos, cinco aquecimentos e 25 amostras por cenário. A comparação sinaliza para revisão uma piora de p95 superior a 15% em dois dos três processos. Compare apenas a mesma máquina, driver, perfil e versão de Python. Os testes funcionais verificam distâncias, cores, deslocamentos e cortes independentemente dos tempos. O teste de tela mede 720p e 1080p. Use `--transfer rtx` em equipamento RTX compatível para exigir esse backend. `--quick` usa dimensões pequenas para CI.

Consulte as [medições e limites da V0.31](MEDICOES_V2.pt-BR.md).
