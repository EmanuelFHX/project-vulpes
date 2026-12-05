# RAP-WORLD-009A — Auditoria de integração cognitiva e mundo 3D

**Estado:** auditoria documental e de código concluída; integração não implementada.
**Escopo:** inspeção de leitura do backend, protocolo existente, scripts/cenas Godot e documentos de referência. Nenhum experimento cognitivo foi iniciado.

## 1. Fontes e critério de evidência

Foram consultados `docs/knowledge/INDEX.md`, `ARCHITECTURE.md`, `COGNITION.md`, `EXPERIMENTS.md`, `WORLD_3D.md`, `PROJECT_STATE.md`, `ROADMAP.md`, `SECURITY.md`, `VALIDATION.md`, `KNOWN_ISSUES.md`; os relatórios RAP-WORLD-007A–007E, RAP-WORLD-008, RAP-013 e `rap-007b1-live-websocket.md`; além das implementações referidas nas seções abaixo.

O código atual é evidência de implementação. Relatórios 007/008 e os experimentos E-001–E-006 descrevem resultados históricos e não são prova de que a cena definitiva já esteja integrada. RAP-013 documenta um fluxo real de manifesto/exportação, mas declara a simulação espacial do backend como 2D. Propostas das próximas etapas neste documento são recomendações, não contratos ou autorizações para executá-las.

No início, `git status --short --branch` mostrou `main...origin/main`, sem alterações locais. A auditoria não modificou código, protocolo, bancos, manifesto ou cenas. Foram lidos os arquivos de código e os documentos; não foram executados testes nem iniciados serviços.

## 2. Estado atual do backend

### Entrada, execução e persistência

- A aplicação de serviço entra por `brain/app/main.py` (FastAPI/lifespan) e registra `brain/app/api/routes.py`. O lifespan cria `LiveEventHub`, `ExperimentController` e o serviço de demonstração live; a demonstração usa armazenamento SQLite isolado próprio. O WebSocket não inicia ciclos.
- `POST /cognition/cycle` solicita um ciclo ao controlador backend; a chamada não recebe uma ação arbitrária do cliente para executar. Há também execução limitada e rotas de sessão/experimento. Regras de autorização/provider e persistência pertencem ao backend; não são parte do viewer Godot.
- A simulação autoritativa em `brain/app/simulation/world.py` possui `SimulationWorld.execute(...)`, que valida contrato, ações permitidas, incapacitação/pré-condições, aplica o resultado, atualiza tick/posição/biologia/eventos e retorna uma percepção nova. O Godot não deve repetir essa execução.
- Os modelos de domínio incluem `CycleRecord`, sessão/execução experimental, `PerceptibleWorldState`, `ActionExecutionResult`, eventos de ambiente e dados de memória/biologia. Nem todos esses dados devem ser mostrados: a interface só pode representar os campos públicos que o protocolo fornece e que sejam necessários.

### Posição, tempo e identificadores

- `WorldPosition` é um plano em metros: `x` positivo a leste e `y` positivo ao norte. `PerceptibleWorldState` transporta `tick`, `environment_id`, posição e heading da raposa, objetos visíveis, biologia e recursos.
- `SimulationWorld` usa o id lógico da raposa (`FOX_ID`, hoje `fox-01`) e referências a objetos por `object_id`; ids de ciclo/ação/evento/sessão têm contratos distintos. Um adapter não deve substituir esses ids por nomes de nós Godot como identidade lógica.
- O tempo cognitivo é discreto (`tick`, avanço conforme ação/ciclos); timestamps de eventos são UTC. Não foi encontrado no contrato live uma autoridade de hora do dia visual equivalente ao `day_fraction` do Godot. O relógio atmosférico 0–1 é somente visual.
- Persistência da memória/experimentos é do backend. A posição visual interpolada, animação, câmera e hora estética não devem ser gravadas como estado lógico.

### Ações implementadas no mundo

`SUPPORTED_ACTIONS` e `ActionRequest` listam sete ações; a disponibilidade real também depende de `allowed_actions`, percepção, recursos, biologia e regras ambientais:

