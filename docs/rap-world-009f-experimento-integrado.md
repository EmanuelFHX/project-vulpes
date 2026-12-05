# RAP-WORLD-009F — Primeiro experimento integrado

**Data:** 2026-12-01
**Estado:** complemento dos cenários executado; **não apta para aprovação operacional**
**Provider:** `ScriptedMockProvider` offline; sem inferência real.

> O complemento ao final deste documento atualiza a matriz A–M e as limitações do primeiro passe. As seções anteriores permanecem como registro histórico daquela execução.

## Resultado

Foi estabelecida uma sessão real entre o backend local e `SimulationWorld3D.tscn` pelo WebSocket v1. O backend criou sessões descartáveis, validou as ações e publicou snapshots/eventos; o Godot aplicou as poses, as ações visuais, o estado de recursos e o relógio. A reconexão do viewer recebeu novo snapshot da mesma sessão e preservou quantidade e tempo.

O critério de aprovação ainda não foi atendido: o modelo de água continua sem collider e a bancada 009E.2 não certifica fisicamente a aproximação para beber. O backend aceitou `drink` com base no seu contrato lógico, mas isso não comprova colisão, contato físico com a margem ou distância da cabeça à superfície. Não alterei água, terreno, alcance nem caminhabilidade para contornar essa limitação.

## Configuração e limites

- App mock local em `127.0.0.1:8019`, com SQLite dentro de `TemporaryDirectory`, provider `mock.scripted` e credencial NVIDIA explicitamente desabilitada no app. Os requests foram somente para `127.0.0.1`; a execução foi feita pelo comando protegido `rtk proxy`.
- Quatro perfis completos, cada um limitado a uma execução de três ciclos: água, alimento, inspeção e movimento/espera/repouso. Um perfil adicional termina após uma inspeção rejeitada. Não houve ciclos automáticos fora desses limites.
- Ambiente: `rap-world-001-geography-v2-ecosystem-v1`; WebSocket v1; convenção `godot_xz_to_python_xy_v2`; `simulation_time` v1.
- Os perfis de água, alimento e inspeção usam arquivos geográficos experimentais em `godot/data/rap-world-009f-run2/`, alterando apenas o marcador inicial para um cenário descartável próximo ao alvo. O perfil de movimento usa o spawn aprovado `(0, 0)`. Manifestos oficiais, cenário de produção e Environment ID não foram alterados.
- Sessões e banco foram efêmeros. Reconexão foi testada enquanto o mesmo backend continuava ativo; reinício completo do backend não foi apresentado como retomada de sessão.

## Correções feitas durante a integração

1. O Godot 4.4 desserializou valores numéricos inteiros do JSON como `float` (ex.: `contract_version: 1.0`). O adaptador temporal exigia `TYPE_INT` e rejeitava o snapshot v1 válido. A validação agora aceita apenas números finitos e integralmente representáveis, preservando rejeição de frações.
2. O snapshot funcional do backend expõe coordenadas autoritativas Python XY, enquanto a cena guarda XYZ Godot. A associação visual agora aplica a conversão espacial v2 e compara X/Z; a altitude visual continua proveniente da geografia Godot, pois não é transmitida como elevação autoritativa Python.
3. Percepções reais serializam objetos como `object_ref.object_id`; o registro Godot só reconhecia `object_id` na raiz. O registro aceita ambos os formatos, sem modificar o contrato.
4. O runner experimental instalava um monkey patch global no import, contaminando testes que exercitam as três fontes de água. A instalação foi limitada às requisições da aplicação experimental. A suíte completa voltou a passar.

## Execuções integradas e evidências

Os arquivos JSON de evidência incluem session ID, protocolo, convenção, diagnósticos antes/depois, eventos WebSocket, ciclos persistidos e estado visual dos recursos após reconexão. A ordem confirmada nos perfis suplementares é cronológica (do primeiro ao último ciclo); a descrição de ordem inversa no relatório original estava incorreta.

