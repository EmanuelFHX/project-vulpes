# Project Vulpes — Base de conhecimento

Atualização 2026-12-07 — controles de observação: mouse só captura durante RMB sobre o cenário; aceleração opcional do repouso vai até 10× e retorna à escala selecionada; controles de ritmo autenticados são enfileirados e a UI mostra duração/meta fisiológica sem inventar baseline legada. Suíte: 550 testes; revisão independente aprovada com ressalvas. A 8ª existência foi consultada somente leitura; o plano de repouso e o ledger foram preservados. Clique gráfico manual permanece pendente por falta de controle desktop nesta sessão. [Relatório](../project-vulpes-v1-observation-controls-2026-12-07.md). Zero NVIDIA; V1.0 parcial.

Atualização 2026-12-07 — repouso contínuo agora é commitado em intervalos persistentes de até 60 s virtuais, com relógio/fisiologia/checkpoint atômicos, retomada após reinício sem inferência extra e sem avanço offline. Godot gráfico mostrou pose head-low e mudança gradual de luz 18:59→19:01; 547 testes passaram; revisão independente aprovada com ressalvas. Sono ainda pendente. [Relatório e evidências](../project-vulpes-v1-natural-time-2026-12-07.md); banco real intacto e zero NVIDIA.

Registro temporal inicial, superado quanto à granularidade do repouso: operação 7, escalas 0,5×–10×, contrapressão por duração; detalhes retrospectivos e captura inicial em [relatório](../project-vulpes-v1-natural-time-2026-12-07.md). Banco real somente leitura, zero NVIDIA.

Atualização 2026-12-07 — timeout NVIDIA: operação real 6 teve duas esperas de ~60 s sem telemetria suficiente para atribuir fase; terceira foi interrompida. Timeout por chamada configurável e incluído na autorização, prazo global preservado e operações reais encerram no primeiro erro do provider para impedir nova inferência automática. Detalhes e limitações em [diagnóstico](../project-vulpes-v1-provider-timeout-2026-12-07.md) e [estado](PROJECT_STATE.md). Sem tráfego NVIDIA.

Atualização 2026-12-07 — observação ao vivo: contrapressão autenticada baseada em reports de fila do Godot, reserva de slots entre heartbeats, modo acelerado opcional e status explícito de espera; modo live é padrão. API/WebSocket e sessão gráfica offline curta passaram; suíte final e revisão estão no relatório [contrapressão](../project-vulpes-v1-live-observation-2026-12-07.md). Zero chamadas NVIDIA; V1.0 permanece parcial.

Atualização 2026-12-07 — reprodução visual natural: evento `action.completed` agora carrega os segmentos de movimento executados; Godot enfileira e percorre a rota, com reconciliação somente em snapshot/recuperação ou sobrecarga. Runtime gráfico offline observado por capturas sequenciais. Diagnóstico da operação 5: uma direção de exploração fora das opções autorizadas e encerramento por saldo insuficiente de tempo simulado (próximo descanso excederia 18 s). Banco V3 preservado. Ver [relatório](../project-vulpes-v1-natural-movement-2026-12-07.md), [estado](PROJECT_STATE.md), [roadmap](ROADMAP.md) e [checklist](../project-vulpes-v1-implementation-checklist.md).

Atualização 2026-12-06 — exploração cognitiva: as cinco observações sem entidades visíveis são explicadas pela distância (>8 m) e não indicam falha do sensor. Contrato estratégico compacto e exploração multi-ação foram validados offline; banco V3 preservado em leitura. Ver [relatório](../project-vulpes-v1-cognitive-reliability-2026-12-06.md), [estado](PROJECT_STATE.md) e [checklist V1.0](../project-vulpes-v1-implementation-checklist.md).