| Ação | Parâmetros/validação observados | Efeito autoritativo | Representação possível no Godot |
|---|---|---|---|
| `wait` | `ticks` 1–100, padrão 1 | Avança ticks e registra evento; efeitos biológicos são aplicados quando habilitados. | Idle; não avançar relógio visual automaticamente sem dado temporal do backend. |
| `observe` | Alvo opcional | Exige visibilidade quando há alvo; avança um tick e produz percepção/evento. | Pose de observação é cosmética; não executar percepção nem afirmar sucesso no cliente. |
| `inspect` | Alvo obrigatório | Alvo deve existir/estar visível e dentro do alcance; avança estágio de inspeção e pode gerar descobertas. | `Idle_2_HeadLow` pode ilustrar ação já aceita; animação não revela propriedades. |
| `approach` | Exatamente um de alvo, posição; posição remota tem restrições de visibilidade/memória/alcance | Valida bounds e caminho; atualiza posição lógica e heading quando concluída. Para objeto, destino é calculado até distância de parada; há limite por passo de navegação. | Walk/Gallop e interpolação para a pose confirmada, sem calcular destino, rota ou sucesso localmente. |
| `drink` | Objeto-alvo | Objeto visível, ação permitida, tipo água, alcance e quantidade > 0; consome recurso e pode mudar biologia. | Animação visual opcional somente após resultado aceito; nenhum clipe é contrato semântico. |
| `eat` | Objeto-alvo | Mesmas validações de alcance/visibilidade e disponibilidade, com tipo alimento; consome quantidade. | Animação `Eating` após confirmação, sem aplicar consumo no Godot. |
| `rest` | `ticks` 1–100, padrão 1 | Requer biologia ativa e agente apto; avança ticks, evento e efeitos biológicos. | Idle de repouso como representação; sem decidir recuperação. |

Estados possíveis de resultado incluem `succeeded`, `failed` e `rejected`, com códigos de erro tipados (incluindo alvo ausente/não visível, alcance, bloqueio e limites). O receptor deve distinguir rejeição/falha de conclusão visual; fim de clipe não significa conclusão da ação cognitiva.

`wait`, `observe`, `approach` e `inspect` coincidem em nome com estados de demonstração 007E, mas as funções de demonstração não formam um adaptador cognitivo nem carregam parâmetros/resultados do backend.

## 3. WebSocket existente

### Contratos observados

- A rota por sessão é `ws://127.0.0.1:8000/ws/sessions/{session_id}` por padrão; porta vem da configuração do serviço. A rota verifica loopback e formato do id de sessão. Há também `/ws`, canal mínimo de conectividade/ping-pong, que é distinto e não entrega estado cognitivo.
- Envelope versão 1: `schema_version`, `session_id`, `event_id`, `sequence`, `event_type`, `timestamp`, `payload`. `LiveEventHub` aloca sequência crescente por sessão no processo e publica eventos após a execução; fila por assinante é em memória e limitada a 256.
- Na conexão por sessão, o servidor captura e envia `session.snapshot` antes dos eventos posteriores. Snapshot contém status, agente/posição/heading, objetos, objetivos/biologia/recursos e último ciclo/última sequência disponíveis, variando conforme sessão/serviço. Uma sessão ausente/inativa recebe snapshot `waiting` e o socket fecha.
- Exemplos de tipos emitidos pelo orquestrador e serviços: `operation.started/completed`, `cycle.started/completed`, `spatial.observed/updated`, `decision.accepted`, `action.started/completed/rejected`, `environment.*`, `discovery.recorded`, `goal.transitioned`, `motivation.assessed`, `behavior.trait.changed`, `learning.*`. Payload é específico por tipo; não há um esquema único de pose para cada evento. Os fatos publicados não substituem snapshot autoritativo.
- Transporte é unidirecional: qualquer mensagem recebida do cliente causa fechamento; não há comando de ação, confirmação, ou solicitação de ciclo por esse socket. Em overflow a fila é descartada e conexão encerrada para recuperação por novo snapshot. A sequência/hub é volátil entre reinicializações; não é log durável nem replay garantido.

