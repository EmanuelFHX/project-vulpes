# RAP-WORLD-009E.2 — Implementação funcional do Ecossistema Inicial v1

Data: 2026-12-01
Status: **implementada e validada tecnicamente com ressalvas explícitas de persistência e ausência de física aquática**; não representa retomada de sessão após reinício do backend.

## Resumo

Foi criado o manifesto funcional v1 com as 20 entidades aprovadas e identidade `rap-world-001-geography-v2-ecosystem-v1`. O loader Python integra o conteúdo ao mapa geográfico v2 sem mudar esse mapa; o Godot associa as entidades ao mundo MultiMesh otimizado, acrescenta quatro arbustos individuais e aplica quantidades/eventos autoritativos. Os testes Python da etapa passam (14) e a suíte completa passa (354). A validação Godot da integração nova confirma 10.009 instâncias, 112 lotes, quatro arbustos, seis associações investigáveis e sete estruturas.

Há bloqueios de aprovação: dois validadores de regressão Godot (009B, 009C e 009E) ainda falham contra o contrato atual; não houve revisão independente útil; e consumo junto à água foi exercitado pelo backend com coordenadas/alcances lógicos, sem demonstrar a raposa em contato físico coerente com os três pontos de água. Os pontos de interação do rio têm terreno medido aproximadamente 0,98–1,09 m abaixo da superfície, ainda que a captura de planejamento mostre o marcador no limite visual da margem. Não alterei as posições aprovadas para mascarar essa incerteza.

## Contratos e identidade

- Manifesto: `godot/data/ecosystem_initial_v1.json`, `ecosystem_contract_version: 1`.
- Geografia de referência: `rap-world-001-geography-v2`, em `world3d_vulpes_v2.json`.
- Identidade funcional efetiva: `rap-world-001-geography-v2-ecosystem-v1`.
- Revisão funcional: `ecosystem-v1`; coordenadas: `godot_xz_to_python_xy_v2`.
- O manifesto candidato histórico `ecosystem_initial_v1_candidate.json` e o manifesto geográfico v2 não foram editados nesta etapa.
- Quantidades iniciais: 8 unidades por fonte de água e 5 por fonte alimentar; `unit_size=1`. Quantidade mutável é mantida no objeto do mundo vivo e enviada no snapshot. O snapshot do operador contém também o inventário funcional; a percepção cognitiva permanece parcial.
- Não foi feita migração de banco. A quantidade corrente sobrevive à reconexão do viewer enquanto a instância do serviço/mundo continua viva. A reinicialização completa do processo recria o mundo a partir das quantidades iniciais: persistência/retomada de quantidades não foi implementada pelo contrato atual.
- Os alcances de `drink`, `eat` e `inspect` usam `SensorConfig.interaction_reach_m = 1,5 m` (`brain/app/perception/sensor.py`); não foram alterados. Testes usam a posição de interação e verificam alcance e segmento/grade aceitos pelo mundo. Não foi introduzida unidade ou distância especial para esta etapa.
- Consumo continua sendo uma unidade por execução e aplica somente os efeitos biológicos preexistentes. Testes confirmam sede +25 para água e fome +20 para alimento, quantidades não negativas, esgotamento e rejeição posterior. Sem regeneração ou alteração de taxas.
- O relógio `simulation_time` v1 permanece sob o orquestrador. Snapshot e reconciliação visual não avançam tempo; o teste mock de ciclos confirma que somente transições de ação o avançam.

## Inventário

| IDs | Tipo/categoria | Posição e vínculo visual | Quantidade | Validação atual |
|---|---|---|---:|---|
| `water-river-01`, `water-river-02` | water / água | Pontos de superfície nas margens do rio; âncoras de interação da proposta | 8 cada | Snapshot/IDs, alcance e consumo lógico aprovados nos testes. Altura do solo nas âncoras: −0,754 m e −0,578 m; superfície local: 0,338 m e 0,402 m. Coerência física da raposa no local não certificada. |
| `water-lake-01` | water / água | Ponto de superfície na margem do lago; âncora da proposta | 8 | Consumo lógico testado. Solo na âncora 0,677 m e superfície 0,450 m. Validação visual de planejamento disponível; teste físico com raposa não executado. |
| `food-berries-01` … `food-berries-04` | food / alimento | Instâncias individuais `BushBerries_1/2` no mundo otimizado | 5 cada | Quatro posições carregadas e testadas individualmente; consumo, esgotamento e rejeição posterior validados. Ao esgotar, ocultam-se frutos; o arbusto permanece. |
| `rock-01`, `rock-02`, `fallen-log-01`, `fallen-log-02`, `tree-01`, `tree-02` | investigable | Associação pelo caminho de asset e transformação/posição exata, sem índice MultiMesh | — | Correspondência das seis referências validada no bake atual; inspeção revela propriedades só após ação válida. |
| `cave-01`, `burrow-01/02`, `hollow-log-01/02`, `rock-shelter-01/02` | structure | `natural_structure_id` e referência da entrada/nó | — | Sete associações carregadas; inspeção testada sem benefício fisiológico de abrigo. `rock-shelter-02` permanece localmente caminhável e desconectado da componente do spawn. |

