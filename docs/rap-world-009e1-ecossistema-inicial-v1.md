# RAP-WORLD-009E.1 — Seleção e definição espacial do Ecossistema Inicial v1

**Estado:** proposta espacial e bancada diagnóstica concluídas; cadastro lógico permanente não realizado.
**Geografia de referência:** `rap-world-001-geography-v2`, convenção `godot_xz_to_python_xy_v2`.
**Data:** 2026-12-01.

## 1. Resultado

Foram identificados 20 IDs candidatos na composição aprovada. Quatorze têm uma referência espacial verificável na cena atual; seis não têm instância individual rastreável. Entre os 14 posicionados, 13 são alcançáveis do spawn pela grade de caminhabilidade validada pelo backend. `rock-shelter-02` está sobre célula caminhável e dentro do alcance de interação local, mas sua região não está conectada ao spawn pelo teste de segmentos caminháveis. Nenhum desses candidatos foi cadastrado como entidade lógica.

O artefato [ecosystem_initial_v1_candidate.json](../godot/data/ecosystem_initial_v1_candidate.json) está marcado `proposal_only_not_for_backend`. Ele contém coordenadas com precisão integral, referências visuais e parâmetros experimentais separados de fatos observados. [A validação espacial](../godot/data/ecosystem_initial_v1_validation.json) registra o método e o resultado por ID. O manifesto geográfico v2 permaneceu sem objetos e obstáculos.

## 2. Fonte e método

- A cena usada é `WorldGeography3DDecoratedOptimized.tscn`, instanciada sem regenerar terreno ou bake. A bancada é independente e não foi adicionada a `SimulationWorld3D.tscn`.
- Posições das estruturas e componentes foram lidas das instâncias da cena, incluindo seus `Entrance`, `Exit` e caminhos estáveis de nós.
- Pontos do rio foram derivados de `GeographyTerrain3D.river_center_x(z)` e `river_half_width_at(z)`. O ponto do lago foi obtido de `lake_edge_point(angle)` e selecionado entre amostras da borda. O ponto lógico da fonte e o ponto de interação em terra são campos distintos.
- A conversão é v2: Python XY = `(Godot X, −Godot Z)`. A altitude é Godot Y e não integra XY.
- A grade v2 é 251×251, espaçamento de 1 m, limites X/Z de −125 a +125 m. O spawn da cena é `(0, 1.244684, 0)`.
- A validação carrega o contrato com `load_world3d_manifest`, cria um `SimulationWorld` temporário em memória, sem sessão ou banco, e usa `contains_walkable`, `height_at` e `segment_is_walkable`. A conectividade parte do spawn por BFS de 8 vizinhos, bloqueia corte diagonal de canto e valida cada segmento com raio de raposa 0,35 m. Isso prova conectividade na geografia lógica amostrada; não certifica desobstrução por vegetação ou colisões decorativas.
- O alcance de interação de referência é 1,5 m, conforme `SensorConfig`. As coordenadas de interação são candidatas e não mudam a validação das ações.

## 3. Inventário espacial candidato

Coordenadas em metros. `G XYZ` é a posição visual do objeto/fonte; `P XY` é sua conversão autoritativa proposta. `Interação G XYZ` e `Interação P XY` são pontos separados. Para alimentos e árvores sem referência individual, os campos espaciais são nulos deliberadamente. O JSON contém os valores sem arredondamento.

