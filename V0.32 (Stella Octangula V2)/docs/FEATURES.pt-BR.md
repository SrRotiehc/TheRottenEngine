# Recursos da TheRottenEngine (TRE)

**V0.32 · Stella Octangula V2** | [English](../FEATURES.md) | [Documentação completa](../README.md)

Visão geral dos recursos da versão atual, agrupados por área. Recursos experimentais e opcionais estão identificados.

[Gráficos e renderização](#gráficos-e-renderização) · [Câmeras, janelas e composição](#câmeras-janelas-e-composição) · [2D, modelos e animação](#2d-modelos-e-animação) · [Física e consultas espaciais](#física-e-consultas-espaciais) · [Entrada e execução do jogo](#entrada-e-execução-do-jogo) · [Áudio, vídeo e captura](#áudio-vídeo-e-captura) · [Multiplayer e rede](#multiplayer-e-rede) · [Projetos, salvamento e ferramentas](#projetos-salvamento-e-ferramentas) · [Plataformas e distribuição](#plataformas-e-distribuição)

## Novidades da Stella

[Guia de uso e limitações](STELLA_GAMEPLAY.pt-BR.md) · [Exemplo de vários scripts](../tools/examples/scripts/)

- Scripts com passo fixo, recarga durante o jogo, reinício, prefabs, estados, interface e traduções.
- Colisão contínua para primitivos, juntas, IK, ragdoll por posições, desenho de diagnóstico, busca A* e malhas de navegação.
- Streaming por regiões, texturas em páginas, mixer por canais, cache opcional de shaders e ordenação paralela.

## Gráficos e renderização

- **Renderização 2D e 3D:** sprites, HUD, formas primitivas e modelos importados; renderizador nativo em C++ com OpenGL 3.3 no desktop.
- **Iluminação e sombras:** sol direcional, luz ambiente, luzes pontuais e spots ligados a modelos, mapas de sombra configuráveis e iluminação indireta aproximada no raster.
- **Ray tracing em tempo real:** ativação global ou cenas independentes, reflexos e sombras, renderização GPU OpenGL e ray queries Vulkan opcionais em dispositivos compatíveis (incluindo NVIDIA RTX), além de exportação de imagens por ray tracing na CPU. O RT global acompanha poses animadas. O modo híbrido OpenGL aceita texturas por submaterial, recortes, normais, emissão, brilho e GGX/ORM. Lotes incompatíveis voltam ao raster.
- **Upscaling:** reconstrução bilinear, nearest, fast, adaptive e temporal; nitidez e histórico temporal ajustáveis. Há também resolução interna dinâmica.
- **[Frame Gen](STELLA_V2.pt-BR.md#frame-gen)** usa os modos blend, guarded, flow, pyramid, cascade e hybrid (desktop). Escolha 2×, 3× ou 4×. A janela ativa distribui as apresentações com limite de FPS positivo. A simulação conserva seu próprio ritmo.
- **[Múltiplos scripts](STELLA_V2.pt-BR.md)** com módulos Python isolados por grupo, imports relativos, estado compartilhado, [eventos entre arquivos](STELLA_V2.pt-BR.md#eventos-entre-arquivos), callbacks por cena e empacotamento de dependências locais.
- **Efeitos visuais:** reflexos planares, nuvens volumétricas procedurais por ray marching, superfícies líquidas por ondas e deformação de malhas; são implementações específicas, não simuladores gerais de fluidos ou clima.
- **Materiais e texturas:** mapas de normais, transparência e recortes de alfa no raster, troca de texturas/materiais em tempo de execução, filtragem configurável e formatos/compressão GPU compatíveis. PBR com GGX e probes de iluminação difusa. HDR com saída SDR, TAA, SSAO e SSR em testes no desktop.

[Mais detalhes: Ray tracing e renderização](../docs/REALTIME.md)

## Câmeras, janelas e composição

- **Controle de câmera:** rotação livre em três eixos, yaw e pitch relativos ao roll, vínculo com modelos, FOV, projeção/desprojeção, tremor e longa distância de renderização.
- **Visões independentes:** múltiplas janelas e câmeras, alvos de renderização persistentes, imagens de câmera em superfícies 3D, HUD em superfícies e transições de textura 2D/3D.
- **Pós-processamento:** ajustes de cor da câmera, foco/blur, filtros personalizados de câmera e shaders de fragmento GLSL por HUD; certos efeitos de profundidade requerem o depth do raster.
- **Tela e camadas:** modos janela/tela cheia/exclusivo, resolução interna, camadas fundo/mundo/HUD/overlay, máscaras de alfa e luminância, composição multicamada e renderização offscreen oculta (sem apresentação na tela).

[Mais detalhes: Câmera e interface](../API.md#camera-and-interface)

## 2D, modelos e animação

- **Recursos 2D:** formas prontas, pivô, rotação, escala e opacidade por objeto, sprite sheets e imagens animadas, atlas de textura com bordas, grupos HUD e tilemaps em camadas (ferramenta).
- **Recursos 3D:** malhas prontas e esferas modulares; importação de OBJ/MTL, glTF/GLB, FBX, DAE, 3DS, PLY e STL com limites de cada formato.
- **Animação e geometria:** animação por nós e esqueleto, troca de clipes, edição de hierarquia, extração de triângulos e corte de malha estática por plano, troca de malhas e exportação OBJ. Cortes por plano ficam abertos.
- **Instâncias e cópias:** instanciamento dinâmico e persistente, clones independentes, modelos repetidos, grupos com spawn, billboards e LOD por distância.
- **Texto e partículas:** fontes 2D editáveis, texto 3D realmente extrudado, pools de partículas 2D/3D, rajadas, emissão contínua, gravidade, wrapping e propriedades ao longo da vida.

[Mais detalhes: Geometria e materiais](../API.md#geometry-and-materials)

## Física e consultas espaciais

- **Física de corpos rígidos 2D e 3D:** corpos dinâmicos/estáticos, gravidade, movimento linear e angular, forças, impulsos, atrito, restituição e eventos de contato.
- **Colisão por malha:** colisor opcional por triângulos com BVH baseado na geometria real, preservando buracos e concavidades para pares de colisão compatíveis; também há colisores primitivos.
- **Controlador de personagem:** cápsula com caminhada, aceleração, frenagem, deslizamento, salto, degraus, agachamento e limite de inclinação.
- **Consultas:** raycasting 2D/3D, raios 3D em lote, consultas de sobreposição/contato, camadas, máscaras de colisão e sensores.
- **Ambiente e precisão:** vento 2D/3D configurável, resistência do ar opcional, impulsos e alturas de superfícies líquidas e origem flutuante para mundos grandes.

[Mais detalhes: Física 3D](../README.md#3d-physics)

## Entrada e execução do jogo

- [Mouse 3D](STELLA_3D_REDE.pt-BR.md#clicar-e-arrastar) para selecionar, clicar e arrastar com base na pose atual ou nos colisores.

- **Entrada:** teclado, mouse, captura relativa/trava central, eixos/botões de controle e vibração, multitoque e gestos, sensores compatíveis e mapeamento de ações configurável.
- **Ciclo de vida do jogo:** cenas com gerenciamento de recursos, reinício de cena, pausa, escala de tempo, delta time, temporizadores e alterações graduais de valores.
- **Matemática e geração procedural:** vetores, interpolação, easing, remapeamento, ruído com seed e geradores aleatórios determinísticos independentes com estado serializável.
- **Controles de desempenho:** seleção de GPU e perfis de compatibilidade opcionais, decodificação/pré-carregamento assíncrono de recursos, limites de cache, warmup de GPU, instanciamento em células estáticas, culling, profiler e estatísticas de quadros.

[Mais detalhes: Guia de entrada](../docs/INPUT.md)

## Áudio, vídeo e captura

- **Áudio:** recursos WAV, AIFF, MP3, FLAC e Ogg Vorbis reutilizáveis, reprodução/loop/pausa, volume geral e por voz, áudio espacial, pitch e distorção suave.
- **Vídeo e imagens:** texturas de vídeo e imagens animadas em 2D/3D, com áudio/alfa opcionais para mídias desktop compatíveis; formatos estáticos incluem PNG, JPEG, BMP, TGA, WebP, DDS, KTX/KTX2 e RGBE HDR convertido para a faixa de exibição.
- **Criação e captura:** screenshots do framebuffer, imagens RGBA em memória, recorte e salvamento PNG/JPEG, gravação WAV PCM, gravação limitada de quadros e edição/exportação/mux de mídia via FFmpeg local (quando instalado).
- **Captura de dispositivos:** entrada explícita de áudio e captura de câmera desktop com dispositivos/backends compatíveis; Android possui recursos de mídia nativos separados, sem equivalência integral ao desktop.

[Mais detalhes: Mídia e exportação](../API.md#offscreen-rendering-images-geometry-and-offline-export)

## Multiplayer e rede

- [Jogo e servidor em dois scripts](STELLA_3D_REDE.pt-BR.md) com estado autoritativo, TLS mútuo e mapeamento automático opcional de porta TCP via NAT-PMP.

- **Ferramentas opcionais de multiplayer:** servidores/clientes TCP autoritativos, matchmaking por modo/região/nível, gerenciamento de salas e reconexão.
- **Sincronização:** estados de física 2D/3D autoritativos no host, snapshots, compressão delta e interpolação/reconciliação adaptativa. O acesso remoto exige TLS mútuo. A hospedagem e eventuais relays ficam a cargo do jogo.

[Mais detalhes: Hospedagem própria e sincronização de física](../tools/networking/HOSTING.md)

## Projetos, salvamento e ferramentas

- **Arquivo de projeto (.tre):** reúne assets e scripts em um arquivo com checksums; permite verificar, inspecionar, visualizar e extrair via CLI ou visualizador gráfico opcional. Abrir não executa o código do projeto.
- **Persistência:** salvamento atômico JSON/TXT, armazenamento restrito ao aplicativo, gerenciamento de arquivos e diagnóstico de sistema sem identificação.
- **Ferramentas de desenvolvimento:** assinaturas de tipos Python, verificação de compatibilidade de assets, códigos de erro estruturados, relatórios locais de bugs e benchmarks.

[Mais detalhes: Formato de projetos .tre](../tools/PROJECT_FORMAT.md)

## Plataformas e distribuição

- **Desktop:** módulos nativos Linux e Windows para x64 e ARM64, CPython 3.11–3.15 com GIL. Seleção de GPU integrada/dedicada, suporte explícito ao Mesa, compilações portáteis e ferramentas locais de wheels.
- **Empacotamento de jogos desktop:** pacotes locais Linux .run e Windows com launcher .exe, assets e runtime Python opcional fornecido pelo desenvolvedor; não é um instalador universal.
- **Android (experimental):** runtime nativo GLES 3.0/3.2, Python embarcado, ferramentas de exportação APK/AAB e XAPK, múltiplas ABIs e entrada mobile. Verificação em emuladores/compilação não garante compatibilidade com aparelhos físicos.
- **Web (experimental):** exportação WebAssembly/WebGL2 com subconjunto testado de gráficos, entrada, assets e persistência; não equivale à API completa de desktop.
- **Licença de código aberto:** MIT para o código/documentação originais da engine; permite modificação, redistribuição e uso comercial conforme os avisos de licença. Termos de terceiros continuam aplicáveis.

[Mais detalhes: Compatibilidade e distribuição](../tools/COMPATIBILITY.md)