Inventário e coordenadas completas estão no manifesto; as posições são as aprovadas em 009E.1A. A conversão Python XY ↔ Godot XZ v2 é centralizada no utilitário espacial existente.

## Backend, cognição e persistência

`load_world3d_scenario` reconhece o bundle funcional e o combina com a geografia validada, rejeitando identidade, convenção, tipos, IDs, anchors ou limites inconsistentes. `SimulationWorld` valida recurso disponível, quantidade, alvo, alcance e percurso permitido antes de consumo/inspeção. O consumo é autoritativo; Godot apenas aplica snapshot e evento confirmado.

O inventário completo pertence ao snapshot de diagnóstico do operador, não ao estado perceptivo fornecido ao agente. A percepção entrega somente entidades dentro do mecanismo/alcance de percepção existente. Teste verifica que entidade oculta não é injetada no contexto. Teste de SQLite descartável confirma isolamento de memória espacial por Environment ID; nenhum banco histórico foi aberto ou alterado.

Snapshots do ambiente efetivo incluem `functional_entities`; o adaptador Godot exige 20 IDs únicos e posições/tipos correspondentes antes de sincronizar. Eventos de consumo conferem ambiente e sessão e atualizam a exibição sem remover o arbusto ou modificar a lógica. Reconexão mock devolve o saldo corrente e não repete consumo. Não foi comprovada recuperação do saldo após reinício completo do backend.

## Geografia e acessibilidade

- Nenhuma alteração em terreno, água, máscara de caminhabilidade, manifesto geográfico ou bake.
- 19 entidades são reportadas na componente conectada do spawn; `rock-shelter-02` continua desconectada pela barreira do rio. O ponto é carregado e associado, mas não existe rota válida a partir do spawn; teste rejeita tentativa de caminho/segmento sem teleportar.
- Este resultado é conectividade lógica da grade. Não prova ausência de colisão/interseção com cada árvore, rocha ou arbusto decorativo.
- A visualização de planejamento anterior (`rap-world-009e1-proximo-water-river-01.png` e outras) mostra marcador na borda do rio, não a raposa consumindo. As alturas registradas tornam necessária inspeção runtime dedicada antes de certificar hidratação fisicamente coerente.
- `physical_clearance_certified` continua falso para os candidatos; sem bridge, natação, mudança de composição ou ajuste da caminhabilidade.

## Arquivos da etapa

Criados ou alterados para a implementação: `brain/app/simulation/ecosystem.py`, `brain/app/simulation/world.py`, `brain/app/simulation/world3d.py`, `brain/app/simulation/models.py`, `brain/app/experiments/live_demo.py`, `brain/app/experiments/world3d_demo.py`, `brain/tests/test_ecosystem_initial_v1.py`, `godot/data/ecosystem_initial_v1.json`, `godot/scripts/SimulationEcosystemVisuals3D.gd`, `godot/scripts/SimulationLiveAdapter3D.gd`, `godot/scripts/SimulationSpatialConvention3D.gd`, `godot/scripts/SimulationEntityRegistry3D.gd`, `godot/scenes/SimulationWorld3D.tscn`, scripts de validação/captura Godot e as três capturas `rap-world-009e2-*.png`. Alguns desses arquivos já estavam não rastreados ou modificados por RAPs anteriores; o backup específico 009E.2 guarda o estado anterior da tarefa. O working tree foi preservado.

## Testes e evidências