### Reutilização e limites

`godot/scripts/LiveSocketClient.gd` já valida campos obrigatórios, versão e sessão, ignora sequência duplicada/antiga, detecta lacuna e reconecta para novo snapshot. Usa `WebSocketPeer`, endereço local e repetição a cada 2 segundos. É a melhor base para transporte no lado Godot.

`World3DLiveViewer.gd` é um viewer legado conectado a cenas/terreno anteriores: interpreta snapshot/eventos e converte `position.x/y` em mundo Godot `x/z`, amostrando altura por raycast. Ele não chama `SimulationWorld3D` e não usa as APIs do controlador definitivo; atualizar a cena definitiva com esse script não é integração pronta. A rota é somente leitura, apesar de existir API HTTP separada para executar demonstração mock explicitamente.

Eventos publicados durante um ciclo podem incluir fatos intermediários. Para exibir estado, o adapter deve tratar o snapshot e estado final confirmado como fonte de reconciliação; eventos são sinais para a apresentação, nunca autorização para inferir consequências ausentes. Na reconexão, descartar a continuidade visual especulativa e reconciliar com o snapshot recebido.

## 4. Estado real do Godot e contratos visuais

`godot/scenes/SimulationWorld3D.tscn` instancia uma única `FoxWorldMovementPreview3D.tscn` sob `IntegratedPreview` e instala `SimulationWorld3D.gd` e `SimulationCameraController3D.gd`. A cena de preview integra o mundo otimizado, terreno, atmosfera, raposa/controladores e spawn. O relatório 007E registra validação de 10.009 instâncias e 112 lotes; isso é uma validação histórica reportada, não uma nova contagem feita nesta auditoria.

APIs públicas encontradas em `SimulationWorld3D.gd`/controladores:

| Operação | API atual | Observação de compatibilidade |
|---|---|---|
| Prontidão da cena | sinal `simulation_ready` | Emitido no `_ready()` do mundo depois de construir painel e resolver nós. Adapter filho pode conectar antes do `_ready` do pai; assinante externo precisa conectar antes da emissão ou consultar prontidão após conexão. |
| Posição/estado visual | `set_authorized_position`, `get_visual_state`, sinal `visual_state_changed` | `set_authorized_position` delega a `set_position_immediate`, que verifica terreno caminhável local. Não é uma aplicação incondicional de pose autoritativa. |
| Destino/velocidade/orientação | `set_target`, `set_visual_speed`, `set_orientation`, `stop_movement` | `set_target` delega para linha reta local e rejeita segmento que o sampler Godot marque como não caminhável; não representa caminho do backend. |
| Ações de apresentação | `request_action(wait/observe/inspect/approach, ...)` | `approach` pode alterar movimento visual após chamada explícita. A implementação aceita quatro nomes; ações de demonstração não executam contrato Python. |
| Demonstração | `set_demo_enabled(false)`, `reset_visual()` | A demonstração/rotas fixas deve estar explicitamente desativada na integração. `reset_visual()` chama `_demo_spawn()` e, portanto, não deve ser tratado como reconciliação de snapshot. Confirmar os efeitos de `FoxWorldMovementPreview3D.set_demo_enabled` no 009B. |
| Atmosfera | `set_day_fraction(0..1)` | Cessa prévia atmosférica local e define horário visual; backend atual não fornece equivalente no envelope live confirmado. |
| Câmeras | `set_camera_mode`, distância/altura, `get_visual_state` | Câmera lê o pivô visual; não deve ser usada como percepção cognitiva. |
| Animação | `FoxAnimationController3D` expõe solicitação/estado e controla `AnimationTree` | Clipes e sinais são visuais; 12 clipes importados conforme auditoria 007A/007B. A conclusão do clipe não é resultado do backend. |

Os estados `wait`, `observe`, `approach`, `inspect` já têm mapeamento visual. `drink`, `eat`, `rest` não foram observados como ações semânticas nessa interface de execução definitiva. Não adicionar semântica aqui.

