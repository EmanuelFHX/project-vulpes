# RAP-WORLD-009E.1A — Refinamento espacial do Ecossistema Inicial v1

**Data:** 2026-12-01
**Estado:** proposta espacial refinada; não cadastrada no backend.
**Revisão independente:** aprovada com ressalvas estáticas; sem runtime ou física (detalhes abaixo).

## Resultado

A proposta `godot/data/ecosystem_initial_v1_candidate.json` agora descreve as 20 entidades com posições, correspondência v2 e avaliação de acessibilidade. As quatro fontes alimentares existem como clones temporários identificados dentro da bancada. As seis entidades investigáveis referenciam raízes da cena de autoria e foram associadas ao bake otimizado por asset e translação serializada exata, sem ordinal MultiMesh. As sete estruturas usam suas referências existentes.

Isso não constitui cadastro lógico. O manifesto geográfico, o backend, a composição do mundo, a caminhabilidade e os Environment IDs não foram alterados. `rap-world-001-geography-v2` e `godot_xz_to_python_xy_v2` permanecem como referência geográfica. As quantidades 8 para água e 5 para alimento são parâmetros provisórios sem semântica aprovada.

## Assets vegetais

Inspeção das cenas de biblioteca em Godot 4.4: caixa local sem escala, contagem de triângulos e superfícies/materiais. Berries usam uma MeshInstance com superfícies Green e Berry; ocultar ou variar frutos seria possível por superfície, mas não há comportamento de esgotamento implementado. Escala candidata das berries: 1.0 (faixa de biblioteca 0.8–1.25). As árvores conservam escala e orientação da instância original.

| Asset | Cena | Dimensões locais X×Y×Z (m) | Triângulos | Materiais |
|---|---|---:|---:|---|
| bushes_bushberries_1 | `res://scenes/natures/library/bushes/bushberries_1.tscn` | 1.392 × 1.276 × 1.719 | 892 | Green, Berry |
| bushes_bushberries_2 | `res://scenes/natures/library/bushes/bushberries_2.tscn` | 1.339 × 1.130 × 1.334 | 796 | Green, Berry |
| tree_pinetree_1 | `res://scenes/natures/library/trees/pinetree_1.tscn` | 1.956 × 2.700 × 1.815 | 1.920 | Wood, Green |
| tree_birchtree_1 | `res://scenes/natures/library/trees/birchtree_1.tscn` | 1.702 × 3.574 × 2.480 | 1.704 | Black, DarkGreen, Green, White |

## Matriz das 20 entidades

XYZ e XY estão em metros. “Local” corresponde à máscara geográfica; “conectada” corresponde à componente de grade calculada pelo teste de segmentos com raio de 0,35 m. Esses resultados não comprovam ausência de colisões físicas ou passagem entre a vegetação decorativa.