| ID | Tipo / asset e referência visual | G XYZ | P XY | Interação G XYZ / P XY | Setor; distância do spawn | Validação e parecer |
|---|---|---|---|---|---|---|
| `water-river-01` | Água; margem derivada em `z=-15 m` | `(65.856, 0.338, -15.000)` | `(65.856, 15.000)` | `(64.356, -0.754, -15.000)` / `(64.356, 15.000)` | D3; 67.5 m | Sampler, máscara, alcance e rota: sim. Candidato viável espacialmente, aprovação de cadastro pendente. |
| `water-river-02` | Água; margem derivada em `z=25 m` | `(78.985, 0.402, 25.000)` | `(78.985, -25.000)` | `(77.485, -0.578, 25.000)` / `(77.485, -25.000)` | E4; 82.8 m | Sampler, máscara, alcance e rota: sim. Trecho distinto a 40 m ao longo do eixo Z do primeiro ponto. |
| `water-lake-01` | Água; borda do lago, ângulo `2.847068 rad` | `(48.880, 0.450, 95.006)` | `(48.880, -95.006)` | `(47.445, 0.677, 95.441)` / `(47.445, -95.441)` | D5; 106.8 m | Sampler, máscara, alcance e rota: sim. Ponto de margem derivado da geometria. |
| `food-berries-01` | `bushberries_1.tscn`; periferia da clareira | — | — | — | — | Bloqueado: biblioteca tem o asset, mas não há arbusto berry individual instanciado com posição verificável. |
| `food-berries-02` | `bushberries_1.tscn`; interior da floresta | — | — | — | — | Bloqueado: instâncias vegetais no bake não mantêm associação estável por indivíduo. |
| `food-berries-03` | `bushberries_2.tscn`; sopé da montanha | — | — | — | — | Bloqueado: não foi encontrada instância berry existente e rastreável nessa região. |
| `food-berries-04` | `bushberries_2.tscn`; região distante | — | — | — | — | Bloqueado: não existe asset alimentar instanciado cuja posição possa ser provada sem criar/relocalizar conteúdo. |
| `rock-01` | `Rock_Medium_1.gltf`, `Burrow01/BurrowMoundWest/QuaterniusRockMesh` | `(-78.468, 2.179, 28.418)` | `(-78.468, -28.418)` | `(-77.968, 2.092, 28.418)` / `(-77.968, -28.418)` | A4; 83.5 m | Sampler, máscara, alcance de referência e rota: sim. Componente já pertence à estrutura `burrow-01`; semântica dupla requer decisão. |
| `rock-02` | `Rock_Medium_1.gltf`, `Burrow02/BurrowMoundWest/QuaterniusRockMesh` | `(-92.658, 3.199, 104.418)` | `(-92.658, -104.418)` | `(-92.158, 3.130, 104.418)` / `(-92.158, -104.418)` | A5; 139.6 m | Sampler, máscara, alcance e rota: sim. Componente de `burrow-02`; semântica dupla requer decisão. |
| `fallen-log-01` | `woodlog_moss.tscn`, `HollowLog01/ExistingQuaterniusWoodLog` | `(-94.000, 2.203, 38.000)` | `(-94.000, -38.000)` | `(-93.500, 2.176, 38.000)` / `(-93.500, -38.000)` | A4; 101.4 m | Sampler, máscara, alcance e rota: sim. O tronco é componente de `hollow-log-01`; associação separada pode duplicar semântica. |
| `fallen-log-02` | `woodlog.tscn`, `HollowLog02/ExistingQuaterniusWoodLog` | `(23.000, 2.557, 84.000)` | `(23.000, -84.000)` | `(23.500, 2.526, 84.000)` / `(23.500, -84.000)` | C5; 87.1 m | Sampler, máscara, alcance e rota: sim. O tronco é componente de `hollow-log-02`; associação separada requer decisão. |
| `tree-01` | `pinetree_1.tscn`; conífera | — | — | — | — | Bloqueado: a cena otimizada não preserva mapeamento estável de transformação MultiMesh para indivíduo/conífera. Índice de instância não é identidade persistente. |
| `tree-02` | `birchtree_1.tscn`; bétula | — | — | — | — | Bloqueado pela mesma perda de identidade individual no bake. |
| `cave-01` | `Cave01/Entrance`, cena TRELLIS.2 otimizada | `(-89.000, 5.164, -65.800)` | `(-89.000, 65.800)` | `(-89.000, 5.521, -64.300)` / `(-89.000, 64.300)` | A2; 110.7 m | Sampler, máscara, alcance de referência (1,5 m) e rota: sim. Candidato representa somente a entrada; não afirma interior transitável nem abrigo funcional. |
| `burrow-01` | `Burrow01/Entrance` | `(-78.000, 2.204, 27.850)` | `(-78.000, -27.850)` | `(-78.000, 2.113, 26.350)` / `(-78.000, -26.350)` | A4; 82.8 m | Sampler, máscara, alcance (1,5 m) e rota: sim. Sem interior, colisão ou benefício lógico propostos. |
| `burrow-02` | `Burrow02/Entrance` | `(-92.000, 3.225, 103.850)` | `(-92.000, -103.850)` | `(-92.000, 3.126, 102.350)` / `(-92.000, -102.350)` | A5; 138.7 m | Sampler, máscara, alcance (1,5 m) e rota: sim. Sem interior, colisão ou benefício lógico propostos. |
| `hollow-log-01` | `HollowLog01/Entrance` | `(-94.000, 2.273, 37.850)` | `(-94.000, -37.850)` | `(-94.000, 2.189, 36.350)` / `(-94.000, -36.350)` | A4; 101.3 m | Sampler, máscara, alcance (1,5 m) e rota: sim. Estrutura visual; sem regra de descanso proposta. |
| `hollow-log-02` | `HollowLog02/Entrance` | `(23.000, 2.627, 83.850)` | `(23.000, -83.850)` | `(23.000, 2.545, 82.350)` / `(23.000, -82.350)` | C5; 86.9 m | Sampler, máscara, alcance (1,5 m) e rota: sim. Estrutura visual; sem regra de descanso proposta. |
| `rock-shelter-01` | `RockShelter01/Entrance` | `(-53.000, 2.583, -44.150)` | `(-53.000, 44.150)` | `(-53.000, 2.474, -45.650)` / `(-53.000, 45.650)` | B2; 69.0 m | Sampler, máscara, alcance (1,5 m) e rota: sim. Candidato visual apenas. |
| `rock-shelter-02` | `RockShelter02/Entrance` | `(114.000, 2.622, 29.850)` | `(114.000, -29.850)` | `(114.000, 2.508, 28.350)` / `(114.000, -28.350)` | E4; 117.8 m | Célula caminhável e alcance local (1,5 m): sim; rota conectada do spawn: **não**. Marcador vermelho; não recomendar cadastro nesse ponto sem decisão sobre localização. |

