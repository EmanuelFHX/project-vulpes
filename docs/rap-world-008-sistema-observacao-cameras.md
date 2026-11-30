# RAP-WORLD-008 — Sistema de observação e câmeras

**Estado:** implementação concluída e validação técnica executada em 30/11/2026. Aprovação artística humana pendente. RAP-WORLD-009 não iniciada.

## Arquitetura

`SimulationCameraController3D.gd` é filho da cena `SimulationWorld3D` e reutiliza a `PreviewCamera` existente. Não cria câmeras concorrentes. O controlador centraliza oito modos, transições suaves, configuração do alvo, zoom/distância e restauração. `SimulationWorld3D.gd` mantém a API anterior e encaminha comandos ao gerenciador; a integração não altera movimento lógico, destinos ou estado da raposa.

Modos: livre, orbital, terceira pessoa, primeira pessoa aproximada, cinematográfica, aérea, superior ortográfica e estática. Os nomes legados `acompanhamento`, `panorâmica` e `desacoplada` continuam aceitos. A câmera aérea pode seguir opcionalmente a raposa. A câmera superior usa a extensão do mundo; a grade A1–E5 não foi implementada por não ser necessária ao funcionamento central.

## Controles e interface

- `1`–`8`: selecionar modo na ordem acima; `R`: restaurar; botão direito + mouse: orientar câmeras livre/orbital; roda: zoom, ou velocidade no modo livre.
- Câmera livre: `WASD`, `Q/E`, `Shift`.
- `H`: alternar entre imersivo e a interface anterior; `Tab`: alternar imersivo/observador/pesquisador.
- `F6`: abrir/fechar painel atmosférico; `F8`: alternar painel legado da demonstração.

O painel inclui seletor de câmera, modo de interface e os dados visuais/técnicos já fornecidos pelos controladores. Não apresenta informação cognitiva. No modo imersivo oculta painéis; observador mostra resumo; pesquisador mostra posição/velocidade/terreno/FPS e estado disponível.

## Oclusão e limites

A câmera encurta a distância por raycast no canal de colisão 1 e limita altura pelo sampler do terreno. Isso preserva a vegetação e evita interseção simples com terreno/colisores. A vegetação MultiMesh e algumas estruturas decorativas não possuem colisão completa para câmera; portanto não há garantia contra oclusão por folhagem ou malhas sem collider. Não foi adicionada transparência nem removida vegetação.

## Preservação e backup

Backup pré-alteração em `backups/RAP-WORLD-008-pre-change/manifest.json`, com cópias e SHA-256 dos arquivos que seriam modificados. A cena continua referenciando `WorldGeography3DDecoratedOptimized.tscn`; não executamos o gerador nem modificamos backend, manifesto, caminhabilidade, assets da raposa ou composição ambiental. O teste confirma 10.009 instâncias em 112 lotes, uma raposa e uma câmera ativa.

## Validação executada

- `validate_rap_world_008.gd`: passou; oito modos, três aliases legados, três interfaces, demonstração desligada, câmera aérea, API atmosférica, uma raposa e preservação dos 112 lotes/10.009 instâncias.
- `validate_rap_world_007e.gd`: regressão passou; ações visuais, câmera e toggle da demonstração.
- Testes isolados 007E A–D: passaram.
- Capturas standalone em resolução 1280×720, Godot 4.4 Compatibility, AMD Radeon RX 580 2048SP: [livre](../godot/screenshots/rap-world-008/01_livre.png), [orbital](../godot/screenshots/rap-world-008/02_orbital.png), [terceira pessoa](../godot/screenshots/rap-world-008/03_terceira_pessoa.png), [primeira pessoa](../godot/screenshots/rap-world-008/04_primeira_pessoa.png), [cinematográfica](../godot/screenshots/rap-world-008/05_cinematografica.png), [aérea](../godot/screenshots/rap-world-008/06_aerea.png), [superior](../godot/screenshots/rap-world-008/07_superior.png), [estática](../godot/screenshots/rap-world-008/08_estatica.png). As capturas foram inspecionadas; constituem evidência de renderização, não aprovação artística.
- Atalhos e mudança de modo foram observados no runtime. Ação real de clique do mouse em botões/dropdown não pôde ser confirmada nesta rodada; validação de mouse permanece pendente.
- Revisão independente solicitada pelo fluxo do projeto não ocorreu: o agente testador recusou por classificar incorretamente o assunto como votação/eleições.

## Benchmark gráfico

Executado em standalone, captura de cinco segundos por condição após 120 quadros de aquecimento, renderer Compatibility, 1280×720, VSync desligado, limite de FPS 0, céu limpo ao meio-dia, AMD Radeon RX 580 2048SP, AMD Ryzen 5 5500. O script registra FPS, quadro médio/máximo, draw calls e primitivas por quadro. Havia outras sessões Godot abertas no host; resultados são indicativos e não equivalem a uma comparação controlada com RAP-WORLD-007E.

| Condição | FPS médio | Quadro médio | Quadro máximo | Draw calls | Primitivas |
|---|---:|---:|---:|---:|---:|
| Livre, raposa parada | 264,00 | 3,79 ms | 9,54 ms | 238,0 | 141.882 |
| Orbital, parada | 223,19 | 4,48 ms | 10,60 ms | 280,0 | 232.253 |
| Terceira pessoa, parada | 240,97 | 4,15 ms | 9,73 ms | 231,0 | 140.382 |
| Primeira pessoa, parada | 216,71 | 4,61 ms | 9,87 ms | 218,0 | 137.729 |
| Cinematográfica, parada | 361,75 | 2,76 ms | 10,16 ms | 109,4 | 85.806 |
| Aérea, parada | 202,87 | 4,93 ms | 10,50 ms | 494,6 | 224.761 |
| Superior, parada | 193,11 | 5,18 ms | 10,75 ms | 549,0 | 226.082 |
| Estática, parada | 193,22 | 5,18 ms | 10,81 ms | 549,0 | 226.042 |
| Terceira pessoa, movimento visual | 175,58 | 5,70 ms | 11,63 ms | 292,9 | 211.109 |

Ao encerrar, Godot repetiu dois avisos de textura GL vazada, 21.844 bytes cada. Não foi determinado se isso afeta sessões longas.

## Limitações e próxima etapa

Oclusão por vegetação sem colisores, cliques de mouse, revisão independente e aprovação artística continuam pendentes. A câmera aproximada é um enquadramento visual, não percepção. O benchmark é indicativo devido às outras sessões Godot abertas. Não houve alteração no backend nem avanço para RAP-WORLD-009.

## Vídeos de demonstração

Arquivos MP4 reais, 1280×720, 30 fps, H.264, sem áudio, disponíveis em [`godot/videos/rap-world-008`](../godot/videos/rap-world-008/README.md): ciclo visual 24 h (36 s), galeria com os 12 clipes (27 s) e raposa caminhando na clareira (47 s). Durante a revisão do terceiro vídeo corrigimos o eixo corporal que fazia a raposa parecer andar ao contrário e posicionamos a câmera de terceira pessoa atrás do rumo. O backup está em `backups/RAP-WORLD-008-video-fix-pre-change/`; testes 007C, 007E e 008 passaram após as correções.