| Perfil | Execução autoritativa observada | Estado reconciliado |
|---|---|---|
| Água | `approach → drink → observe`, todos bem-sucedidos; `drink` consumiu 1 unidade e reduziu sede de 26,25 para 2,5 na transição da ação. | `water-river-01`: 8 → 7; relógio 06:00 → 06:01; após reconexão permaneceu em 7. |
| Alimento | `eat → observe → wait`, todos bem-sucedidos; `eat` consumiu 1 unidade e reduziu fome de 20 para 1, conforme o efeito existente e o metabolismo por tick. | `food-berries-01`: 5 → 4, disponível; relógio 06:00 → 06:03; arbusto permaneceu instanciado. |
| Inspeção válida | `inspect rock-01 → observe → wait`, bem-sucedidos. A inspeção revelou apenas `forma=irregular`; o ciclo seguinte incluiu a descoberta entre as memórias usadas. | Posição final correspondeu ao ponto experimental do alvo; relógio 06:00 → 06:04. |
| Movimento e tempo | No spawn oficial: `approach (3,0) → wait(1) → rest(1)`, bem-sucedidos. | Posição final Python `(3,0)`; 18:59 → 20:00, 3.663.000.000 µs acumulados; período ambiental mudou de entardecer para noite. Energia recuperou pela regra existente de `rest`. |
| Inspeção rejeitada | Tentativa de inspecionar `rock-02` quando a percepção apresentava apenas `rock-01`; ciclo ficou `rejected`, `action_available_at_decision=false`, código `action_not_available`. | A execução foi interrompida após a rejeição; relógio permaneceu em 06:00 e nenhuma descoberta foi registrada. |

As percepções armazenadas nos ciclos mostram somente os objetos visíveis em cada perfil. O snapshot do operador continha as 20 entidades; `functional_entities` não é campo de `PerceptibleWorldState` nem foi acrescentado ao contexto cognitivo. O backend não persiste o prompt bruto do provider: foram registrados os context metrics, a percepção e os resultados. Assim, a separação é confirmada pelo contrato/código e pelos dados persistidos disponíveis, não por um arquivo de prompt completo.

Capturas reais do Godot conectado ao backend local:

- Água: [snapshot](../godot/screenshots/rap-world-009f-water-snapshot.png), [resultado](../godot/screenshots/rap-world-009f-water-resultado.png), [reconexão](../godot/screenshots/rap-world-009f-water-reconexao.png), [modo imersivo](../godot/screenshots/rap-world-009f-water-imersivo.png), [evidência JSON](../godot/screenshots/rap-world-009f-water-evidence.json).
- Alimento: [snapshot](../godot/screenshots/rap-world-009f-food-snapshot.png), [resultado](../godot/screenshots/rap-world-009f-food-resultado.png), [reconexão](../godot/screenshots/rap-world-009f-food-reconexao.png), [evidência JSON](../godot/screenshots/rap-world-009f-food-evidence.json).
- Inspeção e inspeção rejeitada: [resultado válido](../godot/screenshots/rap-world-009f-inspect-resultado.png), [resultado rejeitado](../godot/screenshots/rap-world-009f-inspect-rejected-resultado.png), [JSON rejeitado](../godot/screenshots/rap-world-009f-inspect-rejected-evidence.json).
- Movimento e transição atmosférica: [antes](../godot/screenshots/rap-world-009f-wait-rest-snapshot.png), [noite após `rest`](../godot/screenshots/rap-world-009f-wait-rest-resultado.png), [reconexão](../godot/screenshots/rap-world-009f-wait-rest-reconexao.png), [evidência JSON](../godot/screenshots/rap-world-009f-wait-rest-evidence.json).

## Reconexão, memória e autoridade

- O viewer desconectou e reconectou sem encerrar o backend. O snapshot novo trouxe posição, tempo e inventário funcional atualizados; os perfis de água e alimento mantiveram respectivamente 7 e 4 unidades, sem duplicação ou repetição de ação.
- A inspeção criou uma descoberta autoritativa associada a `rock-01`; o histórico de ciclos mostra memória episódica e semântica recuperada em ciclos subsequentes. Isso comprova o encadeamento dos componentes, não aprendizado emergente.
- O Godot não iniciou ciclos: a execução limitada partiu do endpoint local do backend. Modo integrado permaneceu ativo; modo pesquisador e modo imersivo foram capturados. As câmeras continuaram como observação visual.
- Ações de eat/drink e efeitos fisiológicos foram decididos no backend. O estado visual dos frutos/água veio do snapshot após o consumo.
- `rock-shelter-02` não foi visitado na sessão integrada. Seu isolamento continua respaldado pelo teste existente `test_disconnected_shelter_is_retained_without_fabricated_route` e pela suíte; não houve tentativa de travessia durante o runtime desta RAP.

## Desempenho observado

