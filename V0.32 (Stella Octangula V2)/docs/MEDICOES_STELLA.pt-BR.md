# Medições da V0.32 · Stella Octangula V2

[Guia de uso](STELLA_V2.pt-BR.md) · [Código do benchmark](../tools/benchmark_framegen.py) · [Regressões de imagem](../tests/upscaling.py)

## Comparação com o modo cascade

Em 720p com limite de 60 quadros reais por segundo e multiplicador 2×, `cascade` entregou **104,88 apresentações/s**. Isso representa 19,4% a mais que `pyramid`. O modo `flow` teve o maior número de apresentações e a distribuição de intervalos mais próxima dos 8,33 ms ideais. Para escolher entre eles, confira também o [erro das imagens geradas](#qualidade-do-movimento).

Módulo portátil Linux x86-64 do [commit e3df8c6](https://github.com/SrRotiehc/TheRottenEngine/commit/e3df8c6ca30cf95763ab332fbdf54e43a999b224), CPython 3.12, SDL offscreen e Mesa llvmpipe com LLVM 19.1.7 e quatro threads. Sem GPU dedicada. Dois cubos se movem em sentidos opostos, sem ray tracing. Cada célula mostra a mediana da respectiva métrica em três execuções. Em 720p a 60 FPS com 2×, o `cascade` variou de 101,71 a 112,41 apresentações/s. São seis quadros reais de aquecimento por modo e 120 medidos, exceto nos testes de 4× (90) e sem limite (60). As taxas contam retornos das trocas de buffers. O teste não mede a latência de entrada nem quantos quadros chegam ao monitor.

| 720p, 60 FPS, 2× | Reais/s | Apresentações/s | Extras enviados | Extras pulados | Intervalo p10–p90 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `off` | 60,00 | 60,00 | 0 | 0 | 15,19–18,11 ms |
| `flow` | 59,67 | 119,34 | 120 | 0 | 8,31–8,36 ms |
| `pyramid` | 58,87 | 87,82 | 59 | 61 | 5,21–16,89 ms |
| `cascade` | 58,00 | 104,88 | 104 | 16 | 5,72–12,90 ms |

### Efeito da resolução e do limite de FPS

Apresentações por segundo, incluindo as geradas. Cada linha usa a mesma resolução interna em todos os modos.

| Saída e configuração | Desligado | `flow` | `pyramid` | `cascade` |
| --- | ---: | ---: | ---: | ---: |
| 960 × 540, 72 FPS, 2× | 72,00 | 143,99 | 123,67 | 139,66 |
| 1280 × 720, 60 FPS, 2× | 60,00 | 119,34 | 87,82 | 104,88 |
| 1280 × 720, 30 FPS, 4× | 30,00 | 119,99 | 71,90 | 115,21 |
| 1920 × 1080, 60 FPS, 2× | 60,00 | 96,59 | 51,25 | 51,81 |
| 1920 × 1080, interna 1280 × 720, 60 FPS, 2× | 60,00 | 118,49 | 52,49 | 80,67 |
| 1280 × 720, sem limite, 2× | 1043,04 | 202,67 | 62,02 | 119,77 |

Em 720p a 30 FPS com 4×, houve 29,89 FPS reais no `cascade` e 115,21 apresentações/s. A frequência de atualização dos comandos permaneceu próxima de 30 Hz.

Em 1080p nativo, o `cascade` pulou todos os 120 quadros extras e a simulação caiu para 51,81 FPS. Com renderização interna em 720p e a mesma janela, passou para 59,22 FPS reais e 80,67 apresentações/s. Sem limite, a cena simples já renderizava mais quadros por segundo do que qualquer modo de interpolação conseguiu apresentar. Nesse cenário, deixe a geração desligada.

Para repetir, execute cada comando três vezes na pasta da V0.32. No desktop com uma GPU dedicada, acrescente `--gpu discrete` e confira o campo `gpu` do relatório.

```sh
python tools/benchmark_framegen.py --modes flow pyramid cascade --size 960 540 --fps 72 --frames 120
python tools/benchmark_framegen.py --modes flow pyramid cascade --size 1280 720 --fps 60 --frames 120
python tools/benchmark_framegen.py --modes flow pyramid cascade --size 1280 720 --fps 30 --frames 90 --multiplier 4
python tools/benchmark_framegen.py --modes flow pyramid cascade --size 1920 1080 --fps 60 --frames 120
python tools/benchmark_framegen.py --modes flow pyramid cascade --size 1920 1080 --scale 0.6666667 --fps 60 --frames 120
python tools/benchmark_framegen.py --modes flow pyramid cascade --size 1280 720 --fps 0 --frames 60
```

## Intervalos de apresentação

A V0.31 podia apresentar a imagem intermediária e a real em sequência e esperar depois das duas. Uma média de 120 apresentações por segundo podia esconder uma imagem intermediária muito curta. A V0.32 distribui as apresentações no período de um quadro real quando há limite de FPS positivo.

Teste em Linux x86-64, CPython 3.12, SDL offscreen, Mesa llvmpipe com LLVM 19 e quatro threads. Um quadrado de 40 × 40 pixels avança dois pixels por passo em uma janela de 320 × 180. O teste registra o relógio monotônico no retorno de `SDL_GL_SwapWindow` em 100 iterações. Para comparar os módulos portáteis em `blend` com limite de 60 FPS e multiplicador 2, usamos os 120 últimos intervalos.

| Versão | Apresentações/s | Percentil 10 | Percentil 90 |
| --- | ---: | ---: | ---: |
| V0.31 | 120,04 | 0,402 ms | 16,674 ms |
| V0.32 | 120,00 | 8,328 ms | 8,340 ms |

O ganho observado aqui foi a regularidade. Não houve medição de latência de entrada, varredura física da tela ou descarte pelo compositor.

## Ensaio anterior em 720p, antes do modo cascade

Dois cubos se movem em sentidos opostos. Cada modo começa com seis quadros de aquecimento e continua por 120 quadros reais. A janela usa 1280 × 720, sem ampliação e sem ray tracing. O comando para repetir o cenário com o módulo portátil da própria pasta é

```sh
python tools/benchmark_framegen.py --size 1280 720 --fps 60 --frames 120 --multiplier 2
```

| Modo | Quadros reais/s | Apresentações/s | Extras pulados | Intervalo mediano |
| --- | ---: | ---: | ---: | ---: |
| Desligado | 60,00 | 60,00 | 0 | 16,644 ms |
| `blend` | 60,00 | 120,00 | 0 | 8,333 ms |
| `guarded` | 60,00 | 119,99 | 0 | 8,333 ms |
| `flow` | 59,99 | 119,98 | 0 | 8,333 ms |
| `pyramid` | 59,32 | 91,94 | 54 | 9,732 ms |

O `pyramid` teve menos margem para cumprir os prazos. Um segundo ensaio com `--fps 0 --frames 40` mostrou o custo de gerar imagens quando a cena original já era muito leve. Nesse ensaio, a taxa de apresentação caiu de 1.076/s com o recurso desligado para 189/s com `flow` e 87/s com `pyramid`. O teste foi feito por software, sem GPU dedicada. Não extrapole essas taxas para outro hardware. Meça o jogo completo e observe os intervalos junto da contagem de quadros.

## Qualidade do movimento

O teste em `tests/upscaling.py` compara o ponto médio gerado com uma imagem ideal calculada pelas posições de dois quadrados coloridos de 20 × 20. Eles cruzam um fundo preto em sentidos opostos. Uma faixa verde imóvel deve permanecer intacta. O erro é a média do valor absoluto da diferença por canal RGBA, de 0 a 255, nos 128 × 96 pixels da imagem. Quanto menor, melhor.

| Deslocamento em pixels | `blend` | `flow` | `pyramid` | `cascade` |
| --- | ---: | ---: | ---: | ---: |
| 24 horizontal | 4,98 | 4,45 | 0,11 | 0,11 |
| 32 horizontal | 6,65 | 5,62 | 1,21 | 1,21 |
| 24 horizontal e 4 vertical | 5,32 | 4,51 | 1,00 | 0,98 |
| 36 horizontal | 7,48 | 5,74 | 1,22 | 1,22 |

Nos quatro movimentos acima, o `cascade` igualou o erro do `pyramid` em três e o reduziu ligeiramente em um. Em um teste adicional de 40 pixels na horizontal e 16 na vertical, o erro do `cascade` foi de 3,24 a ¼ do percurso, 4,84 a ½ e 3,24 a ¾. Movimentos curtos podem favorecer o `flow`. Oclusões, texto, folhagem e mudanças bruscas de iluminação pedem avaliação dentro do próprio jogo.
