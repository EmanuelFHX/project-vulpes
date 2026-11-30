# RAP-WORLD-007D — Refinamento corporal e adequação de escala ambiental

**Data:** 30 nov. 2026  
**Estado:** implementação e validação técnica concluídas; aprovação artística pendente.

## Escopo e preservação

Foram inspecionados o controlador visual da raposa, o sampler de geografia e a cena otimizada. O estado preexistente do working tree foi registrado e preservado. Um backup dos controladores 007C e da prévia do mundo foi salvo em `backups/rap-world-007d-before`; os arquivos da raposa e a composição manual não foram editados. O gerador da floresta não foi executado.

A cena experimental clona os recursos MultiMesh apenas em memória. Ela preserva o número, índice, origem e orientação das instâncias, e alterna entre a escala atual e a proposta restaurando o buffer original byte a byte. Não altera a cena definitiva, o manifesto ou a caminhabilidade.

## Auditoria quantitativa

O script mediu a caixa agregada das malhas em espaço de raiz de 150 cenas da biblioteca. As dimensões abaixo usam o eixo Y como altura; a variação dentro de cada categoria é intencional em vários modelos (estágios jovens, mortos, neve e variantes visuais), portanto não caracteriza sozinha erro de importação.

| Categoria | Modelos | Altura mínima | Mediana | Máxima | Leitura |
|---|---:|---:|---:|---:|---|
| Árvores | 94 | 1,91 m | 2,96 m | 5,06 m | A maioria fica abaixo das referências de árvores adultas; a coleção mistura árvores pequenas, mortas e palmeiras. |
| Arbustos | 11 | 0,88 m | 1,24 m | Compatível com a referência de 0,40–1,50 m. |
| Gramas | 12 | 0,22 m | 1,10 m | A categoria inclui milho/cultivos; a mediana não descreve apenas grama ornamental. O modelo usado em massa é alto para a raposa. |
| Flores | 6 | 0,36 m | 1,38 m | Inclui cactus e plantas estruturais; a classificação por pasta não equivale a flores rasteiras. |
| Rochas | 21 | 0,56 m | 0,72 m | Amplitude moderada; verificar escala por contexto, sem correção global. |
| Troncos e tocos | 6 | 0,58 m | 0,62 m | Valores representam altura da caixa, não o comprimento do tronco. Comprimentos chegam a 2,67 m. |

A raposa usa as dimensões de referência documentadas na 007A: **0,577 m de altura e 1,229 m de comprimento**. A grama `grass.tscn` mede **1,013 m**, aproximadamente 1,76× a altura de referência da raposa. O pinheiro `pinetree_1.tscn` mede **2,70 m** e a bétula `birchtree_1.tscn`, **3,574 m**. Essas dimensões são de malha estática; deformação do esqueleto não está incluída.

Inventário lido da cena de autoria existente, sem gerar novamente a floresta: **10.009 raízes gerenciadas**, 9.991 com metadado de caminho de asset e 18 sem esse metadado. Os caminhos registrados somam: grama 7.840, pinheiro 1.092, bétula 253, arbusto 371, rocha 376 e tronco 59. A cena otimizada possui 112 lotes e 10.009 fragmentos/instâncias de malha; fragmentos não são IDs de raiz e não coincidem necessariamente com contagem por asset. A falta de caminho em 18 raízes limita a rastreabilidade do inventário.

Dados completos por modelo e por lote: [scale-audit.json](assets/rap-world-007d/scale-audit.json).

## Galeria e proposta experimental

Criadas [WorldScaleGallery3D.tscn](../godot/scenes/WorldScaleGallery3D.tscn) e sua implementação, junto com a [prévia de mundo](../godot/scenes/WorldScalePreview3D.tscn). A galeria apresenta raposa, gramíneas, planta, arbustos, árvores jovens/adultas, rochas e troncos em piso neutro, com réguas métricas e rótulos de medida. Os botões alternam os conjuntos atual/proposto e os enquadramentos.

Fatores experimentais da cena de mundo:

| Modelo identificado na biblioteca | Altura atual | Fator | Altura proposta |
|---|---:|---:|---:|
| `grass.tscn` | 1,013 m | 0,50× | 0,507 m |
| `pinetree_1.tscn` | 2,70 m | 3,00× | 8,10 m |
| `birchtree_1.tscn` | 3,574 m | 2,25× | 8,04 m |