Medições pontuais, não um benchmark estatístico: Windows, Godot 4.4, OpenGL Compatibility, AMD Radeon RX 580 2048SP, 1280×720. No perfil de água: sincronização inicial 34 ms, reconexão 76 ms, operação limitada 475 ms, 42 eventos, provider mock 0 ms por ciclo, 57 FPS no instante da captura e `MEMORY_STATIC` de 70.637.583 bytes. No perfil alimentar: 37 ms, 70 ms, 478 ms, 42 eventos, 55 FPS e 70.692.363 bytes. O contador pontual `TIME_PROCESS` do Godot variou de 76 a 108 ms e não é comparável ao FPS mostrado pela HUD; não o trato como tempo médio de quadro. Não há comparação controlada com a baseline histórica nem extrapolação para provider real.

## Cenários A–M

| Cenário | Estado | Evidência / limite |
|---|---|---|
| A — carregamento | **APROVADO** | Snapshots do backend incluíram 20 entidades; o Godot aplicou o inventário. Cena preservou 10.009 instâncias e 112 lotes conforme regressão Godot. |
| B — correspondência espacial | **APROVADO** | Snapshot v2 XY associado à representação Godot XZ; posição final do perfil de movimento `(3,0)`. |
| C — hidratação | **APROVADO COM RESSALVA** | `water-river-01` consumida e reconciliada 8→7 via backend/WS; collider e validação física não certificados. Outras duas fontes não foram exercitadas no runtime integrado. |
| D — alimentação | **APROVADO** | `food-berries-01` consumida 5→4; efeito fisiológico e estado visual reconciliados. |
| E — esgotamento | **NÃO EXECUTADO EM SESSÃO INTEGRADA** | Testes de regressão E2 cobrem esgotamento; não consumi cinco unidades neste experimento conectado. |
| F — investigação | **APROVADO** | `rock-01` percebida, inspecionada e descoberta `forma=irregular`; tentativa de alvo não percebido foi rejeitada separadamente. |
| G — estruturas naturais | **APROVADO COM RESSALVA** | As sete estruturas vieram no inventário visual; nenhuma interação de abrigo foi simulada. Nenhum benefício fisiológico foi adicionado. |
| H — região isolada | **APROVADO COM RESSALVA** | Teste backend existente confirma `rock-shelter-02` desconectado; não houve travessia no runtime integrado. |
| I — isolamento cognitivo | **APROVADO COM RESSALVA** | Percepções persistidas só contêm alvos visíveis e snapshot global é separado; prompt bruto não é persistido para inspeção independente. |
| J — reconexão | **APROVADO** | Backend mantido ativo; snapshots após reconexão restauraram quantidades e tempo atuais sem reaplicar ação. |
| K — isolamento ambiental | **APROVADO COM RESSALVA** | IDs de sessão/ambiente e regressões existentes foram usados; não foi executado um teste diferencial com memória de um segundo ambiente nesta sessão. |
| L — bake estável | **APROVADO COM RESSALVA** | Regressão E2 da associação/reordenação segue aprovada; nenhum novo bake foi executado nesta RAP. |
| M — preservação temporal | **APROVADO** | Ações avançaram o relógio conforme o contrato; snapshots/reconexões mantiveram o valor; houve transição visual para noite após `rest`. |

## Validação e revisão

- Baseline registrada: 356 testes Python. Resultado final: **358 passed** (1972 warnings de depreciação do `pytest-asyncio`). O primeiro passe encontrou uma falha por monkey patch no import do runner; a causa foi corrigida e a suíte completa repetida com sucesso.
- `compileall`: aprovado. `pip check`: sem dependências quebradas.
- Godot 4.4: validadores headless de 009B, 009C, 009D.1 e 009E.2 passaram. A varredura do editor headless saiu com código 0, mas emitiu erros de progress dialog e `MultiMesh.set_transform_format`; a sessão gráfica 009F e seus capturadores executaram. A origem desses erros de varredura não foi determinada aqui.
- Capturas gráficas conectadas geradas com resolução 1280×720.
- Revisão independente: **não verificada**. O testador não confirmou as alegações do primeiro relatório; não é aprovação artística nem revisão técnica aprovada.
- Repositório já tinha um working tree extenso e não limpo antes desta RAP; nenhuma alteração alheia foi revertida.
- Backup: `backups/RAP-WORLD-009F-pre-change/`. Além das cópias/hash de `INDEX.md`, `PROJECT_STATE.md` e `ROADMAP.md`, `source/` contém reconstrução fiel dos quatro arquivos Godot antes dos ajustes desta RAP; hashes em `SOURCE_SHA256SUMS.txt`.

