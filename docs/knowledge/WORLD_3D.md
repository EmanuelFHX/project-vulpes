# Mundo tridimensional e representação visual

## Direção e autoria

O operador corrigiu a proposta inicial: quer um cenário **3D** e pediu construir pessoalmente a parte visual com orientação. A conversa de arquitetura registra a separação entre design 3D e cognição/backend. A direção documentada usa visual Low Poly estilizado; recomendação visual não é aprovação automática de cada asset.

O mundo documentado mede 250 × 250 m. A cena de autoria e a cena otimizada têm papéis distintos. Preserve autoria e backups antes de regenerar; relatórios de etapas diferentes registram 10.008 elementos e, posteriormente, 10.009 raízes gerenciadas. Esses números pertencem a baselines diferentes, não a uma contagem única invariável.

## Arquitetura de integração

RAP-013 usa Godot para autoria/exportação explícita de manifesto. Backend mantém representação e regras 2D; Godot X/Z corresponde ao plano do backend, e Godot Y representa elevação. Grade/amostragem e obstáculos explícitos limitam a representação. A cena 3D ou o viewer não prova navegação, colisão ou física 3D contínua.

Fonte: [RAP-013](../rap-013-mundo-3d.md). Código de importação: [world3d.py](../../brain/app/simulation/world3d.py).

## Geografia, água e vegetação

RAP-WORLD-001/001B/001C cobre terreno procedural, relevo, caminhabilidade e revisão visual; 002 cobre rio/lago; 003 organiza biblioteca de vegetação; 004A Painter e 004B composição; 004C correções gráficas; 004D bake MultiMesh. Referências abaixo apontam os relatórios de implementação, não prometem que todas as capturas continuem reproduzíveis.

## MultiMesh, LOD e regressão

004D separou cena de autoria e execução otimizada; relatório registra 10.008 instâncias em 112 lotes e queda de draw calls com ganho de FPS na máquina/condições descritas.

Em 006A houve hipótese inicial sobre alteração do azimute da iluminação e validação bloqueada por falha nativa do Godot. A investigação 006A.1 reproduziu uma diferença de LOD entre `MeshInstance3D` e lote MultiMesh: LOD compartilhado reduzia volume de copas. Ajustar LOD por lotes e calcular AABB transformando seus oito cantos corrigiu a equivalência reportada. O usuário depois confirmou que as árvores estavam corrigidas.

Os dois relatórios têm escopo/estado diferentes: [006A](../rap-world-006a-regressao-vegetacao.md) e [006A.1](../rap-world-006a1-diagnostico-multimesh.md). Preserve a hipótese atmosférica histórica, o diagnóstico posterior MultiMesh e as respectivas ressalvas; não os reduza a uma única causa. O benchmark 006A inicial não é comparável ao 006A.1 sem conferir condições.

## Estruturas e assets

- RAP-WORLD-005 registra sete estruturas visuais, sem escavação, colisões ou caminhabilidade novas.
- 005B refina caverna, tocas, troncos e abrigos; a vegetação sobrepõe parte das estruturas em algumas vistas.
- 005D integra a caverna TRELLIS.2. A abertura escura e marcadores `Entrance`/`Interior`/`RestPoint`/`Exit` não provam túnel ou passagem transitável. Termos de redistribuição independente não estavam especificados para esse asset.
- Em uma etapa posterior, o operador forneceu um GLB próprio para a caverna principal. Relatório registra importação/cópia e preservação da cena de autoria, mas execução do Godot caiu antes de validar mapa, bake e FPS.
- Biblioteca e licenças devem ser conferidas no [inventário de assets](../../godot/assets/external/natural_structures/LICENSES.md) e nos relatórios 005C/005D antes de redistribuir.

## Raposa e animações

RAP-WORLD-007A importa um modelo existente: relatório registra 12 clipes, esqueleto de 51 ossos e correção de exportação cujo limite de cena Blender era frame 50 enquanto strips chegavam a frame 120. RAP-WORLD-007B adiciona `AnimationTree`, estados, transições e bancada visual independente. A auditoria encontra translação no osso `Body` (faixa máxima de 0,284 m nos clipes de salto), sem canais animados no nó raiz da cena e sem root motion lógico. Consulte o [relatório 007B](../rap-world-007b-animationtree.md) para teste, capturas e benchmark. A validação técnica foi executada; aprovação artística e integração ao backend permanecem pendentes. O groundcover encobre partes da raposa no preview do mundo.