## 5. Compatibilidade geográfica

O contrato existente de manifesto `World3DManifest` exige `coordinate_system="godot_xz_to_python_xy_v1"`. `Point3` usa x/y/z Godot; `python_position()` transforma `x,z` em posição Python `x,y` e descarta elevação. `create_world_from_3d_manifest()` obtém terreno no ponto de spawn, valida elevação/caminhabilidade, cria bounds Python de x/z e configura a simulação com o mesmo `environment_id`. Unidades do contrato são metros.

Esse é um mapeamento consistente de eixos e unidade quando o manifesto exportado corresponde à cena. O heading Python é bearing em graus (`bearing_from`/`relative_bearing`); yaw Godot é radianos e o sinal/origem exigem conversão explícita e teste com eixos cardeais antes de integrar.

O manifesto é exportado pela ferramenta de autoria `World3DAuthoring.gd`, não pela cena de execução otimizada automaticamente. RAP-013 registra que só objetos `simulation_enabled` são objetos lógicos; elementos decorativos são omitidos. A vegetação de milhares de instâncias não deve virar entidades apenas por estar desenhada.

Na árvore de arquivos inspecionada, `brain/app/experiments/world3d_demo.py` aponta por padrão para `godot/data/world3d_demo.json`, mas esse JSON não foi encontrado no workspace (`rg --files brain godot`). Portanto não foi possível comprovar que exista um manifesto produzido, atualizado, com o `environment_id` e os limites da cena 250×250 atualmente usada por `SimulationWorld3D`. O relatório RAP-013 descreve um cenário demo; isso não comprova igualdade com o bake geográfico atual. Nenhum arquivo foi gerado ou alterado para preencher a lacuna.

Há ainda duas políticas de caminhada diferentes: Python usa grade/máscara/regiões, altura, degrau/declive, obstáculos explícitos e raio da raposa; `FoxMovementController3D` amostra o sampler visual e valida segmentos em linha reta. Isso não as torna intercambiáveis. Na integração, o backend continua decidindo caminho/posição lógica; discrepâncias de sampler devem ser reportadas, não convertidas em rejeição local do estado autoritativo.

## 6. Matriz de compatibilidade

| Componente backend | Contrato atual | Equivalente Godot | Compatibilidade | Adaptação necessária / risco | Dependência / etapa |
|---|---|---|---|---|---|
| Snapshot de sessão | Envelope v1 `session.snapshot`, posição/heading e estado público | `LiveSocketClient`; `SimulationWorld3D` | Compatível com adaptação | Conectar o cliente à cena nova e mapear schema/payload; não usar viewer legado como integração pronta. | 009B; reconexão testada com snapshot |
| Incrementos live | Envelope v1, eventos por sessão e sequência | `LiveSocketClient.event_received` | Compatível | Normalizar tipos/eventos em poses autorizadas; payloads são heterogêneos e stream não durável. | 009B; reconciliação snapshot |
| Posição | Python XY, metros, +X leste/+Y norte | Godot XZ, Y vertical | Compatível com adaptação | Converter (x, y)→(x, altura, z); confirmar origem/escala/env id e yaw. | 009B; manifesto alinhado |
| Caminhabilidade | grade, regiões, elevação, obstáculos e validação backend | `is_walkable_at` + linha reta no controller | Compatível com adaptação | Controller pode rejeitar ou divergir de backend; criar caminho de aplicação visual autoritativa sem autorizar ações. | 009B/009F; revisão conjunta mundo/cognição |
| Ações e resultados | sete ações, pré-condições/resultados no Python | quatro solicitações cosméticas de demo e AnimationTree | Compatível com adaptação | Traduzir apenas ações/resultados confirmados; clipe não confirma sucesso. | 009C; aprovação da frente cognitiva para semântica |
| Identidade | `fox-01`, object IDs, session/event/action/cycle ids | nó único da raposa | Compatível com adaptação | Manter ids de domínio e mapear separadamente a instância visual. | 009B |
| Tempo | tick discreto e timestamps UTC | `day_fraction` e preview local | Compatível com adaptação | Sem campo de hora visual autoritativa identificado; manter preview manual ou definir origem após decisão conjunta. | 009D |
| Recursos/interativos | objetos funcionais selecionados do manifesto; quantidade/tipo e regras | estruturas e decoração visuais | Compatível com adaptação | Mapear só ids funcionais; 10.009 itens visuais não são entidades. Manifesto atual não verificado. | 009E; aprovação conjunta de dados/ambiente |
| Câmera/percepção | percepção determinada no backend | oito câmeras de observação | Compatível | Câmeras não são sensor cognitivo; não enviar pose de câmera como observação. | Já disponível; preservar separação |
| Demo local | API visual com modo demo | `demo_enabled` configurável | Compatível com adaptação | Forçar `false` no modo integrado; impedir spawn/rotas de demo de sobrescrever snapshot. | 009B |
| Persistência | banco/memória controlados pelo backend | sem persistência lógica no viewer | Compatível | Não gravar posição interpolada, animação ou relógio visual no estado backend. | Todas as etapas |

