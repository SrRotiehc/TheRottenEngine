# Hana V2 · Medições e limites

[Como reproduzir](HANA_V2.pt-BR.md#reprodução-das-medições) · [Validação do código nativo](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52587298859) · [Compilações de desktop](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52586543370) · [Android](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52586543256)

Linux x86_64, CPython 3.12.16, SDL offscreen, Mesa llvmpipe com LLVM 19.1.7 e quatro threads de rasterização. A referência é a V0.30 da revisão `3825dbbf`. Os testes de física e RT usaram builds intermediárias da V0.31 com as respectivas mudanças. A primeira comparação de apresentação usa `33e98bf5`. A seção de movimento local usa `d609c1fb` com a ferramenta de medição de `29d067d8`. As medições locais usam a biblioteca de desenvolvimento na V0.31 e a portátil na V0.30. Contenção de CPU e bibliotecas podem alterar tempos. Nenhum número abaixo prevê FPS de uma RTX, atraso físico da tela ou fluidez em um celular.

## Consultas de física

Cada amostra inclui 512 raios verticais alternando acerto e erro. Cada resposta foi conferida, inclusive a distância do corpo editado. Foram cinco aquecimentos, 25 amostras e três processos por caso. A tabela mostra a mediana dos três p95, em milissegundos. No caso misto há 256 cinemáticos e 768 estáticos e o primeiro corpo muda de posição entre amostras.

| Caso | V0.30 | Hana V2 |
| --- | ---: | ---: |
| 4.096 caixas, chamadas individuais | 19,362 | 0,203 |
| 4.096 caixas, um lote | 0,204 | 0,174 |
| 1.024 caixas, lote misto | 0,809 | 0,193 |
| 4.096 caixas, edição estática | 0,705 | 0,196 |

A suíte nativa também confronta 90 mil consultas com a busca de referência. Os ganhos acima são locais às consultas. A parcela de um jogo gasta em física depende da cena.

### Colisão por malha

Na [revisão ec447f3b](https://github.com/SrRotiehc/TheRottenEngine/commit/ec447f3bd9d90c4b8abb4363293a9752be582064), o teste nativo comparou os resultados de raios e de contato de esferas com uma grade inclinada, girada e transladada. A grade tinha 21.846 triângulos e um espaço vazio a cada três células. As 16.384 posições coincidiram com a referência. O [teste em Python](../tests/mesh_collision.py) cobre abertura, objetos caindo, OBJ importado, sensores, contato simultâneo com chão e parede, troca de geometria e consultas antes de renderizar.

Medição local com o módulo portátil Linux x86_64. Para cada tamanho, criei uma superfície inclinada com `setMesh`, deixei vazias as células em que `(x + z) % 3 == 0` e disparei lotes de 512 raios verticais. A tabela mostra uma criação de colisor e a mediana de 25 chamadas de `raycastBatch` após cinco aquecimentos. Os vértices já estavam na CPU. Criar um colisor para geometria residente apenas na GPU pode exigir também uma leitura inicial.

| Triângulos | Criação de `mesh` (ms) | Lote em `mesh` (ms) | Lote em `box` (ms) | Acertos em `mesh` |
| ---: | ---: | ---: | ---: | ---: |
| 1.366 | 0,225 | 0,170 | 0,117 | 341 |
| 21.846 | 4,329 | 0,191 | 0,114 | 338 |
| 87.380 | 19,574 | 0,224 | 0,116 | 339 |

A caixa registrou os 512 raios em todos os tamanhos, inclusive nos espaços vazios. A malha preservou as aberturas e as alturas da superfície dentro da tolerância de 0,00001 unidade. O custo de construção cresce com o número de faces. Para cenários estáticos, crie o colisor ao carregar o modelo e reutilize-o. Os números não medem a colisão entre duas malhas detalhadas.

## Upscaling e interpolação

O teste desenha um cubo móvel em 1280 × 720 e apresenta em 1920 × 1080. Cada processo descarta cinco interações iniciais e mede 60 chamadas de desenho e `flip()` por configuração. São três processos por versão. O p95 e a mediana abaixo agregam por mediana entre processos. As opções novas só existem na V0.31. Com interpolação, 60 passos de simulação geraram 120 apresentações solicitadas.

| Filtro e interpolação | Mediana V0.30 (ms) | p95 V0.30 (ms) | Mediana V0.31 (ms) | p95 V0.31 (ms) |
| --- | ---: | ---: | ---: | ---: |
| Bilinear sem interpolação | 3,15 | 3,76 | 2,59 | 3,03 |
| Bilinear + blend | 12,01 | 13,16 | 8,31 | 9,37 |
| Bilinear + guarded | — | — | 9,32 | 11,07 |
| Nearest sem interpolação | — | — | 3,50 | 4,55 |
| Fast sem interpolação | — | — | 7,16 | 7,85 |
| Fast + blend | — | — | 13,28 | 14,50 |
| Fast + guarded | — | — | 13,80 | 14,77 |
| Adaptive sem interpolação | 9,88 | 12,08 | 10,36 | 12,31 |
| Adaptive + blend | 20,53 | 23,33 | 17,60 | 19,58 |
| Adaptive + guarded | — | — | 18,19 | 19,31 |

O modo `fast` reduziu o custo comparado a `adaptive` neste teste. O bilinear foi o mais barato. O modo `adaptive` sozinho teve uma pequena piora. Em software, os envios extras custaram mais que os ganhos em número de apresentações. O recurso permanece opcional. Teste com e sem sincronização vertical no hardware de destino antes de habilitá-lo por padrão no jogo.

Em uma borda sintética alinhada aos eixos, o erro absoluto médio por canal foi 16,0 no bilinear e 4,81 no adaptativo. Na passagem de uma região vermelha para preta sem vetor de movimento, o pixel de fundo do teste teve vermelho em torno de 128 no `blend` e 0 em `guarded`. O teste também confere deslocamento conhecido, identidade das pontas da interpolação, troca de tamanho e corte. Esses padrões não cobrem todas as oclusões de jogos reais.

## Upscaling temporal e interpolação por movimento local

O [código nativo d609c1fb](https://github.com/SrRotiehc/TheRottenEngine/commit/d609c1fbdfd7f287cdb749bcbf6c286413ac9c31) foi medido com `python tools/benchmark_display.py --temporal` no mesmo ambiente Mesa por software. Foram três processos com cinco aquecimentos e 60 quadros reais por modo, de 1280 × 720 para 1920 × 1080. A tabela mostra a mediana entre processos de cada estatística de tempo de desenho e apresentação por chamada do jogo.

| Filtro | Interpolação | Mediana (ms) | p95 (ms) | Apresentações solicitadas |
| --- | --- | ---: | ---: | ---: |
| Bilinear | Desligada | 2,93 | 3,18 | 60 |
| Bilinear | Guarded | 9,88 | 11,80 | 120 |
| Bilinear | Flow | 8,50 | 10,02 | 120 |
| Adaptive | Desligada | 9,95 | 12,82 | 60 |
| Adaptive | Guarded | 16,60 | 19,68 | 120 |
| Adaptive | Flow | 17,99 | 20,27 | 120 |
| Temporal | Desligada | 26,36 | 31,97 | 60 |
| Temporal | Guarded | 34,74 | 41,92 | 120 |
| Temporal | Flow | 28,84 | 34,45 | 120 |

A combinação temporal e flow calculou 60 campos de movimento para os 60 quadros reais medidos, com o histórico já preenchido. A cena tem muito fundo estático, o que permite ao shader encerrar parte da busca cedo. O custo pode aumentar com a câmera em movimento. A contagem de apresentações não mede quantas imagens distintas um monitor exibiu. O upscaling temporal teve custo maior que o adaptativo neste ambiente. Compare a latência e o tempo de simulação na GPU do jogo.

O [teste de imagem](../tests/upscaling.py) move dois blocos de 14 × 14 em sentidos opostos, com uma faixa fixa em uma imagem de 84 × 40. O quadro esperado é desenhado com os deslocamentos pela metade. A tabela soma os erros absolutos dos canais RGBA de 8 bits em todos os pixels da imagem. Quanto menor o valor, mais próximo do quadro esperado.

| Deslocamento em pixels | Blend | Guarded | Flow |
| --- | ---: | ---: | ---: |
| (4, 0) | 28.560 | 28.560 | 255 |
| (0, 4) | 28.560 | 28.560 | 1.785 |
| (4, 2) | 40.808 | 40.800 | 4.290 |
| (10, 0) | 71.400 | 71.400 | 9.492 |

Em uma rampa de cinza de 8 × 5 ampliada para 24 × 15, com brilho alternando dois níveis acima e abaixo da referência, o erro médio do canal vermelho foi 2,00 no adaptativo e 1,79 no temporal com duas texturas. O teste também verifica transparência, cortes, uma superfície recém-exposta e pesos inválidos. Os resultados descrevem esses padrões sintéticos. Não representam uma estimativa geral de qualidade em jogos.

Também comparei dois objetos 3D em sentidos opostos com o módulo portátil Linux. A cena usou duas esferas a 320 × 180 e câmera fixa. Renderizei a posição intermediária real e comparei cada canal RGB dessa imagem com o quadro gerado a partir das duas extremidades. A tabela mostra o erro absoluto médio em níveis de 8 bits, incluindo o fundo estático. O modo de RT usou o backend OpenGL da engine, sem retorno ao raster. O driver de ambos foi o llvmpipe.

| Caminho | Movimento horizontal por esfera, em unidades do mundo | Blend | Guarded | Flow |
| --- | ---: | ---: | ---: | ---: |
| Raster | 0,12 | 0,107 | 0,114 | 0,018 |
| Raster | 0,25 | 0,221 | 0,230 | 0,034 |
| Raster | 0,35 | 0,303 | 0,311 | 0,060 |
| RT | 0,12 | 0,088 | 0,093 | 0,012 |
| RT | 0,25 | 0,178 | 0,185 | 0,024 |
| RT | 0,35 | 0,245 | 0,250 | 0,048 |

Nas posições medidas, o erro aumentou com o deslocamento. A imagem gerada por `flow` teve o menor erro nos seis casos. O teste usa fundo preto, iluminação fixa, duas superfícies opacas e pouca sobreposição. A cena de um jogo pode incluir outros tipos de movimento.

## Ray tracing

Cenário OpenGL de 255 cubos e uma esfera, 320 × 180, com leitura da imagem. P95 em ms com três processos, 25 amostras por processo e cinco aquecimentos.

| Mudança por quadro | V0.30 | V0.31 | Resultado |
| --- | ---: | ---: | --- |
| Posição da esfera | 12,04 | 10,91 | Reajuste de limites com a mesma topologia |
| Cor da esfera | 12,06 | 12,44 | De 25 atualizações geométricas para zero |
| Cor do sol | 12,62 | 11,23 | Geometria reutilizada |

As imagens de luz e cor coincidiram byte a byte. Na comparação das duas posições da bola, uma imagem coincidiu e a outra divergiu em 5 dos 57.600 pixels, em bordas de cubos. A maior diferença observada foi de 11 níveis em um canal de 8 bits. A troca de cor elimina trabalho geométrico, mas seu p95 total não caiu neste teste.

O [teste do pacote com Vulkan via Lavapipe](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52463944791) usou cinco aquecimentos e 60 quadros por configuração. As três imagens de conferência produziram o mesmo hash com os dois caminhos em cada resolução.

| Resolução e caminho | p95 do quadro (ms) | p95 da espera Vulkan (ms) | p95 da cópia PBO (ms) | p95 de envio GL (ms) |
| --- | ---: | ---: | ---: | ---: |
| 720p direto | 19,98 | 11,19 | — | 0,82 |
| 720p PBO | 21,70 | 12,38 | 0,54 | 0,90 |
| 1080p direto | 36,89 | 24,34 | — | 2,21 |
| 1080p PBO | 37,41 | 23,27 | 1,13 | 2,47 |

Cada coluna é calculada separadamente. Os percentis não devem ser somados. O caminho direto incorpora a leitura da memória mapeada ao envio. A opção PBO também usa memória de host e ficou mais lenta neste teste. Por isso a opção direta continua padrão. Hardware RTX e compartilhamento direto de memória entre APIs ainda precisam de avaliação.

## HUD e rede

No teste dos 2.048 sprites, incluindo sobreposição e transparência, as imagens com duas texturas separadas e com atlas foram idênticas. O atlas com agrupamento ativo usou uma chamada de desenho. Em outro teste com 2.048 instâncias de um quadrado, a mediana das três medianas de desenho e apresentação foi de 0,823 ms com coleta desligada e 0,840 ms com coleta ligada, sem o gráfico. Cada execução usou 20 aquecimentos e 120 medições. A diferença pequena em uma única máquina não estabelece um teto de custo para outro projeto.

A [simulação de rede](../tools/networking/benchmark_playback.py) usa servidor a 60 Hz, cliente a 120 Hz, 60 segundos úteis e variação adicional de 0 a 18 ms. Mede distância em relação à posição atual do servidor, incluindo o atraso de reprodução. Conta um salto quando a mudança entre amostras excede em mais de 0,08 unidade o deslocamento físico máximo daquela trajetória. Os números descrevem uma simulação determinística.

| Atraso base | Erro p95 padrão | Erro p95 adaptativo | Saltos/min padrão | Saltos/min adaptativo |
| --- | ---: | ---: | ---: | ---: |
| 0 ms | 0,198 | 0,259 | 245 | 7 |
| 50 ms | 0,507 | 0,570 | 245 | 7 |
| 120 ms | 0,945 | 1,007 | 233 | 9 |

A suavização reduz os saltos e acrescenta atraso. A reconciliação é configurável por corpo. Teste as réplicas remotas separadamente do jogador local.

## Escopo de validação

A suíte exercita as 540 chamadas na distribuição portátil Linux. Os testes de versão cobrem dois contextos de janela no mesmo processo, troca de cena 100 vezes, restauração do editor, leitura de pacote em outra pasta, capturas de tela e artefatos por commit. Uma compilação Linux de desenvolvimento ligada ao Assimp do sistema apresentou erro ao ler a rotação de animação de `Scout.gltf`. O módulo portátil com a dependência fixada passou na mesma suíte. Para distribuição, use os módulos portáteis. Não houve estudo de usabilidade com iniciantes, medição de latência em monitor físico ou teste de sessão prolongada em Android físico.


Os quatro alvos de desktop concluíram a compilação. O teste do jogo empacotado passou no Windows x64 com Mesa de teste e no Linux x86_64. O fluxo Android compilou para x86_64 e ARM64 e verificou a renderização em emuladores x86_64 nas APIs 24, 29, 33, 35 com páginas de 16 KB e 36. Uma execução anterior na API 35 registrou a queda dos serviços do emulador. O teste da revisão final do renderizador passou nos cinco perfis.