RAP-WORLD-007C acrescenta `FoxMovementController3D`, API de destinos visuais autorizados, sincronização calibrável Walk/Gallop, yaw/altura/tilt suavizados e previews isolado e de mundo. Usa `GeographyTerrain3D.height_at()`/`is_walkable_at()`; rejeita linha reta não caminhável e não escolhe desvio. Testes de bancada, cinco rotas, render e benchmarks estão em [relatório 007C](../rap-world-007c-movimentacao-visual.md). A medição do AABB estático skinned não representa a silhueta deformada.

RAP-WORLD-007D mede 150 modelos e inventário da cena de autoria, cria galeria e propõe fatores somente em buffers MultiMesh clonados no preview. Os fatores para `grass.tscn`, pinheiro 1 e bétula 1 reduzem obstrução na clareira, mas aumentam sobreposição de copas e custo gráfico. Inclui cinco câmeras e regressão 007B/007C. Detalhes, capturas e benchmark em [relatório 007D](../rap-world-007d-refinamento-corporal-ambiental.md). Validação técnica concluída; escala da floresta definitiva inalterada; aprovação artística pendente.

RAP-WORLD-007D.1 persiste escala artística na cena de autoria e atualiza a cena MultiMesh com o baker existente. Mantém 10.009 instâncias, posições e rotações; árvores usam variação determinística e cap espacial; gramas preservam pegada X/Z e variam Y. O resultado ficou com 944 árvores adultas, 56 grandes e nenhuma dominante devido ao limite de folga; ver [relatório 007D.1](../rap-world-007d1-consolidacao-escala-ambiental.md), inventários, capturas e benchmark. Painter recebeu faixas coerentes por tipo. Validação técnica concluída; avaliação artística humana pendente.

RAP-WORLD-007E reúne mundo otimizado, uma raposa, AnimationTree, controlador visual 007C, câmeras, painel e demo desativável em `SimulationWorld3D.tscn`. Testes A–E confirmam 112 lotes e 10.009 instâncias, ações explícitas, atmosfera/câmera e rejeição de comandos inválidos. Benchmark e capturas standalone, tempos de inicialização e limitações constam no [relatório 007E](../rap-world-007e-integracao-visual-definitiva.md). Aprovação artística humana pendente.

RAP-WORLD-008 adiciona `SimulationCameraController3D.gd`, reutilizando a câmera da cena para oito modos e três interfaces. Validação headless confirmou câmera ativa única, 10.009 instâncias/112 lotes e independência do movimento da raposa; renderizações standalone para todos os modos estão no [relatório 008](../rap-world-008-sistema-observacao-cameras.md). O raycast não cobre folhagem ou estruturas sem colisores; interação por clique ainda não validada. Benchmark é indicativo por haver outras sessões Godot abertas. Aprovação artística pendente; 009 não iniciada.

## Relatórios de referência

[001 geografia](../rap-world-001-geografia-3d.md) · [001B](../rap-world-001b-refinamento-geografico.md) · [001C](../rap-world-001c-correcao-artistica.md) · [002 água](../rap-world-002-recursos-hidricos.md) · [003 vegetação](../rap-world-003-biblioteca-vegetacao.md) · [004A Painter](../rap-world-004a-vegetation-painter.md) · [004B composição](../rap-world-004b-composicao-florestal.md) · [004C correção](../rap-world-004c-correcao-grafica.md) · [004D otimização](../rap-world-004d-otimizacao-vegetacao.md) · [005 estruturas](../rap-world-005-estruturas-naturais.md) · [005B refinamento](../rap-world-005b-refinamento-estruturas.md) · [005C assets](../rap-world-005c-assets-externos.md) · [005D TRELLIS](../rap-world-005d-caverna-trellis.md) · [substituição da caverna](../rap-world-005d-substituicao-caverna.md) · [006 atmosfera](../rap-world-006-iluminacao-atmosfera.md) · [006A](../rap-world-006a-regressao-vegetacao.md) · [006A.1](../rap-world-006a1-diagnostico-multimesh.md) · [007A raposa](../rap-world-007a-importacao-raposa.md) · [007B `AnimationTree`](../rap-world-007b-animationtree.md) · [007C movimento](../rap-world-007c-movimentacao-visual.md) · [007D escala e corpo](../rap-world-007d-refinamento-corporal-ambiental.md) · [007D.1 escala consolidada](../rap-world-007d1-consolidacao-escala-ambiental.md) · [007E integração definitiva](../rap-world-007e-integracao-visual-definitiva.md) · [008 observação e câmeras](../rap-world-008-sistema-observacao-cameras.md).
