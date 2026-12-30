# Stella Octangula V2 · Projetos e renderização

[Mouse 3D, PBR, RT e multiplayer](STELLA_3D_REDE.pt-BR.md) · [API completa](../REFERENCE.md) · [Exemplo de vários scripts](../tools/examples/scripts/) · [Vários scripts e Frame Gen](STELLA_V2.pt-BR.md)

Use o [módulo da V0.32 na main](../Compilations/). Algumas compilações de desenvolvimento também exibem `0.32`. Confira o caminho em `tre.__file__` e use `hasattr(tre, "startServer")` para confirmar que o módulo inclui a API integrada de rede. Na pasta da versão, no Linux, rode `PYTHONPATH=Compilations python3 tools/examples/scripts/main.py`. No PowerShell use `$env:PYTHONPATH="Compilations"` e depois `python tools/examples/scripts/main.py`. Use WASD, espaço para pular, F para comparar modos de Frame Gen e Esc para sair.

## Um projeto com vários arquivos

Mantenha a janela e o único loop em `main.py`. Coloque lógica de movimento e física em `fixed_update`. Se o personagem precisa responder uma vez ao pressionar uma tecla, capture o evento em `update` e consuma o pedido apenas uma vez na física. Uma entrada consultada a cada passo pode repetir o mesmo disparo.

```python
# main.py
from pathlib import Path
import tre as be

be.start(1280, 720, "Stella")
try:
    game = be.loadScripts(Path(__file__).parent, "player", watch=True)
    while be.running() and not be.keyPressed("escape"):
        be.flip()
finally:
    be.quit()
```

```python
# player.py
import tre as be

def start(game):
    if "player" not in game.shared:
        ball = be.loadSphere(pos=(0, 0, -5))
        ball.addPhysics("dynamic", "sphere", gravity=False)
        be.setCCD(ball)
        game.shared["player"] = ball

def fixed_update(game, dt):
    axis = be.keyDown("d") - be.keyDown("a")
    game.shared["player"].velocity(3 * axis, 0, 0)

def render(game):
    game.shared["player"].render()
```

- Cada `flip()` real chama `start` uma vez por ativação inicial, depois `update`, eventos e `render`. Após apresentar a cena, a engine coleta entrada e pode fazer zero ou vários passos de 1/120 s para a próxima imagem. `fixed_update` roda antes da integração automática de cada passo. A pausa e `timeScale` afetam esse relógio. Quadros gerados nunca executam Python.
- `be.stepPhysics(dt)` e `be.stepPhysics2D(dt)` continuam sendo operações manuais. Esses métodos não disparam os scripts. Ao controlar a simulação manualmente, chame também `joint.step(dt)` para juntas criadas com `auto=False`.
- `game.watch(True, interval=.25)` acompanha módulos já importados. Use no desenvolvimento. `game.reload()` força a troca fora de callbacks. A TRE importa o grupo novamente em um pacote separado, valida os hooks e encerra os antigos. Falha de sintaxe ou importação conserva o grupo anterior. Um erro posterior em `start`, efeitos externos de código executado na importação e falhas em `stop` não têm reversão automática. Recursos permanentes podem ficar em `shared`. Referências locais a módulos devem ser obtidas de novo com `game.get`.
- `be.restartScene()` refaz a cena registrada. `be.restart()` encerra a sessão da engine e substitui o processo Python pelos argumentos originais em scripts desktop independentes. Salve o progresso antes. Android usa a solicitação de reinício da Activity. Em interpretadores interativos, web e hosts especiais, prefira reiniciar a cena.

## Prefabs

```python
enemy = be.loadPrefab({
    "model": {"obj": "cube", "color": [220, 95, 62]},
    "physics": {"body": "dynamic", "collider": "box"},
    "data": {"hp": 100}
})
enemies = [enemy.spawn((i - 4, 1, -9)) for i in range(9)]
enemies[0].data["hp"] -= 10
# A cada quadro, se o prefab não tiver um script de desenho
for actor in enemies:
    actor.render()
```

O mesmo dicionário pode ser salvo em JSON. `be.loadPrefab("enemy.tre")` procura um `prefab.json` na raiz de um projeto empacotado com `be.packProject`. Apenas a lista explícita `"scripts": ["enemy", "effects"]` inicia módulos durante o spawn. Cada grupo recebe `game.shared["instance"]`, `["model"]`, `["data"]` e `["sounds"]`. Declare sons com `"sounds": {"hit": "fx/hit.wav"}`. Use somente projetos confiáveis. Inclua o JSON, os scripts e seus recursos em `--asset` ou empacote a pasta completa como projeto.