Nenhuma incompatibilidade exige mudança imediata no backend ou protocolo para começar um viewer read-only; a integração ainda requer adaptação no lado Godot e decisão de contrato sobre quais estados pós-ação serão expostos como poses.

## 7. Arquitetura proposta e autoridade

```mermaid
flowchart LR
    B[Backend: ciclo, mundo, validação, estado e persistência] -->|snapshot + eventos v1, somente leitura| W[WebSocket por sessão]
    W --> A[Adaptador Godot: valida envelope, sessão, sequência e reconcilia]
    A -->|pose/ação já autorizada| S[SimulationWorld3D: API visual]
    S --> M[Movimento visual + AnimationTree]
    S --> C[Câmera e interface de observação]
    S --> T[Atmosfera visual, apenas se houver dado temporal acordado]
```

O backend escolhe/valida ações, determina posição lógica, consequências, ids e tick. O WebSocket existente apenas publica fatos. Adaptador faz validação de transporte, associação de sessão e tradução de dados; não escolhe ação nem corrige estado. Godot interpola e anima representação, sem transformar o resultado visual em estado lógico. Câmera não é sensor do agente. Modo demo permanece `false` na integração. A animação ou o término de interpolação não confirma ação.

Para `approach`, preferir snapshots ou eventos com posição autoritativa resultante. Se o backend só publica início/fim de ação ou um evento sem pose, não inventar caminho intermediário; manter a última pose e reconciliar quando o estado final chegar. Entre poses confirmadas, a interpolação visual é local e descartável. Em desconexão, pausar deslocamento cosmético; ao reconectar, aceitar snapshot e alinhar a representação sem alterar estado Python.

## 8. Riscos e dependências identificados

1. **Manifesto ausente no workspace:** não há evidência do alinhamento efetivo entre manifesto funcional e mundo/bake atual; necessário exportar e revisar por fluxo autorizado antes do experimento, fora desta auditoria.
2. **Validação visual duplicada:** `set_authorized_position`/`set_target` podem rejeitar estados aceitos pelo backend. A futura camada visual precisa separar recepção de pose autoritativa da validação de destinos de demonstração, preservando o sampler para preview.
3. **Demo ao iniciar:** `SimulationWorld3D.demo_enabled` tem padrão `true`; inicialização integrada deve desativá-la antes de qualquer percurso/rotina de demonstração e garantir que `_demo_spawn()` não reposicione após snapshot.
4. **Prontidão/sinal:** `simulation_ready` é emitido durante `_ready`; assinatura tardia perde o sinal. O adaptador deve estar na árvore antes do sinal ou verificar explicitamente a prontidão.
5. **Evento vs estado:** payloads heterogêneos e fila volátil não são log de auditoria/replay. Lacuna, overflow ou reinício exige snapshot novo.
6. **Heading:** converter bearing em graus para yaw requer calibração de norte/leste e convenção de sinal com testes de quatro direções.
7. **Ambiente:** `environment_id`, bounds, origem, altura, máscara e objetos do manifesto devem coincidir com a geografia executada. Caso contrário, nenhuma equivalência espacial pode ser presumida.
8. **Exposição de dados:** snapshot/eventos carregam campos de sessão, objetivos, motivação, biologia e aprendizagem em certos fluxos; HUD deve aplicar allowlist explícita e não expor estado interno/oculto.
9. **Serviço live:** endereço loopback e sessão ativa; viewer integrado precisa receber um `session_id` criado por fluxo existente. A conexão não deve criar sessão nem iniciar ciclos implicitamente.