Atualização 2026-12-06: auditoria da quarta operação real confirmou 6 observações concluídas em 4 inferências (2 planos de três etapas) e duas rejeições cujo motivo específico não foi persistido. Correções offline melhoram códigos de diagnóstico futuros, intenção do plano, contexto perceptivo de observações e status operacional. Banco V3/ledgers sem alteração; zero chamadas reais. Consulte [relatório](../project-vulpes-v1-cognitive-reliability-2026-12-06.md), [estado](PROJECT_STATE.md) e [checklist V1.0](../project-vulpes-v1-implementation-checklist.md).

Atualização 2026-12-06: diagnóstico da terceira operação real identificou mismatch entre o formato plano das etapas de estratégia emitidas e o schema aninhado. Correção compatível com validação estrita, status do Observatório e regressões mock; banco/ledgers preservados e zero chamadas NVIDIA. Ver [confiabilidade cognitiva](../project-vulpes-v1-cognitive-reliability-2026-12-06.md), [estado](PROJECT_STATE.md) e [checklist V1.0](../project-vulpes-v1-implementation-checklist.md). A operação antiga continua encerrada; outra exige autorização pessoal.

Atualização 2026-12-04: evolução cognitiva integrada e validada offline. 507 testes passaram; ledger de tokens, contexto conciso, planos multi-ação e fisiologia V3 corrigidos. Nenhuma chamada NVIDIA ou alteração da existência real. Ver [relatório](../project-vulpes-v1-cognitive-evolution-2026-12-04.md), [estado](PROJECT_STATE.md) e [checklist](../project-vulpes-v1-implementation-checklist.md).

Atualização de UI Polish em 2026-12-03: Theme nativo escuro/verde e fluxo cognitivo compacto implementados. Sessão offline integrada observada por 18 ciclos. Testes Godot do painel/adapter e cena headless passaram. Evento atrasado versus snapshot e viewport estreita receberam correções/testes; revisão estática aprovou com ressalva (fallback por `cycle_id`, testes não executados pelo revisor). Capturas finais e interação por mouse não foram arquivadas/testadas devido a entrada manual detectada. V1.0 parcial; zero chamadas NVIDIA. Detalhes no [relatório nativo](../project-vulpes-v1-native-observatory.md) e [checklist](../project-vulpes-v1-implementation-checklist.md).

Atualização 2026-12-03: Observatório nativo Godot integrado; smoke gráfico offline executou 8 ações + 3 após retomada. Cinco abas inspecionadas, 502 testes Python passaram, revisão estática aprovada com ressalva. Clique de mouse, múltiplas resoluções e PNGs arquivadas permanecem pendentes; V1.0 parcial. Ver [relatório do Observatório nativo](../project-vulpes-v1-native-observatory.md) e [checklist](../project-vulpes-v1-implementation-checklist.md). Zero chamadas NVIDIA.

Continuação V1.0 em 2026-12-03: contrato de existência contínua com recuperação após colapso e Cognitive Observatory funcional conectado ao runtime local. **496 testes** e Godot headless aprovados; smoke gráfico funcional sem captura confiável do viewport. Revisão independente estática confirmou correções, sem executar testes. Ver [relatório](../project-vulpes-v1-continuous-observatory.md), [checklist](../project-vulpes-v1-implementation-checklist.md) e decisão [DEC-020](DECISIONS.md). Estado permanece parcial; zero chamadas NVIDIA.

Atualização 2026-12-03: a segunda operação real supervisionada terminou `limit_reached` após nove chamadas porque a reserva conservadora ocupou 117.431/120.000 tokens; seis ações foram executadas, duas respostas foram JSON inválido e uma ação foi rejeitada por alvo indisponível. A recusa pré-transporte foi exibida incorretamente como falha do provider e reutilizou metadados antigos; correção offline feita, suíte: **480 passed**. A sessão foi preservada; outra operação exige novo escopo e autorização. Leia o [diagnóstico da segunda operação](../project-vulpes-v1-second-real-operation-diagnosis.md).