**Altitudes:** para fontes/objetos, Godot Y deriva da superfície ou transformação visual. Para o ponto de interação, o validador backend consulta a altura do manifesto; por isso a altitude de interação pode diferir do Y armazenado para a fonte. A altura consultada de cada interação consta no JSON de validação.

Para as sete estruturas, o JSON também registra `structure_root_godot_xyz`, `entrance_godot_xyz` e `orientation_yaw_rad`. No estado atual, todos os yaw são `0.0 rad`; as raízes (XYZ) são: cave `(-89.000, 4.608, -69.000)`, burrow-01 `(-78.000, 2.204, 28.000)`, burrow-02 `(-92.000, 3.225, 104.000)`, hollow-log-01 `(-94.000, 2.273, 38.000)`, hollow-log-02 `(23.000, 2.627, 84.000)`, rock-shelter-01 `(-53.000, 2.583, -44.000)` e rock-shelter-02 `(114.000, 2.622, 30.000)`. As coordenadas de entrada e interação estão na tabela acima.

## 4. Compatibilidade, entidades e propriedades

- O manifesto geográfico v2 tem `objects=[]` e `obstacles=[]`. Os contratos existentes de objetos investigáveis, recursos consumíveis e registros do backend foram inspecionados, mas esta proposta não afirma que qualquer destes IDs ou propriedades já existam no backend.
- O schema `FunctionalSceneObject` admite ID, `kind`, posição XYZ, aparência, ativação para simulação, ações, raio de colisão/bloqueio e `resource_type`/`quantity`; aceita somente recurso `water` ou `food`. A conversão gera `RealWorldObject` com `semantic_kind`, `available=true` e quantidade, mas o manifesto não carrega `unit_size`, propriedades investigáveis ou estágios de inspeção. O modelo interno `RealWorldObject` suporta aparência/propriedades aparentes e ocultas, estado, ações permitidas, colisão e estágios de inspeção; tais campos não são preenchíveis por este contrato geográfico atual.
- `water` e `food` são tipos candidatos. Quantidades `8` por água e `5` por alimento são parâmetros experimentais pedidos para a proposta, em unidade provisória sem equivalência definida com `unit_size`; não são valores de produção.
- A biblioteca contém `BushBerries_1/2`, mas o mapa otimizado não contém instâncias individualmente rastreáveis desses assets. Não atribuímos comestibilidade a arbustos comuns.
- Para `rock-01/02` e `fallen-log-01/02`, `properties_candidate` permanece vazio. Nenhuma propriedade de inspeção foi inventada. Os objetos visuais estão dentro de estruturas já propostas como entidades, o que exige que a Engenharia escolha associação componente/entidade ou somente a estrutura pai.
- As sete estruturas têm referência persistente por caminho de nó e metadados `natural_structure_id`; são independentes de índice MultiMesh. Entradas e orientação foram lidas da cena. Todas, exceto `rock-shelter-02`, passam a conectividade da grade a partir do spawn. Isso não cria interior explorável, colisões, navegação ou benefícios de abrigo.
- Elementos vegetais restantes são decoração/bake, não entidades. O estado global visual não deve revelar descobertas ao agente.

