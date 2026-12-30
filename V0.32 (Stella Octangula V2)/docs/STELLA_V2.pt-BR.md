# V0.32 · Stella Octangula V2

Versão publicada na `main`. [Módulos de desktop](../Compilations/) · [Exemplo com cinco arquivos](../tools/examples/scripts/) · [API](../REFERENCE.md) · [Benchmark](../tools/benchmark_framegen.py)

[Prefabs, passo fixo, recarga de scripts, efeitos de câmera e exemplos](STELLA_GAMEPLAY.pt-BR.md)

[Mouse 3D, materiais, RT animado e multiplayer em dois scripts](STELLA_3D_REDE.pt-BR.md)

## Vários scripts no mesmo jogo

O `main.py` abre a janela e controla o loop. A cada `flip()`, a TRE chama os scripts ativos na ordem em que foram registrados. Todos os `update` terminam antes de começar o primeiro `render`. A física automática, os temporizadores e a leitura de entrada seguem o ritmo dos quadros reais.

Este exemplo usa três arquivos na mesma pasta. Coloque o módulo `tre` da V0.32 no caminho de importação do Python.

**main.py**

```python
from pathlib import Path
import tre as be

be.start(1280, 720, "Ball")
try:
    be.setFPS(60)
    jogo = be.loadScripts(Path(__file__).parent, "jogador", "visao")
    while be.running() and not be.keyPressed("escape"):
        be.flip()
finally:
    be.quit()
```

**jogador.py**

```python
import tre as be

def start(jogo):
    jogo.shared["bola"] = be.loadSphere(pos=(0, 0, -5), color=(255, 110, 55))

def update(jogo, dt):
    bola = jogo.shared["bola"]
    x, y, z = bola.pos()
    x += (be.keyDown("d") - be.keyDown("a")) * 3 * dt
    bola.pos(x, y, z)
```

**visao.py**

```python
def render(jogo):
    jogo.shared["bola"].render()

def stop(jogo):
    jogo.shared.pop("bola", None)
```

Cada módulo precisa ter pelo menos uma das seis funções. Os nomes dos parâmetros podem mudar. Mantenha a quantidade de argumentos e a ordem.

| Função | Momento |
| --- | --- |
| `start(jogo)` | Primeiro `flip()` com o módulo ativo. Permite preparar recursos antes do primeiro `update`. |
| `update(jogo, dt)` | Uma vez por passo normal, com o tempo da simulação em segundos. `be.pause()` suspende essa fase. |
| `on_event(jogo, nome, dados)` | Recebe os eventos do grupo após os `update` e antes dos `render`, inclusive em pausa. |
| `render(jogo)` | Uma vez por quadro real, inclusive em pausa. |
| `fixed_update(jogo, dt)` | Após a apresentação, antes de cada passo automático de física de 1/120 s. Pode ocorrer zero ou várias vezes por quadro real. [Veja o exemplo](STELLA_GAMEPLAY.pt-BR.md). |
| `stop(jogo)` | Ao remover ou fechar um módulo iniciado. No fechamento do grupo, a ordem é inversa à de registro. |

Só o programa principal deve chamar `start()`, `flip()` e `quit()` da engine. As funções dos scripts rodam dentro de `flip()`, antes da apresentação. Se o programa principal também desenhar, esses desenhos já terão sido enviados quando começar o primeiro `update`. Coloque o desenho da cena nos scripts para que a câmera e as posições sejam atualizadas a tempo.

### Eventos entre arquivos

Use `jogo.shared` para dados que outros scripts precisam consultar a qualquer momento, como a posição do jogador. Para avisar que algo aconteceu, use `jogo.emit`. Por exemplo, ao detectar a coleta de uma moeda em `jogador.py`, chame `jogo.emit("moeda", 10)`. Crie um arquivo `placar.py` e acrescente `"placar"` à lista de módulos de `loadScripts`.

```python
def start(jogo):
    jogo.shared["pontos"] = 0

def on_event(jogo, nome, dados):
    if nome == "moeda":
        jogo.shared["pontos"] += dados
```