Atualização 2026-12-02: a primeira existência com NIM terminou `failed` após cinco respostas inválidas/rejeitadas. O banco/sessão permanecem preservados; correções foram validadas com transporte mock, **479 testes aprovados**, sem nova chamada real. A causa das respostas 1–2 não foi persistida; 3–5 tinham `observe` com parâmetro mal aninhado. Consulte o [diagnóstico](../project-vulpes-v1-first-real-operation-diagnosis.md) e a [operação supervisionada](../project-vulpes-v1-real-provider.md). A operação antiga não pode ser retomada; uma nova requer autorização pessoal específica.

Checklist persistente da implementação consolidada V1.0: [project-vulpes-v1-implementation-checklist.md](../project-vulpes-v1-implementation-checklist.md). Atualização (2026-12-02): NIM integrado ao runtime persistente, testado só com transporte mock. Smoke gráfico offline atual confirmou conexão/snapshot, movimento, visualização e retomada explícita; 473 testes passaram. Godot 4.4 e banco limpo V2 às 08:00 foram localizados/preparados. Operação real permanece sem autorização e sem chamada. Veja [provider supervisionado](../project-vulpes-v1-real-provider.md), checklist e pendências. V1 segue **PARCIAL / NÃO APTO**.

## PROJECT VULPES V1.0 — 2026-12-02

Estado consolidado parcial e bloqueios para existência prolongada: [implementação V1.0](../project-vulpes-v1-artificial-life.md). O launcher inclui modo offline persistente e plano de até oito etapas com revalidação; integração gráfica/runtime prolongado, critérios estruturados e fisiologia V2 continuam pendentes. Modo real permanece bloqueado.

## Atualização RAP-WORLD-010 — 2026-12-02

Launcher Windows documentado em [RAP-WORLD-010](../rap-world-010-estabilizacao-operacional.md): demo independente e mock offline limitado a 1–3 ciclos, loopback, SQLite temporário e cleanup dos processos próprios. O smoke confirmou inicialização da API e criação de sessão mock, encerrando antes dos ciclos por falta de conexão interativa; não foi uma sessão gráfica completa. Testes do launcher: 7 passed. Revisão independente não encontrou problemas concretos. Benchmark reutilizado da 009F; sem nova coleta por processos gráficos preexistentes. Zero NVIDIA; dados históricos e ambiente preservados.

Esta pasta é a entrada estável para pessoas e agentes que trabalham no Project Vulpes. Use os relatórios técnicos referenciados como evidência detalhada; esta base resume contexto, estado, decisões e limites.

## Ordem de leitura

1. [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) — propósito, princípios e limites.
2. [PROJECT_STATE.md](PROJECT_STATE.md) — estado documentado, pendências e versionamento.
3. [ARCHITECTURE.md](ARCHITECTURE.md) e [COGNITION.md](COGNITION.md) — fronteiras e comportamento do sistema.
4. A especialidade da tarefa: [SECURITY.md](SECURITY.md), [EXPERIMENTS.md](EXPERIMENTS.md) ou [WORLD_3D.md](WORLD_3D.md).
5. [DECISIONS.md](DECISIONS.md), [TIMELINE.md](TIMELINE.md), [ROADMAP.md](ROADMAP.md) e [KNOWN_ISSUES.md](KNOWN_ISSUES.md).
6. [VALIDATION.md](VALIDATION.md), [SOURCE_INDEX.md](SOURCE_INDEX.md) e [MIGRATION_REPORT.md](MIGRATION_REPORT.md) para evidências, cobertura e limitações.

## Documentos obrigatórios por tipo de tarefa

- Backend, contratos ou integração: `ARCHITECTURE.md`, `COGNITION.md`, `PROJECT_STATE.md`.
- Provider real, memória persistente ou execução experimental: `SECURITY.md`, `EXPERIMENTS.md`, `VALIDATION.md`.
- Godot, assets, cenas ou direção visual: `WORLD_3D.md`, `KNOWN_ISSUES.md`, `DECISIONS.md`.
- Continuação de etapa: também leia `ROADMAP.md` e confirme o estado real dos arquivos antes de agir.