## 5. Distribuição

Os três candidatos hídricos se distribuem pelos setores D3, E4 e D5 e ficam a 67.5 m, 82.8 m e 106.8 m do spawn. Os pontos do rio ficam em seções Z separadas por 40 m. Para os 14 candidatos com posição, os setores ocupados são A2, A4, A5, B2, C5, D3, D5 e E4; A4 concentra quatro referências e A5/C5/E4 concentram duas cada. A maior distância do spawn é `rock-02`, 139.6 m.

Algumas distâncias muito curtas são relações pai/componente, não duas descobertas independentes: `fallen-log-01`–`hollow-log-01` cerca de 0.15 m; `fallen-log-02`–`hollow-log-02` cerca de 0.15 m; cada rocha de burrow fica a menos de 1 m da estrutura correspondente. Isso pode duplicar pontos no cadastro e deve ser resolvido antes da definição lógica.

Os setores não ocupados não foram preenchidos artificialmente. Quatro alimentos e duas árvores permanecem sem coordenadas; por isso não há evidência para avaliar a distribuição completa de 20, nem para afirmar descoberta progressiva. A única limitação de conectividade encontrada entre pontos localizados é o abrigo E4. Obstáculos decorativos não são representados na grade lógica e não foram removidos; inspeção de rota física entre instâncias decorativas permanece uma limitação.

## 6. Identidade e estabilidade

Preservar `rap-world-001-geography-v2` como identidade da geografia. Para conteúdo, o JSON propõe a revisão `ecosystem-initial-v1-candidate`. A revisão ambiental/sessão definitiva deve ser decidida pela Engenharia antes do cadastro, para impedir que sessões ou memórias com ecossistemas diferentes sejam reunidas sob identidade incompatível. Nenhum Environment ID atual foi alterado e nenhuma memória foi migrada.

Referências persistentes adequadas encontradas: caminhos de nós das estruturas e componentes, e funções geométricas/ seção paramétrica para rio/lago. Referência inadequada: ordinal de instância MultiMesh. Para alimentos e árvores, uma futura proposta deve introduzir anchors autorais explícitos por candidato (ou outro ID persistente aprovado) sem atribuir IDs em massa às 10.009 instâncias. Isso exigiria autorização própria, pois altera conteúdo visual.

Os sete nós de estrutura já têm metadado `natural_structure_id`. Os quatro componentes rock/log estão sob caminhos de cena e não têm um ID funcional próprio; estes caminhos permanecem estáveis em atualizações do bake porque as estruturas não são lotes MultiMesh, mas renomear/substituir nós pode quebrá-los. Recomendação a submeter: após aprovação, gravar IDs explícitos somente nos quatro componentes aprovados ou criar anchors nomeados para os candidatos. Para árvores/berries, ancorar apenas os indivíduos escolhidos no fluxo de autoria antes do bake, sem enumerar toda a vegetação.