- Baseline antes das mudanças da etapa: 340 testes Python aprovados.
- Testes específicos 009E.2: `14 passed`.
- Suíte Python com proteção de rede: `354 passed` (26,41 s); compileall e `pip check` passaram; nenhuma chamada real à NVIDIA.
- Godot 4.4 headless: `validate_ecosystem_initial_v1_visuals.gd` passou; 112 lotes, 10.009 instâncias, 4 berries, 6 referências, 7 estruturas; consumo visual preserva arbusto; cena SimulationWorld3D carrega com ambiente novo.
- Capturas reais Compatibility/GPU: `godot/screenshots/rap-world-009e2-mapa-mock-integrado.png`, `...-arbusto-disponivel-mock.png`, `...-arbusto-esgotado-mock.png`. Revisão visual confirma frutos visíveis antes e ocultos após esgotar, sem remoção do arbusto.
- Godot 009D.1 temporal, 009D visual e 009E.1A preview passaram.
- As fixtures dos validadores 009B/009C/009E foram ajustadas para fornecer o novo Environment ID e o inventário completo exigido pelo snapshot; as assertions foram preservadas. As três regressões passaram após a adaptação.
- Regressões Godot finais: 007E principal e isolados A/B/C/D passaram; 008 passou; 009B, 009C, 009D.1, 009D visual, 009E, 009E.1A e o validador 009E.2 passaram. O modo sem argumento em `validate_rap_world_007e_isolated.gd` não é um caso válido (a ferramenta exige A–D); os quatro modos foram executados separadamente.
- `git diff --check` passou. `Godot --headless --editor --quit` anteriormente emitiu avisos de addon Terrain3D ausente (`~libterrain.windows.debug.x86_64.dll`); runtime/headless e captura gráfica deste fluxo funcionaram.
- Revisão independente: subagente testador respondeu fora de escopo (recusa sobre eleições); não houve revisão independente válida.

## Preservação e limitações

O teste de cena confirmou os 10.009 elementos naturais, 112 lotes e sete estruturas antes/depois da integração. Não houve geração do ambiente, alteração da geografia, da composição, dos contratos biológicos, do clock, das convenções v1/v2, do replay E-003 ou de banco histórico. A composição nova contém somente as quatro representações alimentares individuais aprovadas pelo escopo.

Limitações impeditivas para declarar conclusão: água ainda sem prova runtime da raposa na posição corporal/interação fisicamente coerente; quantidades não persistem a reinício total; validação de colisão ambiental é lógica/visual e não certificação física completa. Os itens de quantidade e cena visual funcionam em uma instância viva e em reconexão mock.

## Cenários obrigatórios

| Cenário | Resultado observado |
|---|---|
| A. Carregamento | Passou: manifesto e visualização confirmam exatamente 20 IDs únicos. |
| B. Correspondência espacial | Passou para dados/convenção e seis referências no bake atual. |
| C. Hidratação | Consumo lógico das três fontes passou; prova visual/posicional da raposa nas margens não concluída. |
| D. Alimentação | Quatro recursos foram exercitados no backend mock; integração visual individual presente. |
| E. Esgotamento | Passou em mock; consumo adicional rejeitado e arbusto preservado. |
| F. Investigação | Passou para os seis objetos e estruturas, sem descoberta antecipada no contexto. |
| G. Estruturas | Associação e inspeção verificadas; nenhum efeito biológico novo. |
| H. Região desconectada | Passou na grade/segmento: sem rota do spawn e sem teleport. |
| I. Isolamento cognitivo | Passou nos testes de percepção parcial. |
| J. Reconexão | Snapshot in-process com provider mock recupera quantidade; sem duplicar consumo. |
| K. Isolamento ambiental | Passou usando SQLite descartável e Environment ID novo. |
| L. Estabilidade bake | Correspondência atual por asset+posição validada; não foi executado novo bake descartável. |
| M. Tempo | Snapshot/reconciliação não avançam clock; sem evolução offline. |

## Veredito da avaliação inicial — supersedido pela correção final

**NÃO APTO.** A integração e o consumo mock existem e as regressões Godot foram reconciliadas e aprovadas; o critério de validação física das fontes hídricas continua sem demonstração suficiente, e o estado mutável não sobrevive à reinicialização completa do processo. Não se inicia RAP-WORLD-009F. Não houve chamadas reais à NVIDIA, consumo de créditos, inferência real ou alteração de banco histórico.

## Correção e validação final — 2026-12-01

Esta seção atualiza os achados de água, bake, reinicialização e cenários registrados acima. A conclusão inicial refletia as evidências disponíveis naquele momento; os resultados abaixo a substituem onde houver diferença.

### Água: geometria e posição da raposa

Foi executada a cena real `SimulationWorld3D.tscn` no Godot 4.4, renderer Compatibility, AMD Radeon RX 580 2048SP, com o modelo original e a escala aprovada. A raposa foi colocada nos três anchors do manifesto, voltada para cada fonte. A bancada salvou vistas lateral, na altura da raposa, superior e terceira pessoa por fonte; o HUD foi ocultado para inspeção. Os arquivos estão em `godot/screenshots/rap-world-009e2-agua-raposa-<id>-<vista>.png`.