O placar pode desenhar o novo valor no mesmo quadro. O nome precisa ser um texto não vazio. O segundo argumento é opcional e vale `None` por padrão. O grupo entrega o objeto original, então use valores imutáveis se vários scripts precisarem ler os mesmos dados sem alterá-los.

- Eventos emitidos até o fim dos `update` são entregues na ordem de envio. A cada evento, os scripts iniciados e ativos do grupo recebem a chamada em ordem de registro, inclusive o emissor se ele definir `on_event`.
- Eventos emitidos durante `on_event` ou `render` ficam para o próximo `flip()`. Isso evita recursão e mantém uma entrega por evento mesmo com Frame Gen 4×.
- Desativar um script faz com que ele perca os eventos entregues enquanto estiver desativado. Fechar o grupo descarta a fila. Uma exceção interrompe a entrega do lote atual e chega ao loop com o módulo e o nome da função.

No [exemplo jogável](../tools/examples/scripts/), o jogador envia `"player_spawned"` e a câmera recebe a bola em `follow.py`. Na pasta da versão, rode `PYTHONPATH=Compilations python tools/examples/scripts/main.py` no Linux. Use WASD para mover, espaço para pular e F para alternar entre desligado, `flow`, `pyramid` e `cascade`. O título mostra a taxa real e as apresentações por segundo.

### Comunicação, cenas e erros

- `jogo.shared` é um dicionário. Para usar um já existente, passe `shared=estado` em `loadScripts`. O jogo decide quando apagar referências a recursos.
- `jogo.add("atores.inimigo")` e `jogo.add("atores/inimigo.py")` identificam o mesmo módulo. A primeira chamada já importa o arquivo. Seu `start` roda no próximo quadro real. Adicioná-lo duas vezes gera `ValueError`.
- `jogo.get("jogador")` devolve o módulo para chamadas diretas, como `jogo.get("jogador").receber_dano(10)` se você definiu essa função.
- `jogo.enable("jogador", False)` suspende os callbacks desse script. Use `True` para retomar. Recursos e corpos físicos já criados continuam ativos.
- `jogo.remove("jogador")` interrompe os callbacks. Importações ficam em cache até `jogo.close()`. Para recarregar os arquivos mantendo o estado compartilhado use `jogo.reload()`. Para reiniciar o estado dos módulos, feche o grupo e chame `loadScripts` novamente.
- Ao trocar de cena com `changeScene` ou `restartScene`, os grupos da cena são fechados. Para criar um grupo que dure até `quit()`, passe `persistent=True`. Registre os grupos da cena dentro da fábrica da cena.
- A exceção original de um callback é propagada com uma nota indicando arquivo e função. Use `try/finally` no loop para liberar os recursos.

Cada grupo usa um pacote próprio sem modificar `sys.path`. Use `from .config import VELOCIDADE` para um módulo vizinho e `from ..config import VELOCIDADE` no arquivo `atores/jogador.py`. Arquivos de apoio importados assim dispensam registro e callbacks. Dois grupos podem ter um arquivo `jogador.py` sem compartilhar suas variáveis globais.

### Projeto empacotado

`be.openProject` só verifica e extrai o arquivo. Para rodar scripts de um projeto **de confiança**, passe o objeto aberto como primeiro argumento de `be.loadScripts(projeto, "jogador", "visao")` e mantenha o projeto aberto até encerrar o grupo. Importar um módulo executa código Python comum, com as permissões do jogo.

O empacotador desktop aceita `--scripts` junto com `--entry`. A opção segue imports locais e chamadas de `loadScripts` identificáveis no código. Uma pasta separada também funciona, como em `be.loadScripts(Path(__file__).parent / "scripts", *("jogador", "placar"))`. Para nomes ou pastas montados durante a execução, omita `--scripts` e use `--asset` com os arquivos ou diretórios necessários. O modo `--project` já inclui todos os arquivos do `.tre`. Consulte as [regras de empacotamento](../tools/PACKAGING.md).

