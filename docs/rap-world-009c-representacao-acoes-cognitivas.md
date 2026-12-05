# RAP-WORLD-009C — Representação visual das ações cognitivas

**Estado:** implementada e validada tecnicamente em execução mock. A aprovação artística humana permanece pendente. Nenhuma etapa posterior foi iniciada.

## Arquitetura e contratos observados

`SimulationLiveAdapter3D.gd` continua sendo o único consumidor visual do `LiveSocketClient.gd`. Ele aceita os eventos somente após a sessão sincronizar pelo snapshot e depois de validar `environment_id` e convenção espacial. O novo `SimulationActionVisualAdapter3D.gd` traduz os eventos permitidos em diagnósticos e comandos de animação; não abre sockets, não valida nem executa ações cognitivas e não modifica o estado do backend.

Os contratos foram confirmados em `brain/app/cognition/orchestrator.py`, `brain/app/schemas/contracts.py`, `brain/app/live/events.py` e `brain/app/api/routes.py`:

| Evento | Campos realmente usados/observados | Efeito visual |
|---|---|---|
| `decision.accepted` | `action: {id, kind, parameters}`, `cycle_id`, rationale e hipótese opcional | Atualiza diagnóstico; não inicia animação antes de `action.started`. |
| `action.started` | `action_id`, `kind`, `parameters`; a decisão aceita também contém `action.id` | Substitui a representação anterior e seleciona o clipe mapeado. |
| `action.completed` | `action_id`, `kind`, `status`, `result_perception` (nulo ou percepção completa) | Só `succeeded` registra sucesso; `failed`/`rejected` interrompe e retorna a Idle. A percepção resultante atualiza a pose pela conversão espacial existente. |
| `action.rejected` | Em uma via: `action`, `reason`, `error_code`, sem `action_id`; em outra: `action_id`, `kind`, parâmetros e razão | Retorna ao estado visual neutro. Usa `event_id` para rejeições sem ID de ação. |
| `cycle.started` | `cycle_id`, `perception`, ações disponíveis e contexto | Atualiza posição/heading autoritativos; não define por si só uma ação visual. |
| `cycle.completed` | `cycle_id`, `status` | Não infere animação ou resultado ausente. |
| `spatial.updated` | `cycle_id`, `spatial`; pode conter `current_position` | Atualiza pose somente quando a posição estiver presente e o ambiente for compatível. |
| `session.snapshot` | Pose, heading e metadados espaciais quando disponíveis; snapshot de espera pode não ter pose | Redefine o estado visual e não reproduz ações históricas. A sincronização exige uma pose e identidade espacial válidas. |

O protocolo continua WebSocket v1. A sequência, sessão, versão do envelope, duplicatas, eventos antigos e lacunas permanecem sob `LiveSocketClient.gd`; a convenção espacial v1/v2 continua centralizada no conversor 009B. Nenhum contrato Python ou protocolo foi alterado.

## Mapeamento das ações

| Ação | Clipe/representação | Resultado e limite |
|---|---|---|
| `wait` | `Idle`, em loop | Mantém pose e heading autoritativos; não converte ticks em segundos e não aplica efeitos locais. |
| `observe` | `Idle_2`, em loop | Usa o heading recebido pela simulação. Não calcula percepção nem cria objetos. |
| `approach` | `Walk` enquanto posições autoritativas estão sendo interpoladas; `Gallop` se a velocidade visual medida exceder o limiar do controlador | Não calcula caminho nem destino. Os intervalos entre poses são interpolação visual em linha reta e não são apresentados como a rota lógica. Ao alcançar a última pose, volta a Idle. |
| `inspect` | `Idle_2_HeadLow`, pontual | Não cria descoberta, altera objeto ou inventa referência espacial. Se o clipe terminar antes do resultado lógico, Idle é retomado e o diagnóstico continua aguardando o backend. |
| `eat` | `Eating`, em loop enquanto a ação está em execução | A animação termina visualmente com o resultado autoritativo; nenhum alimento é criado/consumido e nenhuma necessidade é alterada. O objeto-alvo ainda não tem sincronização visual nesta etapa. |
| `drink` | `Idle`, provisório | Não existe clipe dedicado; não reutiliza `Eating` e não torna rio/lago consumíveis. |
| `rest` | `Idle`, provisório, diagnosticamente distinto de `wait` | Não existe clipe de repouso deitado/sono; não aplica recuperação biológica. |

As animações originais continuam sendo as 12 registradas na RAP-WORLD-007B. O teste da cena confirma os clipes usados no mapeamento e a implementação expõe `get_available_animations()`; não houve modificação do GLB, esqueleto ou duração dos clipes.

## Interrupção e reconciliação

- Uma nova `action.started` substitui a animação ativa; não existe fila de ações.
- `decision.accepted` é somente diagnóstico. A conclusão de uma animação não é sucesso lógico.
- Rejeição ou resultado `failed`/`rejected` retorna a Idle sem ataque, dano ou reação inventada.
- Status ausente/desconhecido, ação desconhecida ou payload incompleto não inicia animação.
- O adaptador deduplica por ação/etapa/resultado; quando o backend não envia `action_id`, usa `event_id`. O conjunto é limitado a 256 entradas. Na conexão real, o cliente WebSocket também filtra sequências repetidas/antigas.
- A desconexão congela a raposa na posição visual interpolada atual, interrompe a ação visual e desmarca sincronização. Eventos incrementais são recusados até snapshot novo.
- Snapshot compatível substitui a pose, redefine a ação para desconhecida/Idle e limpa a deduplicação; nenhuma ação antiga é reproduzida.
- Divergência do sampler local permanece diagnóstico. A pose autoritativa não é vetada nem redirecionada.