## 9. Plano recomendado para etapas seguintes

| Etapa | Escopo proposto | Critério de saída |
|---|---|---|
| RAP-WORLD-009B | Adaptador Godot usando `LiveSocketClient` e WS v1 existente; iniciar em sessão mock, demo visual desligada, snapshot/reconexão e posição/heading. | Testes de envelope e sequência; reconexão por snapshot; uma raposa visual; nenhuma mensagem de ação enviada ao socket; manifesto/environment id conferidos. |
| RAP-WORLD-009C | Mapear ações e resultados confirmados para clipes/locomoção; incluir rejeição/falha e semântica dos sete tipos. | Cada ação representada sem o cliente inferir sucesso/efeito; testes de estados e interrupção com mock. |
| RAP-WORLD-009D | Definir se há fonte backend existente para hora visual; sincronizar apenas dado acordado, mantendo tick lógico separado. | Campo/origem temporal formalmente confirmados ou decisão documentada de manter iluminação manual. |
| RAP-WORLD-009E | Confrontar IDs de objetos funcionais do manifesto com payloads públicos e representar interações existentes. | Allowlist de entidades; nenhum objeto decorativo promovido a recurso lógico; quantidade/estado vêm do backend. |
| RAP-WORLD-009F | Experimento integrado ponta a ponta limitado e previamente autorizado, primeiro com mock. | Evidência de início, ação validada no backend, evento/snapshot, representação, reconexão e ausência de divergência persistente. Nenhum provider real presumido. |

**Aprovação conjunta necessária:** alterações a payloads/eventos, exposição de posição/heading pós-ação, cadência de snapshots e significado temporal precisam de confirmação da frente cognitiva/backend. Esta auditoria não propõe mudar o protocolo v1: primeiro verificar se o snapshot/eventos existentes bastam. Qualquer ajuste da semântica das ações, objeto lógico ou navegação requer revisão da frente cognitiva e do contrato RAP-013.

## 10. Critérios mínimos para o primeiro experimento integrado

- Usar sessão mock isolada e explicitamente iniciada; sem provider real e sem dados persistentes de produção.
- Confirmar que manifesto real está presente, é válido e corresponde a `environment_id`, bounds/origem e terreno da cena executada.
- Desativar rotas/demonstração visual antes da conexão e conectar o listener antes de `simulation_ready`.
- Receber snapshot v1, validar sessão/seq, aplicar pose convertida e comparar com estado Python; fazer uma reconexão controlada e reconciliar novo snapshot.
- Solicitar ação apenas pelo mecanismo backend existente; Godot não envia ação pela WebSocket read-only.
- Confirmar resultados/rejeições no backend e só então reproduzir clipe/movimento cosmético; verificar que posição lógica continua inalterada pelo viewer.
- Registrar logs sem credenciais, ids de sessão completos ou campos privados desnecessários; inspecionar que a conexão não inicia ciclo por si só.

## 11. Limites desta auditoria

Não foi executado teste Python/Godot, iniciado servidor, criado sessão, exportado manifesto, validado visualmente o runtime nem inspecionado conteúdo de banco. A correspondência geográfica com o mundo 250×250 permanece indeterminada pela ausência do JSON de manifesto esperado no workspace. A arquitetura acima é recomendação para implementação; RAP-WORLD-009B não foi iniciada.