## Arquivos desta RAP

- Runner limitado: `brain/app/experiments/rap_world_009f_mock_app.py`.
- Preparação de spawns descartáveis: `brain/app/experiments/prepare_rap_world_009f.py`.
- Teste de perfis: `brain/tests/test_rap_world_009f_mock_app.py`.
- Capturador da sessão live: `godot/tests/capture_rap_world_009f_live.gd`.
- Correções de fronteira: `godot/scripts/SimulationTimeVisualAdapter3D.gd`, `SimulationEcosystemVisuals3D.gd`, `SimulationEntityRegistry3D.gd`; regressão em `godot/tests/validate_ecosystem_initial_v1_visuals.gd`.
- Capturas e JSONs: `godot/screenshots/rap-world-009f-*`.
- Dados de spawn descartáveis: `godot/data/rap-world-009f-run2/`.

## Limitações e veredito

Não houve esgotamento de alimento em sessão live, consumo conectado das três fontes hídricas, validação física/colisão da água, reinicialização completa com retomada da sessão, execução do cenário shelter durante live, teste diferencial de memória entre ambientes, inspeção das oito câmeras ou teste da interface em modo observador. O servidor demonstração é efêmero: reiniciar o backend inicia sessão nova, não retoma quantidades consumidas. A aprovação estética continua humana.

**Veredito: NÃO APTO.** A conexão real, snapshots, ações, consumo parcial e reconciliação foram demonstrados; a ausência de certificação física para beber e os cenários operacionais não executados impedem declarar o primeiro experimento integrado aprovado.

**Próxima etapa:** nenhuma RAP posterior foi iniciada. A RAP-WORLD-010 permanece sem autorização.

## Complemento — cenários operacionais, 2026-12-01

### Execução e evidências

Foram repetidos cinco perfis, cada um em backend local separado, sessão e SQLite descartáveis, `ScriptedMockProvider`, requests limitados a loopback pela proteção `rtk proxy` e execução gráfica Godot 4.4. Não houve chamada a serviço externo ou inferência NVIDIA. Cada perfil teve limite explícito de até nove ciclos; nenhum loop autônomo ficou ativo. O runner da captura também verificou após o snapshot que `set_authorized_position` e `set_target` são recusados e que `set_demo_enabled(true)` não reativa a demonstração durante a sessão conectada.

| Perfil | Ações autoritativas | Estado de recurso | Sincronização após reconexão |
|---|---|---|---|
| `water-river-02` | `approach`, `drink`, `observe`: todas `succeeded`. | 8 → 7; sede 26,25 → 2,5 na ação `drink`. | Quantidade, pose e relógio compararam com snapshot; sync inicial 33 ms, reconexão 71 ms. |
| `water-lake-01` | `approach`, `drink`, `observe`: todas `succeeded`. | 8 → 7; sede 26,25 → 2,5 na ação `drink`. | Estado reconciliado; sync inicial 33 ms, reconexão 80 ms. |
| `food-exhaust` | Cinco `eat` bem-sucedidos e o sexto rejeitado com `action_not_available`. | 5 → 0. Cada consumo reduziu uma unidade. O efeito de fome da regra existente saturou em 1; não houve benefício adicional após isso. | Quantidade zero e indisponibilidade preservadas; o evento de rejeição não avançou relógio nem biologia. Sync inicial 33 ms, reconexão 69 ms. |
| `water-exhaust` | Oito `drink` bem-sucedidos e o nono rejeitado com `action_not_available`. | 8 → 0. A sede chegou ao piso existente de 1,25; consumo posterior não produziu benefício. | Quantidade zero preservada no snapshot e o marcador lógico continuou associado à água visual; rejeição não avançou o relógio. Sync inicial 33 ms, reconexão 78 ms. |
| `structure-inspect` | `observe`, `inspect`, `observe` em `burrow-01`: bem-sucedidas. | Sem consumo. O registro identifica a estrutura como “Abertura baixa na estrutura de terra”; não foi concedido efeito fisiológico de abrigo. | Snapshot e relógio reconciliados; sync inicial 33 ms, reconexão 75 ms. |