O controlador de movimento fornece somente a interpolação visual entre posições recebidas e o cálculo da velocidade visual usada para a seleção Walk/Gallop. O alvo cognitivo não é derivado dos parâmetros `object_id`. Em modo integrado, o painel agora exibe “sem coordenada-alvo autoritativa” em vez do `(0,0)` local padrão; a posição lógica recebida e a interpolada continuam em campos separados.

## Alterações e preservação

Arquivos de runtime alterados:

- `godot/scripts/SimulationActionVisualAdapter3D.gd` — novo tradutor de eventos/diagnósticos.
- `godot/scripts/SimulationLiveAdapter3D.gd` — encaminhamento após validação, snapshot e desconexão.
- `godot/scripts/FoxAnimationController3D.gd` — API para clipe visual pontual/loop, lista de animações e notificação ao concluir.
- `godot/scripts/FoxMovementController3D.gd` — animação de ação autorizada, locomoção observada e congelamento durante desconexão.
- `godot/scripts/SimulationWorld3D.gd` — dispatcher visual e diagnóstico de ação/alvo.
- `godot/tests/validate_rap_world_009c_actions.gd` e `godot/tests/capture_rap_world_009c_mock.gd` — testes e captura mock.

O backup específico foi criado em `backups/RAP-WORLD-009C-pre-change/`, cobrindo os quatro scripts de runtime existentes que seriam editados. `SHA256SUMS.txt` registra os hashes anteriores às alterações. Os arquivos modificados por 009B, os documentos, manifestos e testes não foram limpos/revertidos; o working tree inicial foi registrado antes da edição.

Não foram alterados código Python, bancos, schemas, protocolo, manifestos, replay E-003, cenas ambientais, MultiMesh, vegetação, terreno/água, modelos da raposa ou recursos de animação. A composição não foi regenerada. As regressões 007E/008 confirmaram novamente uma raposa, 10.009 instâncias e 112 lotes MultiMesh.

## Validação executada

Baseline medida antes das alterações: suíte Python **301 passed, 1819 warnings**; validadores Godot 007E, 008 e 009B passaram.

Após a implementação:

- `godot/tests/validate_rap_world_009c_actions.gd` — **PASS**: sete ações, rejeição sem ID, eventos duplicados, falha, ação consecutiva, animação de cena, desconexão durante movimento, congelamento e snapshot de reconexão.
- Validadores Godot 009B, 008 e 007E — **PASS**. O de 008 confirmou `cameras=8`, `interfaces=3`, `fox=1`, `batches=112`, `instances=10009`.
- Suíte Python completa com as proteções de rede existentes — **301 passed, 1819 warnings**; `compileall` — **PASS**; `pip check` — **No broken requirements found**.
- Inicialização Godot 4.4 headless — **PASS**.
- Execução gráfica mock — **PASS**, Godot 4.4 stable, Compatibility/OpenGL 3.3, AMD Radeon RX 580 2048SP, viewport 1280×720. As capturas geradas estão em `godot/screenshots/rap-world-009c-*.png`: `observe`, `approach`, `inspect`, `eat`, `rejected-neutral`, `drink-provisorio`, `rest-provisorio` e `reconnect-snapshot`.
- O log da captura gráfica não exibiu os avisos de recursos/texturas GL vistos no processo da captura RAP-WORLD-009B. Isso não prova correção da origem histórica, apenas ausência desses avisos nesta execução.
- `git diff --check` — **PASS**, sem erros de whitespace. Git mostrou apenas avisos de normalização LF/CRLF em arquivos já modificados no working tree.

O teste completo não inicia backend nem provedor; a integração de eventos foi injetada localmente em modo mock. Não houve chamadas à NVIDIA, consumo de créditos, banco histórico ou serviço externo. Não foi executado benchmark de FPS nesta etapa.

## Revisão independente

O subagente testador revisou os diffs e apontou problemas de neutralização e deduplicação; ambos foram corrigidos. Na revisão final, classificou os achados como resolvidos e aprovou com ressalvas. Não executou Godot por não encontrar o executável no PATH; a validação runtime foi executada separadamente no Godot 4.4 local, inclusive com a integração de rejeição pré-execução e asserção do painel. A inspeção visual é evidência técnica; aprovação artística humana permanece pendente.

## Limitações

- A posição-alvo do objeto não é fornecida ao viewer por um contrato espacial de ação; aproximação é uma linha de interpolação de poses confirmadas e não um caminho real.
- A cena ainda não relaciona entidades lógicas a alimentos/água visual; `eat` não representa o recurso-alvo e `drink`/`rest` são provisórios.
- As capturas são mock e não comprovam uma sessão cognitiva live nem comportamento em produção. Não há benchmark de desempenho nesta etapa.
- A vegetação pode ocultar parte da raposa em certos ângulos; não foi removida, redimensionada ou tornada transparente.
- As imagens não foram aprovadas artisticamente pelo responsável pelo projeto.

**Próxima etapa:** nenhuma iniciada. RAP-WORLD-009D permanece sem autorização.