## Relatórios de referência

- Cognitivo: [RAP-003](../rap-003-perception-actions.md), [RAP-004](../rap-004-persistent-memory.md), [RAP-005](../rap-005-cognitive-cycle.md), [RAP-006](../rap-006-lab.md), [RAP-006.2](../rap-006.2-available-actions.md), [RAP-007B.2A final](../rap-007b2a-final.md), [RAP-007B.2A FIX.2](../rap-007b2a-fix2-security.md), [RAP-007B.2B](../rap-007b2b-supervised-cognitive-execution.md), [RAP-007B.2C / E-004](../rap-007b2c-e004-real-experiment.md), [RAP-008](../rap-008-biological-needs.md), [RAP-009](../rap-009-motivation-and-internal-goals.md), [RAP-010](../rap-010-experience-based-learning.md), [RAP-011](../rap-011-spatial-memory-and-navigation.md), [RAP-012](../rap-012-personality-and-behavioral-adaptation.md), [RAP-013](../rap-013-mundo-3d.md).
- Experimentos: [E-001](../experiments/E-001.md), [E-002](../experiments/E-002.md), [E-003 Fase A](../experiments/E-003-phase-A.md), [E-003 Fase B](../experiments/E-003-phase-B.md), [E-005](../e005-motivated-behavior-experiment.md), [E-006](../e006-learning-and-spatial-memory-experiment.md). E-004 está documentado no relatório RAP-007B.2C.
- Mundo: relatórios [RAP-WORLD-001–008](WORLD_3D.md#relatórios-de-referência), incluindo [007B](../rap-world-007b-animationtree.md), [007C](../rap-world-007c-movimentacao-visual.md), [007D](../rap-world-007d-refinamento-corporal-ambiental.md), [007D.1](../rap-world-007d1-consolidacao-escala-ambiental.md), [007E](../rap-world-007e-integracao-visual-definitiva.md) e [008](../rap-world-008-sistema-observacao-cameras.md). [009A](../rap-world-009a-auditoria-integracao.md), [009A.1](../rap-world-009a1-compatibilizacao-geografica.md), [009A.2](../rap-world-009a2-convencao-espacial.md), [009B](../rap-world-009b-integracao-espacial-v2.md), [009C](../rap-world-009c-representacao-acoes-cognitivas.md) e [009D](../rap-world-009d-sincronizacao-temporal-ambiental.md) registram integração espacial e visual mock. 009D concluiu a auditoria, mas não implementou sincronização temporal autoritativa: o contrato permanece pendente de decisão conjunta.

## Regras de leitura

Classifique cada afirmação como planejada, implementada, validada, aprovada pelo operador, parcial, hipótese, superada ou indeterminada. Um relato de implementação não prova o estado atual do código; validação técnica não equivale a aprovação humana. Datas, escopo e fontes devem acompanhar decisões importantes.

RAP-WORLD-009E.1A atualiza o estado espacial parcial de 009E.1: [relatório de refinamento](../rap-world-009e1a-refinamento-espacial.md). A matriz atual descreve 20 candidatos; 19 estão conectados à componente da clareira na grade v2 e `rock-shelter-02` não. Berries existem somente na bancada experimental. Não houve cadastro funcional; 009E.2 e 009F não iniciadas.

RAP-WORLD-009D.1 implementa o relógio autoritativo em [relatório 009D.1](../rap-world-009d1-relogio-autoritativo.md). A infraestrutura de entidades da 009E está em [relatório 009E](../rap-world-009e-entidades-recursos-funcionais.md). A proposta espacial parcial do Ecossistema Inicial v1 está em [relatório 009E.1](../rap-world-009e1-ecossistema-inicial-v1.md); 14 de 20 candidatos têm posição verificável, e cadastro definitivo aguarda decisões conjuntas. 009F não iniciada.

RAP-WORLD-009E.2 implementa 20 entidades e consumo autoritativo em serviço mock. A correção final mediu os três anchors com a raposa em cena gráfica real e executou consumo offline em cada fonte; A–M estão classificados no [relatório 009E.2](../rap-world-009e2-implementacao-ecossistema-inicial-v1.md). Suíte Python: 356 aprovados; regressões Godot 007E–009E.2 e teste de reordenação de buffers passaram. Veredito: **APTO COM RESSALVAS NÃO IMPEDITIVAS**; água não possui collider e o mundo/quantidades não são restaurados após reinício completo (o sistema cria nova sessão, não retoma a antiga). Sem revisão independente válida; 009F não iniciada.

## Atualização RAP-WORLD-009F — complemento — 2026-12-01

Diagnóstico geométrico e bancada independente em [relatório hídrico](../rap-world-009f-diagnostico-hidrico.md). O perfil do terreno confirma que as âncoras fluviais estão na faixa rebaixada do canal apesar de marcadas caminháveis; o nariz skinned permanece sem contato mensurável com a superfície nas três fontes. Nenhum dado de produção foi alterado; a interação corporal continua não certificada e qualquer correção de margem/âncora aguarda decisão conjunta. Sem chamada NVIDIA ou inferência real; RAP-WORLD-010 não iniciada.

Busca sistemática posterior concluída: 72.448 amostras de pose/orientação/fase sobre posições caminháveis dentro dos raios examinados; zero projeções do focinho dentro das malhas aquáticas e zero contatos na tolerância numérica. A avaliação por fonte e as limitações das capturas atuais estão no mesmo [relatório hídrico](../rap-world-009f-diagnostico-hidrico.md). Nenhum recurso oficial foi alterado; 009F continua **NÃO APTO** e 010 não iniciada.

O complemento da primeira sessão integrada executou cinco perfis finitos em backend local/ScriptedMockProvider e Godot conectado. Cobriu drink nas três fontes, esgotamento de alimento/água, inspeção de burrow, auditoria do contexto cognitivo, reconexão, câmeras/interfaces e bake descartável. Detalhes, capturas e matriz A–M atualizada em [RAP-WORLD-009F](../rap-world-009f-experimento-integrado.md). Veredito segue **NÃO APTO**: a interação corporal com água permanece sem certificação; alternativas de margem são apenas propostas e não foram aplicadas. Suíte Python: 360 passed; regressões Godot, compileall, pip check e diff check passaram. Revisão independente desta complementação não obtida. Zero chamadas reais à NVIDIA, bancos históricos preservados; RAP-WORLD-010 não iniciada.

## Atualização RAP-WORLD-009F — critério hídrico revisado — 2026-12-02

Por decisão do responsável, contato exato do focinho com a água deixa de bloquear a versão inicial. Godot representa `drink` com `Idle_2_HeadLow` provisório mediante evento autoritativo. As medições negativas anteriores permanecem preservadas e não foram repetidas. Testes finais: 360 Python; regressões Godot 007E A–D, 008, 009B, 009C, 009D.1 e 009E.2 aprovadas. Sem captura gráfica nova por limitação do renderer headless; revisão independente não concluída. [Relatório integrado atualizado](../rap-world-009f-experimento-integrado.md): **APTO COM RESSALVAS NÃO IMPEDITIVAS**. Zero chamadas NVIDIA; 009F encerrada, 010 não iniciada.

Continuação V1.0 (2026-12-03): auth local efêmera, 501 testes e verificações headless aprovados. Observatory visto renderizado; viewport Godot e pose de recuperação sem evidência confiável. Migração V2→V3 testada em cópia, banco original preservado. Re-revisão estática aprovada com ressalva. Estado parcial; zero chamadas NVIDIA.