| Fonte | Posição Python XY / Godot XYZ da fonte | Anchor Python XY / Godot XYZ e altura amostrada | Superfície | Terreno abaixo da fonte / profundidade geométrica | Inclinação do sampler / caminhabilidade | Cabeça (osso) até superfície |
|---|---|---|---:|---:|---|---:|
| `water-river-01` | (65,8563, 15) / (65,8563, 0,3380, −15) | (64,3563, 15) / (64,3563, −0,7537, −15) | Y=0,3380 m | Y do terreno na fonte=−0,8700 m; diferença=1,2080 m | 9,24°; caminhável | 1,395 m |
| `water-river-02` | (78,9849, −25) / (78,9849, 0,4021, 25) | (77,4849, −25) / (77,4849, −0,5776, 25) | Y=0,4021 m | Y do terreno na fonte=−0,6498 m; diferença=1,0519 m | 5,73°; caminhável | 1,164 m |
| `water-lake-01` | (48,8803, −95,0058) / (48,8803, 0,4500, 95,0058) | (47,4449, −95,4412) / (47,4449, 0,6775, 95,4412) | Y=0,4500 m | Y do terreno na fonte=−0,5920 m; diferença=1,0420 m | 37,75°; caminhável no limite de 38° | 1,077 m |

Interpretação: os deltas de 0,98–1,09 m anteriormente citados comparam a superfície fluvial ao terreno da **margem/anchor**, não demonstram submersão. Os anchors ficam fora da superfície aquática e a raposa aparece em terreno seco nas capturas. A superfície é uma malha visual sem collider; a fonte fica 1,5 m horizontalmente do anchor, e o osso `Head` medido está a 1,08–1,40 m do ponto da superfície. As duas fontes do rio ficam na borda oeste do strip calculado (river-01 a cerca de 0,000003 m da borda e river-02 cerca de 0,000002 m além, dentro da precisão da malha gerada); seus anchors estão no terreno caminhável adjacente. No lago, a fonte está dentro da água e o anchor fora dela.

O terreno fluvial está rebaixado, mas a margem desenhada permanece seca fora do polígono/strip da água; portanto, a diferença vertical isolada não indica que o corpo esteja sob a água. Não há collider para água, pedras ou vegetação nesta cena. A consulta de forma em torno do corpo da raposa não encontrou collider não-terreno. Isso confirma posição visual/terreno e ausência de colisores presentes na cena, não uma simulação hidrodinâmica ou colisão de boca com água.

`drink`, `eat` e `inspect` usam alcance de 1,5 m planar (`hypot(Δx, Δy)` em coordenadas Python; elevação não entra no cálculo). A ação verifica também o segmento da grade geográfica e obstáculos lógicos explícitos. Não consulta a malha visual da água nem colisões decorativas do Godot. O caminho da ação termina no anchor caminhável; o anchor não foi alterado. O sampler efetivo em 1 m usado por `is_walkable_at` mede 37,75° no anchor do lago para o limite 38°. A derivada submétrica (40,56°) é sensível à discretização e não é a regra de caminhabilidade usada pelo contrato; não foi utilizada para reprovar nem para alterar o terreno.

Não foi necessário mover fonte ou anchor. O trecho raso/fluvial e o lago são visualmente coerentes com a raposa parada na margem, mas a água permanece apresentação visual, sem collider próprio; não há natação nem interação física simulada.

### Consumo com backend local offline

`test_offline_live_backend_drinks_each_water_source` executa o `LiveDemoService` real do backend com `ScriptedMockProvider` offline, em SQLite descartável e sob a proteção de rede dos testes. Para cada fonte, executa uma sessão delimitada de dois ciclos e confirma evento autoritativo de consumo do ID alvo, saldo 8→7, sede conforme as regras biológicas existentes e revisão temporal 0→2. Não foram fabricadas mensagens WebSocket para simular o consumo. É um teste de serviço backend in-process; não afirma uma sessão simultânea de processo Godot conectado por WebSocket.

### Reinicialização e persistência

O teste descartável `test_backend_restart_creates_new_session_instead_of_resuming_world_state` consome água, encerra o serviço e constrói outro serviço sobre o mesmo SQLite temporário. O segundo serviço não oferece snapshot para o session ID anterior; `create_session` emite outro session ID e cria mundo/clock novos (saldo inicial 8, revisão 0). Logo, o runtime não apresenta a nova sessão como retomada da antiga. Quantidades de recursos e restauração completa do mundo **não são persistidas**. Essa funcionalidade não está implementada e não deve ser descrita como retomada; os dados históricos fora do SQLite temporário não foram acessados.