As capturas e resultados por perfil estão em [screenshots/rap-world-009f-supplement](../godot/screenshots/rap-world-009f-supplement/); o resumo de ciclos, FPS, latências e auditoria dos prompts está em [009f-complement-summary.json](../godot/screenshots/rap-world-009f-supplement/009f-complement-summary.json). Os arquivos `*-evidence.json` contêm resultados, quantidades, tempo e estado após reconexão. As execuções demonstram contratos e fluxo integrado com provider mock, não comportamento cognitivo emergente.

### Certificação física da água — impeditivo permanece

Godot 4.4 Compatibility renderizou a cena com o modelo original, escala atual e poses originais `Idle` e `Idle_2_HeadLow`. Foram amostrados terreno e superfície aquática. O esqueleto possui `Head`, mas não possui osso nomeado para mandíbula, focinho, nariz ou boca; portanto o ponto de contato da boca não pôde ser medido diretamente. A posição de `Head` é apenas uma referência corporal, não prova submersão da boca. As capturas também revelam que os trechos do rio são lâminas visuais elevadas sobre o terreno, sem volume físico que demonstre contato.

| Fonte | Fonte Godot XYZ (m) | Python XY v2 | Âncora Godot XYZ (m) | Terreno / água (m) | `Head` − superfície, Idle / HeadLow (m) | Grade / alcance |
|---|---|---|---|---|---|---|
| `water-river-01` | `(65,8563; 0,3380; −15)` | `(65,8563; 15)` | `(64,3563; −0,7537; −15)` | terreno −0,7537; superfície 0,3380; água 1,0917 m acima do apoio | −0,7122 / −0,8308 | Âncora caminhável e conectada; fonte–âncora 1,5 m. |
| `water-river-02` | `(78,9849; 0,4021; 25)` | `(78,9849; −25)` | `(77,4849; −0,5776; 25)` | terreno −0,5776; superfície 0,4021; água 0,9797 m acima do apoio | −0,5356 / −0,6579 | Âncora caminhável e conectada; fonte–âncora 1,5 m. |
| `water-lake-01` | `(48,8803; 0,4500; 95,0058)` | `(48,8803; −95,0058)` | `(47,4449; 0,6775; 95,4412)` | terreno 0,6775; superfície 0,4500; superfície 0,2275 m abaixo do apoio | +0,5166 / +0,4017 | Âncora caminhável pela regra atual e conectada; fonte–âncora 1,5 m; encosta íngreme na vista. |

`drink` usa alcance lógico planar de 1,5 m, sem componente vertical ou colisão do mesh aquático; as posições candidatas passaram esse contrato e o backend reduziu quantidades. Isso não certifica aproximação corporal. As capturas laterais e HeadLow estão em [rio 1](../godot/screenshots/rap-world-009f-supplement/water-river-01-Idle_2_HeadLow.png), [rio 2](../godot/screenshots/rap-world-009f-supplement/water-river-02-Idle_2_HeadLow.png) e [lago](../godot/screenshots/rap-world-009f-supplement/water-lake-01-Idle_2_HeadLow.png); os dados medidos estão em [geometry.json](../godot/screenshots/rap-world-009f-supplement/geometry.json). A pose é demonstração de bancada, não captura do ciclo live de consumo.

Uma varredura de 360 ângulos da borda do lago encontrou, no melhor ponto local caminhável, fonte `(49,0239; 0,45; 95,9130)` e apoio `(47,5769; 0,6738; 96,3082)`. A superfície permanece 0,2238 m abaixo do terreno, diferença praticamente igual ao ponto aprovado; o `Head` no clipe HeadLow ainda fica 0,4232 m acima da água e a inclinação reportada pela câmera é 40,2°. A captura é [lake-bank-best-sample.png](../godot/screenshots/rap-world-009f-supplement/lake-bank-best-sample.png). Esta alternativa não resolve o acesso e não é recomendada como correção.

Foram capturados dois candidatos ao longo do mesmo rio, sem gravá-los em nenhum manifesto; as posições e medições estão em [water-candidate-options.json](../godot/data/rap-world-009f-supplement/water-candidate-options.json):

| Candidato (não aprovado) | Fonte Godot XYZ | Apoio Godot XYZ | Mudança da fonte aprovada | Diferença água–terreno | `Head` − água (HeadLow) | Inclinação na captura |
|---|---|---|---|---|---|---|
| Candidato para `water-river-01` | `(70,4192; 0,3148; −5)` | `(68,9192; −0,2805; −5)` | 10,99 m | 0,5953 m acima do apoio | −0,3323 m | 10,4° |
| Candidato para `water-river-02` | `(75,1662; 0,2690; 5)` | `(73,6662; −0,2399; 5)` | 20,36 m | 0,5089 m acima do apoio | −0,0864 m | 6,9° |