## 7. Bancada e capturas

A cena independente [EcosystemPlanningPreview3D.tscn](../godot/scenes/EcosystemPlanningPreview3D.tscn) reutiliza o mundo otimizado e oferece visão superior ortográfica, aérea, aproximação, filtro por categoria, seletor, marcadores ocultáveis, IDs, coordenadas, setor, distância do spawn e situação da rota. Vermelho indica ausência de posição ou impeditivo de caminhabilidade. O painel de inspeção atmosférica herdado é ocultado apenas nesta bancada para evitar sobreposição; `SimulationWorld3D` não foi alterada por essa decisão.

Capturas reais pelo Godot 4.4, renderer OpenGL Compatibility, GPU AMD Radeon RX 580 2048SP, janela 1600×900:

- Mapa completo: [mapa geral](../godot/screenshots/rap-world-009e1-mapa-geral.png)
- Categorias: [água](../godot/screenshots/rap-world-009e1-categoria-water.png), [alimentos](../godot/screenshots/rap-world-009e1-categoria-food.png), [objetos](../godot/screenshots/rap-world-009e1-categoria-investigable.png), [estruturas](../godot/screenshots/rap-world-009e1-categoria-structure.png)
- Aproximação: [rio 1](../godot/screenshots/rap-world-009e1-proximo-water-river-01.png), [rio 2](../godot/screenshots/rap-world-009e1-proximo-water-river-02.png), [lago](../godot/screenshots/rap-world-009e1-proximo-water-lake-01.png)
- Objetos/impedimento: [rocha 01](../godot/screenshots/rap-world-009e1-proximo-rock-01.png), [abrigo sem rota](../godot/screenshots/rap-world-009e1-proximo-rock-shelter-02.png)
- Perspectiva aérea: [vista aérea](../godot/screenshots/rap-world-009e1-aerea.png)

As capturas deixam visível que a bancada diferencia candidatos localizados dos que não têm âncora; a tela geral não é um mapa cartográfico sem oclusões, pois a vegetação do mundo continua presente e as capturas por categoria compartilham a mesma vista. A revisão comprova funcionamento técnico da bancada, não aprovação artística nem acessibilidade física sob colisões decorativas.

## 8. Arquivos desta etapa

- Criados: este relatório; `godot/data/ecosystem_initial_v1_candidate.json`; `godot/data/ecosystem_initial_v1_validation.json`; `godot/data/rap_world_009e1_river_shore_survey.json`; `godot/scenes/EcosystemPlanningPreview3D.tscn`; `godot/scripts/EcosystemPlanningPreview3D.gd`; ferramentas de inspeção/geração/validação; teste estrutural e capturas em `godot/screenshots/rap-world-009e1-*.png`.
- Modificados: `docs/knowledge/INDEX.md`, `PROJECT_STATE.md`, `ROADMAP.md` para registrar o resultado; a bancada oculta o painel atmosférico herdado somente na cena de planejamento.
- Backup prévio: `backups/RAP-WORLD-009E1-pre-change/`, com os três documentos de conhecimento e hashes em `SHA256SUMS.txt`.
- Não foram modificados backend de produção, contrato/schema, bancos, manifesto v2, geografia, bake MultiMesh, Vegetation Painter, estruturas, SimulationWorld3D ou IDs ambientais.

## 9. Verificações executadas