São fatores por malha observada, não categorias aplicadas indiscriminadamente. Outros modelos permanecem iguais na proposta do mundo. No mundo, 9.186 fragmentos de malha recebem essas alterações. A galeria inclui alternativas adicionais identificadas no código, sem mudar a cena do mundo. A proposta torna a raposa mais legível na clareira, mas a grama de 0,507 m ainda fica próxima da altura corporal e pode ocultar patas conforme o ângulo. As árvores ampliadas produzem sobreposição de copas e obstrução de troncos em áreas densas. Recomenda-se revisão artística antes de qualquer adoção permanente; nenhuma aprovação artística foi presumida.

Capturas da galeria: [visão geral](assets/rap-world-007d/galeria-escala-comparacao.png), [árvores e arbustos](assets/rap-world-007d/galeria-escala-arvores-arbustos.png), [gramíneas e raposa](assets/rap-world-007d/galeria-escala-gramas-raposa.png).

## Movimento, contato e obstáculos

O `FoxMovementController3D` mantém separados o comando externo de velocidade, a velocidade visual suavizada e o multiplicador de playback. A chamada `set_authorized_speed(mps)` aceita velocidades finitas não negativas sem limitar o backend aos valores dos clipes. `set_visual_speed` permanece como alias compatível. Referências atuais mantidas: caminhada **0,23 m/s**, corrida **0,71 m/s**; playback deriva da velocidade visual em relação à referência e usa limite visual configurável (`max_animation_playback_multiplier`, padrão 3×). Os controles de demonstração podem variar de 0 a 1,5 m/s.

A inspeção dos canais de quatro membros estima ciclos de **1,067 s em Walk** e **0,567 s em Gallop**. São limites superiores de ciclo calculados dos canais, não medição física da passada. As referências existentes correspondem aproximadamente a 0,245 m e 0,403 m por ciclo, respectivamente. As capturas indicam melhora de legibilidade; ainda é possível ver movimento relativo das patas em baixa velocidade e não foi feita captura de alta velocidade para quantificar deslizamento. Os clipes originais não foram alterados.

O sampler do terreno fornece altura e normal; os limites atuais de inclinação/caminhabilidade e a suavização da 007C permanecem. Testes cobrem superfície plana, rampa ascendente/descendente e inclinação. Na inspeção visual ainda há sombras separadas dos pés em certos ângulos, mas não há evidência suficiente para justificar IK individual. Não foi alterado o esqueleto. A proposta é manter a solução atual e reavaliar IK apenas com captura próxima, quadro a quadro, caso o contato permaneça inadequado.

Percursos junto à floresta e estruturas mostram interseções visuais/oclusão por copas, arbustos e troncos. A demonstração continua em pontos autorizados pelo sampler e não desvia obstáculos. Para futura integração do backend, estruturas devem fornecer footprint/volume e regra explícita de passagem/bloqueio; os assets visuais atuais, por si, não definem colisão nem caminhabilidade.

## Câmeras e como abrir

Na cena [WorldScalePreview3D.tscn](../godot/scenes/WorldScalePreview3D.tscn), selecione um local e use o seletor de câmera: orbital, terceira pessoa, nível da raposa, lateral cinematográfica ou aérea. Botões `Escala atual`/`Proposta` comparam os tamanhos; `Caminhar`, `Observar` e `Parar` são comandos locais de demonstração. O slider altera velocidade visual. Arraste com botão direito na orbital e use a roda para mudar distância. As câmeras são apenas instrumentos de observação.

Os locais são clareira, floresta, rio, caverna e arbustos. Cada posição é aplicada pelo sampler; o diagnóstico mostra posição, altura, inclinação, clipe, velocidade e playback. O ponto perto da caverna foi colocado fora do marcador de entrada para reduzir interseção direta. Na inspeção, porém, árvores próximas cobriram a raposa até no enquadramento aéreo; a captura da caverna evidencia a obstrução do local e não permite avaliar pose/contato da raposa ali. As rotas não são navegação autônoma.

Capturas pareadas (mesma câmera/local):