| ID | Asset / referência visual | Godot XYZ | Python XY | Setor | Altitude | Distância spawn | Interação Godot XYZ (alcance) | Local / conectada | Parecer |
|---|---|---|---|---|---:|---:|---|---|---|
| water-river-01 | Água gerada; `GeographyWaterPreview3D` | 65.856, 0.338, −15.000 | 65.856, 15.000 | D3 | 0.338 | 67.54 | 64.356, −0.754, −15.000 (1.50 m) | sim / sim | Margem visual; delta água–chão +1.092 m; consumo não existe |
| water-river-02 | Água gerada; `GeographyWaterPreview3D` | 78.985, 0.402, 25.000 | 78.985, −25.000 | E4 | 0.402 | 82.85 | 77.485, −0.578, 25.000 (1.50 m) | sim / sim | Margem visual; delta água–chão +0.980 m; consumo não existe |
| water-lake-01 | Superfície do lago; `GeographyWaterPreview3D` | 48.880, 0.450, 95.006 | 48.880, −95.006 | D5 | 0.450 | 106.84 | 47.445, 0.677, 95.441 (1.50 m) | sim / sim | Margem visual; delta água–chão −0.227 m; consumo não existe |
| food-berries-01 | `bushberries_1.tscn`; clone temporário `food-berries-01` | 16.000, 1.173, −2.000 | 16.000, 2.000 | C3 | 1.173 | 16.12 | 17.350, 1.171, −2.000 (1.35 m) | sim / sim | Visível na periferia da clareira; 5 unidades provisórias |
| food-berries-02 | `bushberries_2.tscn`; clone temporário `food-berries-02` | 19.000, 2.418, −44.000 | 19.000, 44.000 | C2 | 2.418 | 47.93 | 20.350, 2.527, −44.000 (1.35 m) | sim / sim | Interior florestal; vão de centro a raiz mais próxima 3.32 m; 5 provisórias |
| food-berries-03 | `bushberries_1.tscn`; clone temporário `food-berries-03` | −32.000, 5.007, −67.000 | −32.000, 67.000 | B2 | 5.007 | 74.25 | −30.650, 5.042, −67.000 (1.35 m) | sim / sim | Sopé montanhoso; vão de centro 3.83 m; 5 provisórias |
| food-berries-04 | `bushberries_2.tscn`; clone temporário `food-berries-04` | 52.000, 4.530, −100.000 | 52.000, 100.000 | D1 | 4.530 | 112.71 | 52.349, 4.897, −98.696 (1.35 m) | sim / sim | Distante do spawn, perto de curso d’água; vão de centro 27.06 m; 5 provisórias |
| rock-01 | `rock_1.tscn`; raiz `rock_1_467001` | 17.729, 4.005, −55.433 | 17.729, 55.433 | C2 | 4.005 | 58.20 | 19.079, 4.123, −55.433 (1.35 m) | sim / sim | Rocha decorativa independente; sem propriedades lógicas |
| rock-02 | `rock_1.tscn`; raiz `rock_1_529026` | 53.375, 2.214, −19.772 | 53.375, 19.772 | D3 | 2.214 | 56.92 | 54.725, 2.027, −19.772 (1.35 m) | sim / sim | Rocha decorativa independente; sem propriedades lógicas |
| fallen-log-01 | `woodlog.tscn`; raiz `woodlog_699025` | 29.336, 2.096, −27.792 | 29.336, 27.792 | D2 | 2.096 | 40.41 | 30.686, 2.219, −27.792 (1.35 m) | sim / sim | Tronco decorativo independente; sem propriedades lógicas |
| fallen-log-02 | `woodlog.tscn`; raiz `woodlog_674012` | −24.954, 1.377, −32.580 | −24.954, 32.580 | C2 | 1.377 | 41.04 | −23.604, 1.293, −32.580 (1.35 m) | sim / sim | Tronco decorativo independente; sem propriedades lógicas |
| tree-01 | `pinetree_1.tscn`; raiz `pinetree_1_08128` | −22.291, 3.279, 45.173 | −22.291, −45.173 | C4 | 3.279 | 50.37 | −20.941, 3.282, 45.173 (1.35 m) | sim / sim | Conífera; raiz individual e bake conferidos |
| tree-02 | `birchtree_1.tscn`; raiz `birchtree_1_83001` | 37.217, 6.071, −55.377 | 37.217, 55.377 | D2 | 6.071 | 66.72 | 38.567, 6.074, −55.377 (1.35 m) | sim / sim | Bétula; raiz individual e bake conferidos; copas vizinhas sobrepõem parcialmente a vista |
| cave-01 | `cave_entrance_trellis_optimized.tscn`; `NaturalStructuresRAP005/Cave01/Entrance` | −89.000, 5.164, −65.800 | −89.000, 65.800 | A2 | 5.164 | 110.68 | −89.000, 5.521, −64.300 (1.50 m) | sim / sim | Entrada identificada; sem interior explorável |
| burrow-01 | `burrow.tscn`; `NaturalStructuresRAP005/Burrow01/Entrance` | −78.000, 2.204, 27.850 | −78.000, −27.850 | A4 | 2.204 | 82.82 | −78.000, 2.113, 26.350 (1.50 m) | sim / sim | Estrutura existente; sem benefício novo |
| burrow-02 | `burrow.tscn`; `NaturalStructuresRAP005/Burrow02/Entrance` | −92.000, 3.225, 103.850 | −92.000, −103.850 | A5 | 3.225 | 138.74 | −92.000, 3.126, 102.350 (1.50 m) | sim / sim | Estrutura distante; sem benefício novo |
| hollow-log-01 | `hollow_log.tscn`; `NaturalStructuresRAP005/HollowLog01/Entrance` | −94.000, 2.273, 37.850 | −94.000, −37.850 | A4 | 2.273 | 101.33 | −94.000, 2.189, 36.350 (1.50 m) | sim / sim | Estrutura existente; sem benefício novo |
| hollow-log-02 | `hollow_log.tscn`; `NaturalStructuresRAP005/HollowLog02/Entrance` | 23.000, 2.627, 83.850 | 23.000, −83.850 | C5 | 2.627 | 86.95 | 23.000, 2.545, 82.350 (1.50 m) | sim / sim | Estrutura existente; sem benefício novo |
| rock-shelter-01 | `rock_shelter.tscn`; `NaturalStructuresRAP005/RockShelter01/Entrance` | −53.000, 2.583, −44.150 | −53.000, 44.150 | B2 | 2.583 | 68.98 | −53.000, 2.474, −45.650 (1.50 m) | sim / sim | Estrutura existente; sem benefício novo |
| rock-shelter-02 | `rock_shelter.tscn`; `NaturalStructuresRAP005/RockShelter02/Entrance` | 114.000, 2.622, 29.850 | 114.000, −29.850 | E4 | 2.622 | 117.84 | 114.000, 2.508, 28.350 (1.50 m) | sim / **não** | Localmente caminhável, componente 1 na margem leste; sem rota lógica da clareira |