Cada apoio está a 1,5 m da fonte, é caminhável e foi aceito pelo posicionador visual. Em Python XY v2, as fontes são `(70,4192; 5)` e `(75,1662; −5)`. Os pontos ficariam a cerca de 11,1 m um do outro, concentrando os dois recursos no mesmo segmento. Capturas: [candidato rio 1](../godot/screenshots/rap-world-009f-supplement/river01-candidate-z-5.png) e [candidato rio 2](../godot/screenshots/rap-world-009f-supplement/river02-candidate-z-5.png). Embora o `Head` se aproxime do plano, continua sem medição do focinho e a cena não demonstra suporte/contato corporal sem submersão. Portanto são opções para revisão conjunta, não uma correção certificada nem autorização de mudança espacial.

### Esgotamento, estrutura, barreira e isolamento

- O perfil de alimento executou cinco consumos backend reais da sessão mock e rejeitou a sexta tentativa. A quantidade terminou em zero, sem valor negativo. Após reconectar o viewer, quantidade zero e `available=false` permaneceram; o arbusto não foi removido. Acrescentei ao validador Godot uma asserção de que a superfície identificada como fruto tem alfa zero após esgotamento; a regressão passou com uma superfície de fruto escondida. Isso confirma a regra visual, além do metadado. Nenhuma taxa fisiológica foi alterada.
- O perfil de água consumiu as oito unidades de `water-river-01`, rejeitou a nona e manteve rio/cena visual; o evento de esgotamento atualizou o marcador funcional, não a malha geográfica. A rejeição teve estado biológico ausente e o mesmo tempo acumulado do oitavo consumo.
- `burrow-01` foi percebida a 1 m e inspecionada no backend conectado. Não houve uso como abrigo. A captura de cena não torna a estrutura visualmente fácil de identificar, pois a vegetação a encobre parcialmente; não declaro aprovação artística.
- Para a barreira, o teste de executor `test_backend_rejects_direct_step_across_river_shore_mask` tenta cruzar uma célula bloqueada do rio e recebe `blocked`, preservando a pose. `test_disconnected_shelter_is_retained_without_fabricated_route` mantém `rock-shelter-02` existente e desconectado. É validação determinística backend, não tentativa cognitiva/live via WebSocket; não houve travessia nem teletransporte.
- A instrumentação exclusiva do runner gravou hashes SHA-256 e IDs, sem guardar o prompt bruto. Nos cinco perfis, `functional_inventory_key_present=false` e `unperceived_operator_ids_in_prompt=[]`; IDs presentes eram só os percebidos no perfil. O snapshot completo com 20 entidades ficou separado do contexto do provider. Evidência sanitizada está no JSON de resumo.
- O teste disposable de memória `test_spatial_memory_uses_only_the_effective_ecosystem_environment` gravou memória no Environment ID do ecossistema e confirmou consulta vazia para `rap-world-001-geography-v2`. Ele comprova o escopo do armazenamento, mas não foi uma segunda sessão live com duas identidades de ambiente. O requisito K permanece parcial.
- Um novo bake completo foi executado a partir de `WorldGeography3DDecorated.tscn` para a cena descartável `godot/data/rap-world-009f-supplement/WorldGeography3DDecoratedOptimized-bake-test.tscn`: 10.009 instâncias, 112 lotes, zero raízes incompatíveis. As seis associações (`rock-01`, `rock-02`, dois troncos e duas árvores) resolveram por asset/transformação após reconstrução; a regressão também rejeita referências ausentes, deslocadas ou ambíguas e a reordenação de buffers. Evidência: [bake-evidence.json](../godot/data/rap-world-009f-supplement/bake-evidence.json). O bake de produção não foi substituído.

### Câmeras, benchmark e erros

Em cada perfil o capturador percorreu os oito modos de câmera e três modos de interface por API, gerou capturas 1280×720 e confirmou que comandos de posição local são bloqueados, a demonstração não reativa e a câmera não conduz a raposa. Isso valida seleção programática e isolamento no modo conectado; não é um ensaio de controle manual de mouse.