- Gerador Godot executado: 20 IDs únicos; 14 com localização/referência, seis sem coordenadas; proposta marcada fora do backend.
- Validador Python executado contra o manifesto e `SimulationWorld` temporário: 14 candidatos com ponto; 13 conectados ao spawn, seis não testáveis sem posição, um sem rota conectada. As 14 posições de interação localizadas são células caminháveis e a distância de alcance candidata está dentro do limite de 1,5 m.
- Cena preview carregada em Godot headless, sem erro após ajustes do script.
- Capturas executadas em sessão gráfica OpenGL Compatibility real na RX 580; arquivos inspecionados visualmente.
- Teste estrutural de bancada passou: 14 marcadores persistentes, cor vermelha para abrigo sem rota, filtro sincronizado com o seletor e painel atmosférico oculto nesta cena.
- Cena independente executada em Godot headless por cinco quadros sem erros; captura gráfica executada separadamente em renderer Compatibility.
- Revisão independente por subagente não ocorreu: a sessão recusou novos agentes por limite de threads. A inspeção de código e imagens foi realizada diretamente nesta tarefa.
- `git diff --check` é executado após as atualizações documentais.
- Nenhuma inferência, chamada NVIDIA ou consumo de créditos ocorreu. Nenhuma instalação ou execução cognitiva foi feita.

## 10. Fontes técnicas consultadas

- Geografia e pontos: `godot/scenes/WorldGeography3DDecoratedOptimized.tscn`, `godot/scenes/WorldGeography3D.tscn`, `godot/scripts/GeographyTerrain3D.gd`, `godot/scripts/GeographyWaterPreview3D.gd`, `godot/scripts/GeographyWorldAuthoring.gd` e `godot/data/world3d_vulpes_v2.json`.
- Identidade das estruturas: subárvore `NaturalStructuresRAP005` da cena otimizada e cenas reutilizadas em `godot/scenes/natures/structures/`.
- Recursos/objetos e identificação: `brain/app/simulation/world3d.py`, `brain/app/simulation/world.py`, `brain/app/simulation/models.py`, `brain/app/schemas/contracts.py` e `brain/app/perception/sensor.py`.
- Proposta e ferramentas reproduzíveis: `godot/tools/build_ecosystem_initial_v1_candidate.gd`, `godot/tools/validate_ecosystem_initial_v1_candidate.py`, `godot/tests/inspect_rap_world_009e1_sources.gd`, `godot/tests/validate_ecosystem_planning_preview.gd` e `godot/tests/capture_ecosystem_planning_preview.gd`.

## 11. Parecer por grupo e decisões pendentes

- **Água, três candidatos:** viáveis espacialmente para proposta; cadastro, quantidade/unidade e identidade funcional exigem aprovação da Engenharia. O ponto geométrico não cria recurso consumível.
- **Alimentos, quatro candidatos:** não viáveis como posições nesta etapa. Assets existem na biblioteca, mas não há instâncias rastreáveis e apropriadas no mapa. É necessária decisão/autorização para anchors visuais e, separadamente, definição lógica dos alimentos.
- **Rochas e troncos, quatro candidatos:** posições e rotas verificadas; viabilidade lógica condicional à decisão sobre sobreposição com burrows/logs pais. Propriedades investigáveis não propostas.
- **Conífera e bétula, duas candidatas:** inviáveis de identificar com segurança no bake atual; requerem anchors autorais estáveis e decisão de alteração visual.
- **Estruturas, sete candidatas:** seis são espacialmente alcançáveis; `rock-shelter-02` não é alcançável pela grade do spawn. Todas continuam apenas representações visuais sem interior, física funcional ou efeito biológico.

Para aprovar cadastro definitivo, Engenharia e World Design precisam decidir: (1) identidade/revisão do ecossistema para sessão/memória; (2) modelo de associação pai/componente; (3) se autorizam anchors visuais para os seis itens sem instância individual; (4) como tratar o shelter E4 sem alterar caminhabilidade nesta etapa; (5) tipos, propriedades, unidades e quantidades reais suportadas pelos contratos. A presente autorização não cobre essas alterações.

**Parecer final:** proposta parcial, útil para revisão espacial e para os pontos hídricos/estruturas/componentes identificados, mas **não apta ao cadastro dos 20 itens**. A composição de 20 permanece aguardando aprovação conjunta e resolução dos seis itens não localizados, do abrigo sem rota e da semântica duplicada.

Não avançar para RAP-WORLD-009F sem autorização explícita.