Todas as entidades estão localizadas nesta revisão. “Conectada” é verdadeira para 19; `rock-shelter-02` é a exceção. Distância da fonte ao ponto de interação é 1.35 m para berries/investigáveis e 1.50 m para água/estruturas, dentro do limite horizontal existente de 1.5 m. A grade não valida obstáculos decorativos nem colisão do corpo.

Entradas e orientação das estruturas (yaw em radianos, conforme candidato; os sete anchors atuais registram yaw 0.0):

| Estrutura | Entrada Godot XYZ | Raiz Godot XYZ | Yaw |
|---|---|---|---:|
| cave-01 | −89.000, 5.164, −65.800 | −89.000, 4.608, −69.000 | 0.0 |
| burrow-01 | −78.000, 2.204, 27.850 | −78.000, 2.204, 28.000 | 0.0 |
| burrow-02 | −92.000, 3.225, 103.850 | −92.000, 3.225, 104.000 | 0.0 |
| hollow-log-01 | −94.000, 2.273, 37.850 | −94.000, 2.273, 38.000 | 0.0 |
| hollow-log-02 | 23.000, 2.627, 83.850 | 23.000, 2.627, 84.000 | 0.0 |
| rock-shelter-01 | −53.000, 2.583, −44.150 | −53.000, 2.583, −44.000 | 0.0 |
| rock-shelter-02 | 114.000, 2.622, 29.850 | 114.000, 2.622, 30.000 | 0.0 |

## Referências persistentes e mudança de seleção

Árvores, rochas e troncos usam cena-fonte `WorldGeography3DDecorated.tscn`, parent path `Vegetation/PaintedByVegetationPainter`, nome serializado do root, asset, transformação (posição, escala, rotation basis) e fingerprint SHA-256. A comparação contra o bake usa asset + translação serializada, sem índice de lote. Se nome/transformação mudar, a associação deve falhar para revisão, não apontar para outro objeto. É referência rastreável para este bake, não uma garantia de ID semântico imutável após reedição do Painter.

Os seis alvos conferidos foram `rock_1_467001`, `rock_1_529026`, `woodlog_699025`, `woodlog_674012`, `pinetree_1_08128` e `birchtree_1_83001`; erro de posição reportado foi 0.0 m para todos. A bétula inicial não foi mantida: a inspeção visual mostrou copa ocluída. `birchtree_1_83001`, a 37.217, 6.071, −55.377, foi selecionada entre raízes da biblioteca com melhor vão local, e a captura ainda mostra sobreposição parcial por copas vizinhas.

Berries usam IDs da proposta e metadado `planning_candidate_id` somente na bancada. Não têm associação permanente na cena/bake. Água é âncora espacial derivada da geometria do rio/lago, sem nó de fonte individual. Estruturas mantêm `natural_structure_id` e caminho do nó de entrada existentes. Esses vínculos não criam contratos novos.

## Água: posição de interação e limitações

As capturas mostram a raposa na margem, sem submersão aparente. No rio, a superfície fica aproximadamente 0.98–1.09 m acima do chão no ponto de interação; no lago, fica 0.23 m abaixo. Isso é uma medição de alturas e inspeção visual, não teste físico de beber. O contrato de alcance verificado é planimétrico/horizontal; não foi encontrada validação de interação 3D nesta proposta. A altura dos dois pontos de rio deve ser revisada antes do cadastro. Não houve ajuste da água, terreno ou máscara.

