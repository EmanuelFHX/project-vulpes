# RAP-WORLD-009E — Entidades e recursos funcionais

**Estado:** infraestrutura visual implementada e validada em mocks. **Veredito: AGUARDANDO DECISÃO ARQUITETURAL** para cadastrar recursos permanentes no mapa v2. A visualização não cria entidades nem concede conhecimento ao agente.

## Preparação e preservação

O working tree já continha alterações rastreadas e arquivos não rastreados das etapas anteriores. O inventário inicial está em `backups/RAP-WORLD-009E-pre-change/working-tree-before.txt`; os arquivos preexistentes modificados nesta etapa foram copiados para o mesmo backup e têm hashes SHA-256 em `SHA256SUMS.txt`. Nenhum arquivo foi removido, limpo ou revertido.

Baseline antes da mudança: suíte Python **340 passed, 1.927 warnings**. As regressões Godot 007E, 008, 009B, 009C e 009D.1 passaram antes da implementação. Os 1.927 avisos são os de depreciação `pytest-asyncio` já presentes.

## Contratos observados

O backend separa `RealWorldObject` interno do contrato perceptível (`brain/app/simulation/models.py` e `brain/app/schemas/contracts.py`). O registro interno contém ID, posição, aparência, propriedades aparentes/ocultas, estado, ações permitidas, estágios de inspeção, colisão e bloqueio de visão/movimento. Esses dados internos não são serializados integralmente ao agente.

O contrato de manifesto `World3DManifest` (`brain/app/simulation/world3d.py`) aceita objetos funcionais explícitos com `object_id`, tipo, posição, aparência, `simulation_enabled`, ações utilizáveis, flags de bloqueio e, para recursos, tipo e quantidade. Conversões usam `godot_xz_to_python_xy_v2`: Python X = Godot X e Python Y = −Godot Z. A altitude visual é amostrada pelo terreno, sem alterar a coordenada autoritativa 2D.

Os snapshots do live demo e da rota de sessão contêm `objects` e `resources` da **percepção atual**. `objects` inclui ID, aparência, propriedades aparentes, estado aparente e descobertas; não inclui posição absoluta. `resources` inclui ID, tipo, posição Python, disponibilidade, quantidade, `unit_size` e alcance de interação, enquanto o recurso está visível. Esses arrays não declaram o conjunto global completo e sua ausência não remove a entidade do mundo.

O consumo publicado pelo backend usa `environment.resource.consumed`, com `payload.event.object_ref.object_id` e `data.resource_type`, `units_consumed` e `remaining`. A atualização visual usa somente `remaining`; não subtrai quantidade localmente. `discovery.recorded` só associa a descoberta fornecida pelo evento. `action.rejected` e `action.completed` com `failed` não alteram recursos. O envelope e a sequência continuam sob WebSocket v1 / `LiveSocketClient.gd`; nenhum transporte ou contrato Python foi alterado.

## Inventário e classificação

| Elemento | Estado confirmado | Classe/limite visual |
|---|---|---|
| `stone-01`, `tree-01`, `bush-01`, `structure-01` | Objetos de cenários lógicos do backend, com IDs e dados próprios. | Fixtures/ambientes lógicos; não têm associação comprovada com malhas específicas no mapa v2. Não recebem posição inferida. |
| `water-01`, `food-01` | Recursos de `create_biological_clearing()`, ambiente `biological-clearing-v1`, quantidade inicial 4 e tamanho de unidade 1. | Não são entidades cadastradas no mapa geográfico v2. Suas coordenadas locais desse cenário não foram transplantadas para o mapa de 250 × 250 m. |
| Objetos do manifesto geográfico v2 | `objects=[]`; `obstacles=[]` no arquivo atual `godot/data/world3d_vulpes_v2.json`. | Nenhum recurso/objeto funcional permanente está mapeado no ambiente atual. A máscara/terreno não foi alterada. |
| 10.009 instâncias vegetais e 112 lotes MultiMesh | Composição visual existente. | Decorativas; nenhuma instância foi convertida em entidade. |
| Rio, lago, rochas, tocas, troncos, abrigos e caverna | Estruturas e água existentes no mundo visual. | Decorativos/geográficos até haver ID e contrato funcional correspondente. A caverna continua sem interior explorável. |

Água visível não prova que seja fonte consumível; planta visual não prova que seja alimento. Não há ponto geográfico candidato com coordenada autoritativa no manifesto atual. Pontos no rio/lago e qualquer alimento silvestre precisam de seleção e aprovação do responsável, ID estável, posição v2, tipo, quantidade e propriedades já aceitas pelo contrato. Nenhum desses dados foi inventado ou cadastrado nesta tarefa.

## Arquitetura implementada

`godot/scripts/SimulationEntityRegistry3D.gd` é um registro visual mantido pelo único `SimulationLiveAdapter3D`. A chave é o `object_id`, associada à sessão e ao `environment_id` após validar a convenção espacial. O registro:

- Faz upsert de entidades percebidas e recursos recebidos por snapshot ou percepção incremental.
- Mantém entidades ausentes como cache stale; não as remove com base em uma percepção parcial.
- Limpa o cache ao trocar de sessão e recusa misturar ambientes incompatíveis.
- Preserva posição Python e conversão v2; para recursos posicionados, amostra `TerrainMesh.height_at()` para obter a posição visual no chão.
- Aceita estado de consumo somente de `environment.resource.consumed`; aplicar o mesmo evento duas vezes mantém o mesmo saldo.
- Guarda descobertas apenas quando fornecidas pelo backend. Um ID sem posição fica sem marcador e sem entidade visual inventada.
- Expõe consulta por ID e lista estável de IDs. O pesquisador distingue desconhecido, stale e percebido.