### Associações após bake reorganizado

`godot/tests/validate_ecosystem_bake_associations.gd` carrega uma cópia da cena em memória e reverte a ordem dos buffers de instâncias MultiMesh, sem salvar nem substituir o bake de produção. As seis associações por caminho de asset + posição continuam resolvendo após a reordenação. Em cópias temporárias, deslocar/remover a transform produz zero matches e duplicar a posição produz dois matches; em ambos os casos o resolver falha explicitamente em vez de selecionar silenciosamente. Não foi executado o gerador de bake nem escrito novo bake. Este é o procedimento equivalente de reorganização das instâncias; não prova estabilidade contra mudanças arbitrárias de posição/asset.

### Cenários A–M

| Cenário | Resultado |
|---|---|
| A — Carregamento | **APROVADO** — 20 IDs no manifesto, sem duplicação. |
| B — Correspondência espacial | **APROVADO** — convenção v2, seis associações investigáveis, transforms do bake atual e reordenado. |
| C — Hidratação | **APROVADO COM RESSALVAS** — serviço backend mock consome cada fonte; cena real mostra raposa seca e orientada à água. A malha de água não tem collider e Godot não esteve conectado por WebSocket durante esse consumo. |
| D — Alimentação | **APROVADO** — quatro arbustos e consumo backend mock exercitados; regra biológica sem alteração. |
| E — Esgotamento | **APROVADO** — saldo finito, rejeição posterior e frutos ocultos sem remover a estrutura. |
| F — Investigação | **APROVADO** — alcance/resultado e descoberta parcial existentes; sem propriedades antecipadas. |
| G — Estruturas naturais | **APROVADO** — sete referências carregadas, sem benefício fisiológico novo. |
| H — Região desconectada | **APROVADO** — `rock-shelter-02` permanece localmente caminhável e desconectado do spawn; sem rota/teleporte. |
| I — Isolamento cognitivo | **APROVADO** — manifesto global não é injetado na percepção. |
| J — Reconexão do viewer | **APROVADO COM RESSALVAS** — snapshot in-process preserva saldo; reinício do backend é uma nova sessão, não uma retomada. |
| K — Isolamento ambiental | **APROVADO** — IDs e memória espacial filtrados por ambiente; sem bancos históricos usados. |
| L — Estabilidade visual | **APROVADO COM RESSALVAS** — teste em memória reordena buffer e confirma rejeição de ausente, deslocado e duplicado; nenhum novo bake físico foi gravado. |
| M — Preservação temporal | **APROVADO** — consumo avança só pelo contrato da ação; snapshots/reconexão não avançam clock. |

### Execução e revisão

- Baseline antes das duas novas verificações automatizadas: 354 testes Python aprovados.
- Testes de consumo hídrico e reinicialização: aprovados; suite final completa: **356 testes aprovados**, sem provider real.
- `compileall`: aprovado. `pip check`: “No broken requirements found”. `git diff --check`: aprovado.
- Godot 4.4 headless: validadores 007E, 008, 009B, 009C, 009D.1, 009D visual, 009E e visuais 009E.2 aprovados. Reordenamento/duplicidade/remoção executados na cópia de cena em memória; erros `push_error` desses casos são a rejeição esperada e as assertions passaram.
- Godot gráfico real: 12 capturas (quatro ângulos por cada uma das três fontes), Compatibility na RX 580; inspeção visual confirma a raposa posicionada em margem seca, voltada para a água. Capturas são evidência visual, não aprovação artística humana.
- Revisão independente: duas tentativas com o subagente testador responderam fora de escopo sobre eleições. Não houve revisão independente válida e ela não é contada como aprovada.
- Backup complementar anterior às alterações desta correção: `backups/RAP-WORLD-009E2-correction-pre-change/` com hashes e estado do working tree.
- Nenhum asset, coordenada permanente, anchor, manifesto geográfico, caminhabilidade, cena de produção, bake, banco histórico, regra biológica ou relógio foi alterado. Zero chamadas à NVIDIA e zero créditos consumidos.

## Veredito atualizado

**APTO COM RESSALVAS NÃO IMPEDITIVAS.** Os 13 cenários têm resultado explícito; C, J e L mantêm os limites descritos. O backend não persiste quantidades após reinício total e a água é visual, sem collider; a API rejeita uma retomada do session ID antigo e inicia sessão nova com novo ID, sem anunciar continuidade. Não iniciar RAP-WORLD-009F.