Cada sessão mediu 10 s com vsync ligado, Godot 4.4/OpenGL Compatibility, Windows, AMD Radeon RX 580 2048SP, 1280×720. Resultados dos cinco perfis: média entre 60,09 e 60,20 FPS, 16,61–16,64 ms por quadro, memória estática 57,4–59,3 MB, sincronização inicial 33 ms e reconexão 69–80 ms. O FPS está limitado pelo VSync. O processamento ScriptedMockProvider reportou 0 ms; latência de execução backend medida foi 222–630 ms conforme o perfil. Não é estimativa de inferência real nem comparação controlada com baseline anterior.

Os cinco logs gráficos ainda terminam com `Texture with GL ID 107/108: leaked 21844 bytes` no encerramento GLES3. Não houve falha visual durante a sessão, mas a origem/ownership permanece não resolvida. A varredura anterior do editor headless também emitiu `Progress dialog` enquanto encerrava durante a fila de importação e `MultiMesh.set_transform_format`; os validadores runtime 009B–009E e a execução gráfica não reproduziram estes erros. Os recursos serializados apresentam `transform_format=1` antes de `instance_count=1`, e os setters do baker seguem a mesma ordem; a causa específica dentro do carregamento/editor não foi isolada. As mensagens não foram ocultadas nem tratadas como aprovadas.

### Matriz A–M revisada

| Cenário | Estado final | Evidência/limite |
|---|---|---|
| A — carregamento | **APROVADO** | Snapshot contém exatamente 20 entidades; cena 10.009 instâncias/112 lotes. |
| B — correspondência espacial | **APROVADO** | Posições v2 e cenas/bake correspondentes; reconciliação nos perfis. |
| C — hidratação | **REPROVADO** | As três fontes foram consumidas no backend e reconectadas; nenhuma está fisicamente certificada. `Head` do rio fica abaixo do plano e o do lago acima; não há osso de boca nem prova corporal sem interseção. Bloqueia aprovação operacional. |
| D — alimentação | **APROVADO** | `food-berries-01` 5→0 pelo backend; regra visual esconde frutos e mantém o arbusto. |
| E — esgotamento | **APROVADO** | Tentativas extras para comida e água rejeitadas; zero persiste no snapshot, sem quantidade negativa, regeneração ou efeito biológico na rejeição. |
| F — investigação | **APROVADO** | `rock-01` e `burrow-01` foram investigados conforme dados visíveis; inspeção de alvo não percebido foi rejeitada. |
| G — estruturas | **APROVADO COM RESSALVAS** | `burrow-01` percebida/inspecionada, sem efeito de abrigo; legibilidade da captura é limitada pela vegetação. |
| H — região isolada | **APROVADO COM RESSALVAS** | Executor bloqueia passo pelo rio e `rock-shelter-02` segue sem rota; cenário não foi feito via agente/WebSocket. |
| I — isolamento cognitivo | **APROVADO** | Auditoria dos contextos dos cinco perfis não encontrou inventário global ou IDs não percebidos; prompts brutos não foram persistidos. |
| J — reconexão | **APROVADO COM RESSALVA** | Reconnect do viewer ao backend ativo preservou zero, quantidades, relógio e entidades. Reinicialização completa do backend não retoma sessão. |
| K — isolamento ambiental | **APROVADO COM RESSALVA** | Teste em SQLite descartável separa memória do Environment ID anterior; não houve duas sessões integradas live. |
| L — bake estável | **APROVADO** | Novo bake descartável 10.009/112; seis associações resolvidas e casos ambíguos/ausentes rejeitados. |
| M — preservação temporal | **APROVADO** | Reconnect não avançou o relógio; ações concluídas avançaram conforme o contrato; rejeições e snapshots não avançaram. |

### Validação técnica e revisão