Distâncias horizontais entre pontos hídricos: 42.1 m (rio 1–rio 2), 76.2 m (rio 2–lago) e 111.3 m (rio 1–lago). Distâncias entre berries: de 42.1 m a 104.4 m. Entidades estão espalhadas em 13 setores; maior concentração: C2, com três. Isso não define ordem de exploração nem fornece as posições ao agente.

## Identidade de conteúdo

Manter `rap-world-001-geography-v2` como identidade da geografia. A revisão proposta `ecosystem-initial-v1-spatial-refinement-1a` identifica apenas o conteúdo candidato no JSON; não é um Environment ID nem foi habilitada em sessão. Se o conteúdo for aprovado, a Engenharia deverá decidir como versionar/associar a revisão funcional às sessões e memórias sem alterar ou reusar silenciosamente a identidade geográfica.

## Componentes conectadas e abrigo isolado

Grade 251×251, 50.213 células caminháveis classificadas por BFS de 8 vizinhos, diagonais sem corte de quina e cada aresta validada pelas regras de segmento com raio de 0.35 m, altura e declive. Foram encontradas 20 componentes: 40.400 células na componente do spawn; 9.435 na grande componente leste; as 18 restantes são pequenas regiões separadas por máscara/declividade/limites. `rock-shelter-02` está na componente 1. O rio forma uma barreira contínua na máscara, portanto esse abrigo é inacessível desde a clareira segundo o contrato geográfico atual. Não se alteraram caminhabilidade, abrigo ou caminhos, nem se inferiu rota física. A bancada colore a componente leste em vermelho e as pequenas em laranja.

Não há outra entidade candidata fora da componente principal. O contrato pode conservar a coordenada e a componente de `rock-shelter-02`, mas o planejador futuro não deverá fabricar uma conexão ou caminho inexistente.

## Bancada, capturas e arquivos

`EcosystemPlanningPreview3D.tscn` reutiliza `WorldGeography3DDecoratedOptimized.tscn` sem anexar a bancada a `SimulationWorld3D`. Ela expõe seleção/filtro das 20 entidades, mapa superior, vista aérea, aproximação, marcadores por categoria, camada opcional de componentes desconectadas, quatro arbustos temporários e uma raposa temporária reposicionada/orientada para inspeção. Não há animação de beber/comer.

Capturas reais, 1600×900, Godot 4.4 Compatibility/OpenGL, AMD Radeon RX 580 2048SP:

- Mapas: [geral superior com marcadores](../godot/screenshots/rap-world-009e1a-mapa-geral.png) · [aéreo](../godot/screenshots/rap-world-009e1a-mapa-aereo.png) · [componentes](../godot/screenshots/rap-world-009e1a-mapa-conectividade.png)
- Água: [rio 1](../godot/screenshots/rap-world-009e1a-entidade-water-river-01.png) · [rio 2](../godot/screenshots/rap-world-009e1a-entidade-water-river-02.png) · [lago](../godot/screenshots/rap-world-009e1a-entidade-water-lake-01.png)
- Alimento: [01](../godot/screenshots/rap-world-009e1a-entidade-food-berries-01.png) · [02](../godot/screenshots/rap-world-009e1a-entidade-food-berries-02.png) · [03](../godot/screenshots/rap-world-009e1a-entidade-food-berries-03.png) · [04](../godot/screenshots/rap-world-009e1a-entidade-food-berries-04.png)
- Investigáveis: capturas individuais para `rock-01`, `rock-02`, `fallen-log-01/02` e `tree-01/02` em `godot/screenshots/rap-world-009e1a-entidade-*.png`.
- Estruturas: capturas individuais para cave, tocas, troncos ocos e abrigos com o mesmo prefixo.

Arquivos criados/atualizados nesta refinaria: `godot/tools/refine_ecosystem_initial_v1a.py`; `godot/tests/inspect_rap_world_009e1a_assets.gd`, `inspect_rap_world_009e1a_bake.gd`, `validate_rap_world_009e1a_preview.gd`, `capture_rap_world_009e1a.gd`; `godot/scripts/EcosystemPlanningPreview3D.gd` e cena associada; `godot/data/ecosystem_initial_v1_candidate.json`, inspeção de assets e validações `ecosystem_initial_v1a_*`; 23 capturas `rap-world-009e1a-*`.

