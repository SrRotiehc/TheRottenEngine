# Primeiros passos com TheRottenEngine (TRE)

**V0.32 · Stella Octangula V2** | [Múltiplos scripts e Frame Gen](STELLA_V2.pt-BR.md) | [English](GETTING_STARTED.md) | [Guia completo](GUIA.pt-BR.md)

Nunca usou a TRE? Comece por aqui. Você só precisa saber o básico de Python. Não é necessário aprender C++ nem compilar a engine.

## 1. Prepare uma pasta para o jogo

1. Instale o Python 3.12, 3.13, 3.14 ou 3.15 de 64 bits. O Python 3.11 também funciona com um módulo específico.
2. Use a pasta [Compilations](../Compilations/) desta versão ou baixe o arquivo da sua plataforma no [fluxo de compilação da V0.32](https://github.com/SrRotiehc/TheRottenEngine/actions/workflows/stella-v2-portable.yml?query=branch%3Adev%2Fv0.32). No Linux, procure os módulos na subpasta `raw` do pacote.
3. Crie uma pasta chamada `MeuJogo`. Copie para ela somente os arquivos da sua plataforma:

| Sistema (x64) | Python 3.12–3.15 | Python 3.11 |
| --- | --- | --- |
| Linux | `tre.abi3.so` | `tre.cpython-311-x86_64-linux-gnu.so` |
| Windows | `tre.pyd` e `SDL2.dll` | `tre.cp311-win_amd64.pyd` e `SDL2.dll` |

Se usa Python ARM64, escolha os arquivos correspondentes da subpasta `arm64`. Veja a [tabela completa](GUIA.pt-BR.md#instalação).

Crie um arquivo de texto chamado `main.py` nessa mesma pasta (não o chame de `tre.py`).

## 2. Abra sua primeira janela

Cole em `main.py`:

```python
import tre as be

be.start(800, 450, "Meu primeiro jogo")

while be.running():
    be.flip()

be.quit()
```

Abra o terminal nessa pasta e rode `python main.py` no Windows ou `python3 main.py` no Linux. Uma janela vazia deverá abrir. Feche-a normalmente.

- `import tre as be`: carrega a engine.
- `start`: cria a janela.
- `while be.running()`: repete o código enquanto o jogo está aberto.
- `flip()`: apresenta a imagem e atualiza os eventos.
- `quit()`: encerra a engine.

## 3. Faça um objeto 2D se mover

Substitua o conteúdo de `main.py` pelo exemplo:

```python
import tre as be

be.start(800, 450, "Movimento 2D")
be.setFPS(60)

player = be.loadHud("circle", pos=(100, 200), size=(40, 40),
                    color=(100, 200, 255))
x = 100.0

while be.running():
    if be.keyDown("Right"):
        x += 200 * be.deltaTime()
    if be.keyDown("Left"):
        x -= 200 * be.deltaTime()

    player.pos(x, 200)
    player.render()
    be.flip()

be.quit()
```

Use as setas esquerda e direita. `loadHud` cria o objeto 2D, `pos` muda sua posição e `render` o desenha. `deltaTime()` retorna o tempo do quadro em segundos: multiplicá-lo pela velocidade mantém o movimento aproximadamente igual em diferentes FPS.

**Experimente:** altere a cor, o tamanho ou a velocidade. Para usar uma imagem, troque `"circle"` por `"player.png"` e coloque a imagem na pasta do jogo.

## 4. Faça seu primeiro objeto 3D

Substitua o código novamente:

```python
import tre as be

be.start(800, 450, "Meu primeiro 3D")
be.setFPS(60)

cube = be.loadModel("cube", color=(255, 150, 80))

while be.running():
    cube.rotate(y=60 * be.deltaTime())
    cube.render()
    be.flip()

be.quit()
```

Você verá um cubo girando. Um modelo 3D tem posição `(x, y, z)`: X é horizontal, Y é altura e Z é profundidade. A câmera inicial já aponta para o cubo. Troque `"cube"` por `"sphere"` para experimentar.

### Opcional: upscaling e frame gen

No exemplo do cubo, adicione estas linhas após `be.start()`, antes do loop:

```python
be.setResolution(640, 360)
be.setUpscaling("temporal")
be.setFrameInterpolation(True, mode="flow", multiplier=2)  # opcional
```

O upscaling renderiza abaixo da resolução da janela de 800 × 450 e reconstrói a imagem. O frame gen cria quadros intermediários para suavizar o movimento, sem atualizar a física novamente. Os dois recursos podem ser usados separadamente. Para voltar ao padrão, chame `be.setFrameInterpolation(False)`, `be.setUpscaling()` e `be.setResolution()` antes de desenhar.

Veja [os modos de upscaling e frame gen](GUIA.pt-BR.md#upscaling-e-frame-gen) para escolher o melhor ajuste.

## 5. Próximos passos

Quando conseguir rodar os exemplos, experimente criar um pequeno jogo: um personagem que se move, um alvo e uma pontuação.

- [Teclado, mouse e toque](INPUT.md)
- [Exemplos completos de jogos, física e câmera](GUIA.pt-BR.md)
- [Exemplos da Stella Octangula V2](../tools/examples/)
- [Referência de todas as funções](../REFERENCE.md)

## Se algo não funcionar

- **`ModuleNotFoundError: No module named 'tre'`**: confirme que copiou o módulo correto para a mesma pasta de `main.py` e que o nome não mudou.
- **Biblioteca não encontrada ou falha ao abrir janela**: confira as [dependências e compatibilidade](../README.md#run-a-game). No Windows, mantenha a SDL2.dll junto do módulo e instale o runtime Visual C++; no Linux, verifique SDL2 e zlib. O desktop requer OpenGL 3.3 Core.
- **Janela vazia:** chame `objeto.render()` antes de `be.flip()` em cada quadro.

Não precisa ler toda a API antes de criar seu primeiro jogo. Aprenda as funções conforme precisar.