- Baseline pré-complemento registrada: 358 testes Python. Resultado final da suíte protegida: **360 passed**, 1.972 warnings de depreciação de `pytest-asyncio`.
- `compileall`, `pip check` (`No broken requirements found`) e `git diff --check`: passaram.
- Regressões Godot headless aprovadas: 007E e 007E isolada A–D, 008, 009B, 009C, 009D.1, 009E, validação visual 009E.2 e associações bake. O bake descartável completo também terminou com exit 0. O caso negativo da validação bake emite `push_error` esperado ao confirmar que associações movidas/duplicadas/ausentes são rejeitadas.
- O teste de esgotamento visual foi reforçado e passou: 1 superfície de fruto identificada com alpha zero; arbusto permanece; 10.009 instâncias e 112 lotes.
- Revisão independente anterior de Curie recomendou **não aprovar** por água e limites dos cenários, mas não revisou esta complementação. As solicitações de revisão desta etapa retornaram respostas fora do escopo; não houve revisão independente final desta complementação, nem aprovação artística.
- Working tree já estava extenso e não limpo antes desta complementação; nada foi revertido. Backups incrementais preservados em `backups/RAP-WORLD-009F-complement*-pre-change/`; hashes dos documentos antes desta consolidação estão em [SHA256SUMS.md](../backups/RAP-WORLD-009F-complement7-pre-docs/SHA256SUMS.md). Alguns backups anteriores da RAP 009F original são reconstruções, limitação já registrada; os backups incrementais desta complementação são cópias dos arquivos exatos antes das respectivas edições.
- O artefato `survey_rap_world_009f_water_candidates.gd` e `water-candidates.json` só amostram e capturam candidatos descartáveis; não modificam cena, manifesto, água ou terreno oficiais.

**Veredito atualizado: NÃO APTO.** A integração operativa, os esgotamentos, o isolamento do contexto do provider e o bake estão comprovados; a certificação corporal de beber permanece impeditiva. As duas posições fluviais candidatas exigem revisão conjunta, e a varredura do lago não encontrou alternativa significativamente melhor. Não foram alteradas as coordenadas aprovadas nem os contratos. **RAP-WORLD-010 não iniciada.**

## Revisão do critério de hidratação — 2026-12-02

Por decisão explícita do responsável pelo projeto, o contato anatômico exato do focinho com a superfície aquática deixou de ser critério impeditivo da versão inicial. Isso altera o critério de aprovação; **não** significa que o contato tenha sido comprovado. As 72.448 amostras, capturas e conclusões negativas anteriores permanecem preservadas como documentação histórica e limitação visual conhecida.

O adaptador visual agora mapeia o evento autoritativo `action.started` de `drink` para `Idle_2_HeadLow`, marcado como representação provisória. A ação só é apresentada quando iniciada pelo backend; o Godot não consome água nem altera estado. A mensagem diagnóstica informa que o contato anatômico não foi comprovado. O teste `validate_rap_world_009c_actions.gd` confirma o clipe, o caráter provisório, os eventos duplicados/rejeitados e a integração do controlador na cena.

Para a parte funcional, foram reutilizados os resultados da complementação integrada anterior: sessões locais limitadas com ScriptedMockProvider offline e Godot conectado por WebSocket executaram `drink` nas três fontes (`water-river-01`, `water-river-02`, `water-lake-01`), com redução 8→7 em cada fonte, resultado autoritativo, consequência fisiológica, avanço temporal e reconciliação visual registrados nas evidências anteriores. Não houve nova sessão de backend nesta revisão, pois essa evidência permanece válida; o que mudou agora foi somente o mapeamento visual/teste, não os contratos ou a lógica de consumo.

### Regressão desta revisão

- Suíte Python protegida, via `brain/.venv`: **360 passed**, 1.972 avisos de depreciação do `pytest-asyncio`.
- Godot headless: RAP-WORLD-009B, 009C, 009D.1, RAP-WORLD-008, validação visual 009E.2 e modos isolados 007E A–D passaram.
- Validação das associações de bake: passou; as mensagens `push_error` de casos movido/duplicado/ausente são resultados negativos esperados do validador, que rejeitou tais associações.
- `validate_ecosystem_water_fox.gd` não é executável como captura headless nesta configuração: renderer dummy fornece textura nula e `save_png` falha. Não foi usada como validação gráfica. As capturas reais e os registros integrados anteriores continuam sendo a evidência visual disponível; esta revisão não criou novas capturas de runtime.
- A revisão independente não ocorreu: a resposta do subagente testador foi fora do escopo. Não se declara aprovação independente.
- Nenhuma chamada NVIDIA, inferência real, alteração de backend, manifesto, coordenadas, água, terreno, caminhabilidade, recursos ou bancos históricos foi realizada.

**Veredito RAP-WORLD-009F: APTO COM RESSALVAS NÃO IMPEDITIVAS**, conforme o critério revisado pelo responsável. A ressalva é visual: `Idle_2_HeadLow` é provisória e não comprova contato do focinho com a água; refinamento corporal futuro. A conclusão anterior de impedimento geométrico permanece no histórico, mas deixa de bloquear esta versão por decisão do responsável. **RAP-WORLD-010 não iniciada.**