Cada instância possui um modelo raiz e estado independente. Crie componentes adicionais nos hooks. `actor.close()` remove uma instância. `enemy.close()` remove todas as instâncias do molde. A troca de cena libera os prefabs automaticamente. Para milhares de objetos sem comportamento individual, use os lotes de instâncias da engine.

## Gameplay, física e ferramentas

| Recurso | Como usar | Limite atual |
| --- | --- | --- |
| Máquina de estados | `ai = be.stateMachine(model, fade=.2)`, `ai.add("idle", animation="Idle")`, `ai.change("idle")`, `ai.update(dt)` | Uma função de atualização pode retornar o nome do próximo estado. A transição usa a mistura de clipes já existente. |
| Busca A* | `be.findPath([[0,1],[0,0]], (0,0), (1,1), diagonal=True)` | Células verdadeiras bloqueiam. A diagonal respeita cantos. Retorna lista vazia se não encontrar caminho. |
| NavMesh | `nav = be.createNavMesh(piso, maxSlope=45)`, `nav.path(inicio, fim)` | Use uma superfície de navegação triangulada. A busca atravessa pontos médios de arestas compartilhadas. `nav.block(id)` fecha uma face. Reconstrua se a malha mudar. Sem desvio automático de multidões. |
| CCD | `be.setCCD(bala)` | Translação de caixas e esferas ou círculos dinâmicos contra caixas e esferas estáticas. Malhas, cápsulas, pares móveis e rotação contínua ficam no solver discreto. Use velocidade. Teletransporte não é varrido. |
| Juntas | `be.createJoint(a, b, "spring", length=2, stiffness=90, damping=7)` | Também aceita `distance`, `rope` e `hinge`. A dobradiça limita o movimento das origens a um plano e uma distância. Sem limites de torque ou motor de veículo. |
| IK | `be.solveIK(model, ["Waist","Chest","Suit"], alvo)` | FABRIK em espaço do modelo. Retorna erro residual. Substitui deslocamentos locais na cadeia, sem limites anatômicos ou correção de orientação. |
| Ragdoll | `doll = be.createRagdoll(model, nodes)`, `doll.render()`, `doll.close()` | Experimental. Esferas e juntas de distância controlam posições do esqueleto pausado. Não possui restrições angulares humanas. |
| Debug | `be.debugDraw(player, rays=[(a,b)], vectors=[(p,v)], contacts=[q], bounds=[(lo,hi)])` | Desenha caixas dos corpos e dados fornecidos pelo jogo. O contato exato e o volume de câmera não são coletados automaticamente. |
| Streaming | `world = be.streamWorld(loader, size=64, radius=2, budget=2)`, `world.update(be.camera.pos())` | O loader recebe inteiros X,Z. A margem de retenção é uma célula. O orçamento limita a quantidade de cargas por chamada. O loader roda na thread do jogo. |
| Áudio | `mix = be.audioMixer()`, `mix.play("fx", sound)`, `mix.volume("fx", .4)` | Barramentos de volume para vozes ativas, pausadas e futuras. |
| Idiomas | `tr = be.translations({"pt":{"go":"Jogar"},"en":{"go":"Play"}})`, `tr.select("pt")`, `tr("go")` | Aceita arquivo JSON. Chaves ausentes usam o idioma de reserva e depois a própria chave. |

## Interface no jogo

Crie `ui = be.createUI(font, size=(1280,720))` uma vez, passando uma fonte de `be.loadFont`. Sem fonte, os controles funcionam sem rótulos. Inicie `nome = ""` e `volume = 1.` antes do loop. A cada quadro, antes do `flip`, desenhe os controles.

```python
ui.begin()
nome = ui.textBox("nome", (40, 50, 320, 40), nome)
volume = ui.slider("volume", (40, 110, 320, 20), volume)
ui.progress("energia", (40, 160, 320, 16), .8)
if ui.button("Jogar", (40, 220, 160, 48)):
    print(nome, volume)
```

Use IDs únicos e retângulos `(x,y,largura,altura)`. A interface acompanha a proporção do projeto. Há suporte a mouse, toque simples, Tab, Enter, setas e A/Y no controle para ativação e foco. As caixas aceitam texto SDL e Backspace.

## Gráficos experimentais no desktop

```python
be.setFPS(72)
be.setFrameInterpolation(True, mode="hybrid", multiplier=2)
# Opcional, para testar separadamente depois de medir o Frame Gen
be.setPostEffects(hdr=True, exposure=1., taa=True, ssao=.45, ssr=.3)
```