- [Clareira, escala atual](assets/rap-world-007d/mundo-0-atual.png) · [proposta](assets/rap-world-007d/mundo-0-proposta.png)
- [Floresta, atual](assets/rap-world-007d/mundo-1-atual.png) · [proposta](assets/rap-world-007d/mundo-1-proposta.png)
- [Rio, atual](assets/rap-world-007d/mundo-2-atual.png) · [proposta](assets/rap-world-007d/mundo-2-proposta.png)
- [Caverna, atual](assets/rap-world-007d/mundo-3-atual.png) · [proposta](assets/rap-world-007d/mundo-3-proposta.png)
- [Arbustos, atual](assets/rap-world-007d/mundo-4-atual.png) · [proposta](assets/rap-world-007d/mundo-4-proposta.png)
- Clareira: [parada](assets/rap-world-007d/mundo-clareira-parada-atual.png), [caminhando atual](assets/rap-world-007d/mundo-clareira-caminhando-atual.png), [caminhando proposta](assets/rap-world-007d/mundo-clareira-caminhando-proposta.png).

## Desempenho

Medição local em **Godot 4.4 stable**, renderer OpenGL Compatibility, 1280×720, Ryzen 5 5500 e Radeon RX 580 2048SP. Captura gráfica real, VSync temporariamente desabilitado pelo script e restaurado ao encerrar. Warm-up de 2 s e amostra de 5 s para comparação atual/proposta, terceira pessoa. Posição, câmera e estado foram reinicializados entre escalas.

| Cena/condição | Atual | Proposta |
|---|---:|---:|
| Mundo, parado, terceira pessoa | 384 FPS / 2,61 ms | 218 FPS / 4,60 ms |
| Mundo, movimento, terceira pessoa | 235 FPS / 4,25 ms | 216 FPS / 4,64 ms |

Na escala atual, câmeras orbitais variaram entre 243 FPS (lateral) e 730 FPS (aérea); terceira pessoa marcou 385 FPS e nível da raposa 417 FPS. Galeria completa com duas raposas animadas e pares de assets: 1.057 FPS / 0,95 ms. A proposta custa cerca de 43% de FPS no quadro parado neste cenário de teste, compatível com maior área de cobertura/overdraw dos modelos aumentados; movimento reduz parte da diferença porque a animação já domina o custo. São amostras locais sem média de várias execuções e não se comparam com benchmarks históricos de outras condições. Valores completos: [benchmark.json](assets/rap-world-007d/benchmark.json).

O renderer reportou duas texturas GL não liberadas ao encerrar a captura gráfica; o processo terminou e PNGs/benchmark foram escritos. Os testes headless e boot do projeto não reportaram essa saída. Fica registrado como aviso de teardown, não como prova de vazamento crescente durante uso prolongado.

## Validação executada

- `validate_rap_world_007d.gd`: PASS; 10.009 instâncias, fatores e restauração do buffer, sampler dos cinco locais, velocidade externa de 2 m/s independente das referências, playback e cinco alvos de câmera.
- `validate_rap_world_007c.gd`: PASS; Idle/Walk/Gallop, início/parada, observação estacionária, direção suave +Z, root motion de salto sem deslocar o pivô, subida e descida.
- `validate_rap_world_007c_world_routes.gd`: PASS nos cinco percursos (clareira, floresta, colinas, rio, lago), amostragem de até 0,5 m.
- `validate_rap_world_007c_world_preview.gd`: PASS; parada cancela o segmento seguinte.
- `validate_rap_world_007b.gd`: PASS; 12 clipes/estados, transições e controles da bancada.
- `audit_rap_world_007c_gait.py`: Walk 1,067 s / Gallop 0,567 s, quatro canais por ciclo.
- `audit_rap_world_007d_scale.gd`: PASS, 150 modelos amostrados, inventário e resumo por categoria.
- Boot headless do projeto: PASS; `git diff --check`: PASS.

## Limitações e preservação

Não foi criado vídeo. As capturas são evidência técnica de enquadramento, não aprovação de arte. A altura e comprimento da raposa são referências da etapa 007A, não uma nova medição deformada em runtime. Não foi implementado IK, colisão, desvio, navegação, mudança de vegetação, redistribuição, escala permanente, alteração de renderer, integração WebSocket ou backend Python. Os arquivos originais da raposa, animações, composição manual e cenas históricas foram preservados. Próxima etapa RAP-WORLD-007E não foi iniciada.