## Preservação

O inventário-base permanece em 10.009 instâncias naturais; o mundo otimizado continua com 112 lotes e sete estruturas. A validação abriu somente a cena otimizada e a bancada separada. Não houve alteração no manifesto v2, IDs ambientais, terreno, rio/lago, caminhabilidade, escala, Vegetation Painter de produção, bake, estruturas, caverna, raposa, controladores, sistema temporal, WebSocket, backend ou banco histórico. Nenhum asset externo/dependência foi adquirido; nenhuma chamada NVIDIA foi feita.

Backup específico criado antes da edição em `backups/RAP-WORLD-009E1A-pre-change/`, com hashes registrados em `SHA256SUMS.txt`.

## Validação e revisão

- `refine_ecosystem_initial_v1a.py`: passou; 20 IDs únicos, 20 componentes, quatro berries localmente caminháveis e conectadas, `rock-shelter-02` em componente 1.
- `inspect_rap_world_009e1a_bake.gd` (Godot headless): seis associações exatas por asset/posição, erro 0.0 m, sem índice MultiMesh.
- `validate_rap_world_009e1a_preview.gd` (Godot headless): passou; 112 lotes, 10.009 instâncias, sete estruturas, quatro clones, 20 IDs e 19 camadas de componentes fora da principal; níveis de água medidos.
- Regressão 009E `validate_rap_world_009e_entities.gd`: passou em execução mock (snapshot, convenção v2, altura, consumo idempotente, sessão isolada e marcadores).
- `capture_rap_world_009e1a.gd` (execução gráfica): gerou 23 capturas usando Godot 4.4 Compatibility/OpenGL na RX 580. Capturas de mapa, berries 2/4, bétula e água foram inspecionadas visualmente. Isso confirma enquadramento/visibilidade parcial, não aprovação artística.
- Backend Python: sem testes executados, pois nenhum código ou dado de produção foi modificado. Não houve inferência.
- **Revisão independente (testador): APROVADA COM RESSALVAS**, estática e somente leitura. Confirmou coerência de IDs/conversão/conectividade em artefatos, mas não executou validadores ou runtime. Ressalvas: grade não prova colisão física; fingerprints dependem de nome/transformação; clearance das berries mede centros e não volumes; estado documental anterior estava desatualizado. As limitações estão refletidas neste relatório.
- **Revisão de implementação (desenvolvedor):** nenhum defeito concreto encontrado na consistência de `tree-02`, `food-berries-02` ou isolamento da bancada; revisão estática e somente leitura, sem execução ou alteração do workspace. Reforçou as ressalvas de conectividade física.
- `python -m compileall -q godot/tools/refine_ecosystem_initial_v1a.py`: passou. `git diff --check`: passou; Git reportou somente avisos de normalização LF→CRLF em arquivos já modificados no working tree.

## Parecer e decisões pendentes

**Parecer individual:** os 3 pontos hídricos, 4 berries, 6 objetos investigáveis e 6 das 7 estruturas são candidatos espaciais localizados, localmente caminháveis, conectados ao spawn e dentro do alcance planimétrico. `rock-shelter-02` é localizado e caminhável no próprio ponto, mas não conectado à clareira. Berries são viáveis somente como instâncias de planejamento até Engenharia aprovar seu tipo, quantidade, vínculo e propriedades. Água não é recurso funcional confirmado. Investigáveis não têm propriedades lógicas atribuídas. Estruturas não recebem benefício fisiológico; interior da caverna continua fora de escopo.

Decisões conjuntas necessárias antes de cadastro: (1) aprovar IDs/tipos/propriedades/quantidades; (2) aceitar o abrigo isolado sem inventar caminho; (3) aceitar ou rever a altura dos pontos do rio em relação ao chão da raposa; (4) definir âncora estável/versionamento sem ordinal MultiMesh; (5) decidir uma revisão de conteúdo funcional separada de `rap-world-001-geography-v2`; e (6) aprovar se a superfície Berry poderá refletir consumo futuro.

Nenhum recurso permanente foi cadastrado. Aguardar aprovação conjunta; não iniciar RAP-WORLD-009E.2 nem RAP-WORLD-009F.
