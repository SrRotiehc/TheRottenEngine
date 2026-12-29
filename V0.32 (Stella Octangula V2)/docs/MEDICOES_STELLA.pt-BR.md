# Medições da V0.32 · Stella Octangula V2

[Guia de uso](STELLA_V2.pt-BR.md) · [Código do benchmark](../tools/benchmark_framegen.py) · [Regressões de imagem](../tests/upscaling.py)

## Intervalos de apresentação

A V0.31 podia apresentar a imagem intermediária e a real em sequência e esperar depois das duas. Uma média de 120 apresentações por segundo podia esconder uma imagem intermediária muito curta. A V0.32 distribui as apresentações no período de um quadro real quando há limite de FPS positivo.

Teste em Linux x86-64, CPython 3.12, SDL offscreen, Mesa llvmpipe com LLVM 19 e quatro threads. Um quadrado de 40 × 40 pixels avança dois pixels por passo em uma janela de 320 × 180. O teste registra o relógio monotônico no retorno de `SDL_GL_SwapWindow` em 100 iterações. Para comparar os módulos portáteis em `blend` com limite de 60 FPS e multiplicador 2, usamos os 120 últimos intervalos.

| Versão | Apresentações/s | Percentil 10 | Percentil 90 |
| --- | ---: | ---: | ---: |
| V0.31 | 120,04 | 0,402 ms | 16,674 ms |
| V0.32 | 120,00 | 8,328 ms | 8,340 ms |

O ganho observado aqui foi a regularidade. Não houve medição de latência de entrada, varredura física da tela ou descarte pelo compositor.

## Custo em 720p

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

| Deslocamento em pixels | `blend` | `flow` | `pyramid` |
| --- | ---: | ---: | ---: |
| 24 horizontal | 4,98 | 4,45 | 0,11 |
| 32 horizontal | 6,65 | 5,62 | 1,21 |
| 24 horizontal e 4 vertical | 5,32 | 4,51 | 1,00 |
| 36 horizontal | 7,48 | 5,74 | 1,22 |

São quatro movimentos sintéticos rápidos. Movimentos curtos podem favorecer o `flow`. Oclusões, texto, folhagem e mudanças bruscas de iluminação pedem avaliação dentro do próprio jogo.