```sh
python tools/package_game.py --entry tools/examples/scripts/main.py --scripts --engine Compilations --platform linux --output Bola.run
```

## Frame Gen

No seu jogo, coloque as chamadas de configuração depois de `be.start()` e antes do primeiro desenho. Continue usando um único `be.flip()` por iteração.

```python
be.setFPS(60)
be.setFrameInterpolation(True, mode="flow", multiplier=2)
```

Com 60 quadros reais por segundo, 2× tem como alvo 120 apresentações. Em uma tela de 144 Hz, 72 × 2 é outra opção se o jogo sustentar 72 quadros reais com margem. Para 200 Hz, 100 × 2 exige completar cada apresentação em cerca de 5 ms. Comece com 2×. O multiplicador inclui o quadro real.

| Modo | Como funciona | Quando experimentar |
| --- | --- | --- |
| `blend` | Mistura os dois quadros e aceita um deslocamento global. É o padrão compatível com a V0.31. | Cenas leves ou com deslocamento conhecido. Pode duplicar contornos. |
| `guarded` | Reduz a mistura onde as cores discordam. | Para reduzir rastros sem estimar movimento local. Pode mostrar apenas o quadro atual em certas regiões. |
| `flow` | Estima movimento de ida e volta em blocos de 6 × 6 pixels. | Primeiro teste com objetos independentes. |
| `pyramid` | Busca em três escalas, refina os vetores e verifica a concordância entre os dois sentidos. | Movimento rápido e objetos que percorrem mais de um bloco. Gasta mais tempo de GPU e ainda pode errar com transparência, padrões repetidos e oclusões. |
| `cascade` | Usa as três escalas de `pyramid` e faz uma quarta passagem para selecionar duas trajetórias por bloco de 6 × 6, incluindo diagonais. | Objetos rápidos com fundo parado e vários quadros extras. Compare com `flow` e `pyramid` na sua cena. |
| `hybrid` | Usa vetores de movimento, profundidade e fluxo óptico. Compõe o HUD separadamente. | Raster desktop com objetos em movimento. Confirme `motionObjects` e `frameGenGpuMs`. Disponível apenas na apresentação da janela. |

Para experimentar o modo com quatro passagens em uma tela de 144 Hz, use esta configuração se a cena mantiver 72 FPS reais com folga.

```python
be.setFPS(72)
be.setFrameInterpolation(True, mode="cascade", multiplier=2)
```

O `cascade` examina 16 blocos vizinhos por bloco de saída. Ele dá preferência a trajetórias que passam perto do centro e cuja estimativa de volta concorda com a de ida. Os quadros extras reutilizam essa seleção. Quando os dois quadros mostram o mesmo fundo em um pixel, a TRE testa se um objeto passou por ele naquele instante. Para preencher o intervalo, exige movimento compatível nos dois extremos e cores semelhantes no objeto. Duas trajetórias podem ser insuficientes em cruzamentos complexos. A etapa adicional também tem custo e não garante ganho em toda GPU. É um algoritmo de fluxo óptico em GLSL, sem rede neural.

`multiplier=2` gera um quadro em 1/2 do intervalo. `3` gera dois, em 1/3 e 2/3. `4` gera três, em 1/4, 1/2 e 3/4. O campo de movimento é calculado uma vez por par real e também pode ser usado pelo upscaling temporal. Os quadros gerados nunca alimentam o histórico. A primeira imagem, mudanças de resolução e cortes precisam de uma nova referência. Em um teletransporte, chame uma vez `be.setFrameInterpolation(True, mode="flow", multiplier=2, cut=True)`. Para desligar, use `be.setFrameInterpolation(False)`.

Com `setFPS(n)` positivo, a janela ativa divide o período em horários de apresentação. A TRE pula um quadro intermediário se, antes de desenhá-lo, já passou mais de metade do seu intervalo. Janelas secundárias não adicionam outra espera ao loop. `setFPS(0)` deixa a saída livre e pode enviar duas imagens quase juntas. `setFPS()` usa a sincronização vertical do driver. Se cada troca esperar uma atualização da tela, o ritmo da simulação pode cair.