O painel Pesquisador tem seletor por ID, detalhes de tipo, posição autoritativa, posição visual amostrada, vínculo sessão/ambiente, disponibilidade, quantidade, tamanho da unidade, percepção, sequência e origem. O botão **Mostrar marcadores** cria/mostra esferas diagnósticas apenas para recursos percebidos que tenham posição confirmada e altura amostrada. Entrar em Imersivo ou Observador esconde os marcadores. Eles não são entradas sensoriais da raposa.

Snapshots e incrementos com listas/IDs/campos inválidos são rejeitados. O adaptador não se declara sincronizado após snapshot de entidades inválido; a sincronização permanece bloqueada e o diagnóstico explica o motivo. Para recuperar manualmente, use **Desconectar**, **Sair do integrado** e **Conectar live**; a nova conexão WebSocket v1 recebe um snapshot novo. Nenhum evento antigo é reproduzido localmente.

## Ações, tempo e autoridade

`observe`, `inspect`, `approach`, `eat`, `drink`, `rest` e `wait` mantêm o mapeamento visual da 009C. O registro de entidades não escolhe ação, valida alcance, cria descoberta, move a raposa ou consome recurso. Um resultado de ação sem evento/percepção autoritativos não muda a quantidade. Água e alimento sem posição/representação no ambiente v2 continuam não associados; recursos no modo mock são fixtures temporárias.

`simulation_time` v1, persistência, sequência temporal, relógio atmosférico e consequências biológicas não foram alterados. As telas usam snapshots/eventos mock; não houve evolução temporal local, atualização de banco ou inferência.

## Arquivos desta etapa

- Novo `godot/scripts/SimulationEntityRegistry3D.gd`.
- `godot/scripts/SimulationLiveAdapter3D.gd`: integração do registro em snapshot, percepções incrementais, descoberta, consumo, erro e diagnóstico.
- `godot/scripts/SimulationWorld3D.gd`: seletor, detalhes e alternância dos marcadores no modo Pesquisador.
- Novos `godot/tests/validate_rap_world_009e_entities.gd` e `godot/tests/capture_rap_world_009e_mock.gd`.
- Capturas `godot/screenshots/rap-world-009e-pesquisador.png`, `rap-world-009e-entidades-pesquisador.png` e `rap-world-009e-imersivo.png`.
- Atualização do índice, estado e roadmap.

Nenhum Python, manifesto, banco, contrato, WebSocket, replay E-003, terreno, água, floresta, Vegetation Painter, modelo, animação ou estrutura natural foi alterado por esta etapa. Arquivos Python/manifests que já estavam modificados ou não rastreados no working tree foram preservados e não podem ser atribuídos a 009E sem misturar o trabalho anterior.

## Validação

Baseline e suíte final Python: **340 passed, 1.927 warnings**; sem diferenças na contagem. `compileall -q app tests` passou; `pip check` retornou `No broken requirements found`. A suíte completa, incluindo os testes de isolamento de rede do projeto, não iniciou serviço nem provider.

Validador Godot 009E passou em headless e verificou associação, ID duplicado, snapshot parcial, posição v2 e altitude, atualização/consumo idempotente, resultado rejeitado/malsucedido sem consumo, entidade sem posição, ambiente incompatível, stale, troca de sessão, UI de pesquisador, bloqueio de snapshot inválido e ocultação de marcadores.

Regressões Godot 007E, 008, 009B, 009C, 009D visual e 009D.1 passaram. Os relatórios 007E/008 confirmaram uma raposa, 112 lotes MultiMesh e 10.009 instâncias. A execução gráfica mock usou Godot 4.4 Compatibility/OpenGL 3.3, AMD Radeon RX 580 2048SP, 1280×720. As capturas mostram o mundo com dois marcadores mock junto da raposa no modo Pesquisador e os marcadores ausentes em Imersivo. Nenhum aviso de textura GL apareceu nessa captura; isso não prova a origem dos avisos históricos.

Revisão independente estática do subagente testador: **APROVADO COM RESSALVAS**. A rejeição de snapshot inválido bloqueia incrementos até novo snapshot. A recuperação é manual pela interface: **Desconectar**, **Sair do integrado**, **Conectar live**; não há reconexão automática para evitar ciclos diante de ambiente incompatível. A revisão não executou runtime. O comportamento da integração real continua não validado por sessão backend; todas as entradas de entidade da captura são fixtures mock.

`git diff --check` passou sem apontamentos. Não houve benchmark de desempenho, pois esta entrega não altera geometria nem carga de entidades permanentes. Nenhuma chamada real à NVIDIA, consumo de créditos ou banco histórico foi utilizado.

## Decisão pendente e próxima etapa

A infraestrutura está apta para IDs e recursos que o backend já disponibilize no ambiente compatível. O ambiente geográfico v2 atual não declara nenhum objeto funcional, enquanto água/alimento existentes no backend pertencem a outro cenário lógico. Para exibir/interagir com recursos permanentes do mapa, é necessária decisão conjunta sobre pontos, IDs, quantidades e propriedades; o contrato não oferece essas localizações hoje. **RAP-WORLD-009F não iniciada nem autorizada.**