Ative antes de desenhar. `be.setPostEffects()` desativa os efeitos opcionais. O modo híbrido mantém os vetores e a composição de HUD até desligar a interpolação. A configuração é por janela. Comece com raster comum, sem filtros personalizados, RT ou distorções de câmera que mudem as coordenadas da imagem.

- **Hybrid** usa a posição de cada vértice no quadro atual e no anterior. A textura de movimento também armazena profundidade logarítmica e rugosidade. Mudanças de superfície rejeitam amostras anteriores. O agrupamento automático de modelos rígidos preserva os vetores individuais. Fluxos explícitos de instâncias, transparência, áreas sem geometria e modelos com skinning de GPU dependem mais do fluxo óptico. A interface é composta sobre as apresentações reais e sintéticas. Os comandos continuam na taxa real.
- **Qualidade adaptativa** reduz a geração ao deslocamento nativo quando há atrasos repetidos ou custo elevado. Áreas sem vetor aproveitável recebem a imagem atual nessa condição. Após 45 quadros com folga o modo completo volta a ser testado. Passe `adaptive=False` em `setPostEffects` para manter o fluxo ativado.
- **PBR** usa `be.setPBR(model, metallic=.6, roughness=.3, occlusion=1.)` com luzes do raster, GGX, Fresnel e mascaramento. Aceita parâmetros escalares e um mapa `orm=` por modelo. [Uso no raster e no RT híbrido](STELLA_3D_REDE.pt-BR.md#materiais-e-raios). Materiais importados não recebem automaticamente mapas metallic-roughness ou iluminação de ambiente por cubemap.
- **HDR** usa alvo RGBA16F e mapeamento de tons para saída SDR. **TAA** alterna quatro deslocamentos de amostragem e limita o histórico à vizinhança atual. **SSAO** estima oclusão em seis direções. **SSR** busca reflexos em até 24 passos na tela. Podem ocorrer rastros nas bordas e faltar informação fora da tela.
- **Probes** usam `luz = be.bakeProbes([(0,1,0),(4,1,0)], rays=64)` e `luz.apply(model)`. Os raios consultam os colisores para estimar visibilidade do céu e uma reflexão difusa aproximada. Reaplique após mover o modelo. `luz.samples` pode ser salva como JSON e recarregada com `be.LightProbes(amostras)`.
- **Texturas virtuais** usam `tiles = be.virtualTexture(loader, pages=64)`. O loader recebe X,Y,mip e devolve caminho ou textura. Use `tiles.page(x,y,mip)` em uma superfície ou `tiles.render((x,y,w,h),size=256)` para mosaicos 2D. É um cache de páginas controlado por software. O jogo seleciona os níveis. Objetos em uso e o cache geral de texturas ainda podem reter memória.
- **Cache de shaders** depende de suporte do driver a binários. Configure `TRE_SHADER_CACHE` antes de abrir o jogo, apontando para uma pasta privada e confiável. O cache considera fontes e identificação do driver e recompila em caso de falha.
- **Preparação paralela** com `be.setRenderThreads(2)` ativa ordenação de materiais e divide sequências opacas de pelo menos 2.048 envios em duas partes. O contexto OpenGL continua na thread principal. Use `be.setRenderThreads(1)` e `be.setMaterialSorting(False)` para retornar ao padrão.

## Medição

Leia `be.renderStats()` depois do `flip()`. `frameGenGpuMs` usa pares de timestamps de GPU assíncronos. Pode refletir um quadro anterior. `-1` indica amostra ausente. `frameGenMs` mede o envio na CPU. `frameGenQuality` vale 1 com fluxo híbrido, 0 com vetores apenas e -1 fora do modo. `motionObjects` conta desenhos com transformação anterior disponível. Compare também `skippedFrames`, `realFPS` e `presentFPS`. Os retornos de swap não medem latência física nem confirmam a exibição pelo monitor.

```bash
python3 tools/benchmark_framegen.py --gpu discrete --size 1920 1080 --fps 72 --multiplier 2 --modes flow cascade hybrid --output 144hz.json
python3 tools/benchmark_framegen.py --gpu discrete --size 1920 1080 --fps 100 --multiplier 2 --modes flow cascade hybrid --output 200hz.json
```

Repita com `--scale .667` para isolar o custo da resolução interna. Se a taxa real cair ou o intervalo entre apresentações ficar instável, use o modo mais leve ou desligue a geração.