O algoritmo precisa dos dois quadros reais. Isso pode aumentar a latência. Controle, rede e física continuam na frequência da simulação. Para jogos sensíveis à resposta dos comandos, compare também com o recurso desligado.

### Como medir

```python
be.flip()
s = be.renderStats()
print(s["realFPS"], s["presentFPS"], s["presentIntervalsMs"])
```

Use a impressão ocasionalmente para não sobrecarregar o terminal. As taxas começam em zero e são atualizadas após pelo menos 250 ms. Em `renderStats()`, `realFPS` conta apresentações reais e `presentFPS` inclui as intermediárias. `presentIntervalsMs` contém os intervalos entre retornos da troca de buffers na janela atual. O compositor e a tela ainda podem descartar imagens.

| Campo | Interpretação |
| --- | --- |
| `interpolatedFrames` e `skippedFrames` | Quadros extras enviados e horários descartados por atraso. |
| `motionPasses` | Uma etapa em `flow`, três em `pyramid` e quatro em `cascade` quando há geração. A contagem também inclui o fluxo do upscaling temporal. |
| `frameGenMs` | Tempo de CPU ao enviar o cálculo do movimento e a interpolação, sem incluir as trocas nem a espera deliberada. |
| `frameGenGpuMs` | Duração na GPU em ms, obtida de forma assíncrona. Retorna -1 sem amostra. |
| `motionObjects` | Desenhos com movimento nativo disponível. |
| `frameGenQuality` | Híbrido com fluxo (1), somente vetores (0) ou outro modo (-1). |
| `intermediateSwapMs` e `framePacingMs` | Tempo nas trocas intermediárias e tempo de espera deliberada com a interpolação ligada. |
| `scriptMs` | Tempo nos callbacks do grupo, incluindo os desenhos que eles solicitam. |

Os tempos de CPU podem se sobrepor. `frameGenMs` não isola o tempo da GPU. Os contadores de trabalho somam as janelas atendidas pelo mesmo `flip()`.

Rode o benchmark da pasta da V0.32. Ele compara o modo desligado e os seis modos ligados, no mesmo cenário com dois cubos em movimento.

```sh
python tools/benchmark_framegen.py --gpu discrete --size 1280 720 --fps 60 --multiplier 2 --output framegen.json
```

Compare `realFPS` e `presentFPS` com o modo `off`. Para 120 apresentações/s, os percentis 10 e 90 de `swapIntervalMs` devem ficar próximos de 8,33 ms. Se a taxa real cair ou `skipped` subir, experimente `flow`, reduza o multiplicador ou diminua a resolução interna com `setResolution` e upscaling. Aumentar o multiplicador exige mais trabalho.

Para avaliar a margem em uma tela de 144 Hz, faça uma rodada com limite de 72 FPS reais e outra sem limite. Para 200 Hz, experimente 100 reais se houver folga. Use a mesma resolução interna em cada comparação.

```sh
python tools/benchmark_framegen.py --gpu discrete --size 1920 1080 --fps 72 --modes flow pyramid cascade hybrid --output teste-72.json
python tools/benchmark_framegen.py --gpu discrete --size 1920 1080 --fps 0 --modes flow pyramid cascade hybrid --output teste-livre.json
```

O modo `off` entra automaticamente. `presentVsOff` divide as apresentações por segundo do modo atual pelas de `off`. Um valor de 1,6 indica 60% mais apresentações. `realVsOff` faz a mesma conta para a simulação. Se cair para 0,8, o jogo perdeu 20% dos quadros reais por segundo. Para testar com saída em 1080p e renderização em 810p, acrescente `--scale 0.75`. O relatório inclui `size` e `internalSize`. Use `--engine build` para selecionar uma compilação local.

[Resultados medidos e limites dos testes](MEDICOES_STELLA.pt-BR.md)
