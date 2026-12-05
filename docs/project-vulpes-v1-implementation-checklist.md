# Project Vulpes V1.0 — checklist persistente de implementação

> Atualização 2026-12-04 — evolução cognitiva: 507 testes integrais aprovados após corrigir a regressão histórica E-003. Reserva interna, reconciliação de usage, contexto de planos, intenção declarada, fisiologia V3 e filtro de memórias foram validados offline. A existência real permanece intocada; zero chamadas NVIDIA. Consulte [relatório de evolução cognitiva](project-vulpes-v1-cognitive-evolution-2026-12-04.md). V1.0 segue parcial.

> Atualização 2026-12-03: além da primeira operação falha, uma segunda terminou `limit_reached` por tokens reservados. Consulte [diagnóstico da segunda operação](project-vulpes-v1-second-real-operation-diagnosis.md). A existência e o ledger foram preservados. Correção offline do diagnóstico de esgotamento passou na suíte de 480 testes; próxima operação exige novo escopo e autorização pessoal.

Este registro acompanha a missão V1 entre sessões. Estado indica evidência observável, não intenção. `VALIDADO` exige teste ou execução identificável; integração não demonstrada continua pendente. Última atualização: 2026-12-03.

Legenda: **PENDENTE**, **EM IMPLEMENTAÇÃO**, **IMPLEMENTADO**, **VALIDADO**, **BLOQUEADO**.

## Base e preservação

| ID | Estado | Requisito verificável | Dependências | Arquivos relevantes | Testes/evidência | Limitações |
|---|---|---|---|---|---|---|
| B01 | VALIDADO | Autoridade Python para cognição, estado, ações e resultados | — | `brain/app/cognition/`, `brain/app/simulation/` | Suíte Python: **453 passed, 2.405 warnings** (2026-12-02) | Ciclo ainda se confirma por ação; o plano reduz inferências, mas não elimina os ciclos de execução |
| B02 | VALIDADO | Providers reais permanecem bloqueados sem autorização atual e específica; nenhuma inferência real nesta missão | Segurança/provider | `brain/app/providers/`, `brain/app/security/`, `docs/knowledge/SECURITY.md` | Regressões de provider na suíte completa; nenhum tráfego real executado | Guarda de rede é processual, não isolamento de SO |
| B03 | VALIDADO | Preservar E-001 a E-006, bancos, memórias e compatibilidade espacial v1/v2 | — | `brain/app/experiments/`, `brain/app/memory/`, manifestos | Working tree/históricos preservados; testes de regressão na suíte | Não foi feita auditoria byte a byte de todos os bancos nesta retomada |
| B04 | VALIDADO | Mudanças anteriores A*, checkpoint e retomada preservadas | — | `brain/app/planning/grid_navigation.py`, `brain/app/simulation/world.py`, `brain/app/memory/sqlite_store.py` | 411 testes; A*, checkpoints e retomada do runtime persistente seguem cobertos | Godot gráfico ainda não foi conectado nesta continuação |
| B05 | VALIDADO | Backup pré-alteração e hashes disponíveis | — | `backups/PROJECT-VULPES-V1-pre-change/SHA256SUMS.txt` | Arquivo de hashes existe | Backup reflete working tree já sujo, não checkout limpo |

## Especificação original — arquitetura, estratégia e execução

| ID | Estado | Requisito verificável | Dependências | Arquivos relevantes | Testes/evidência | Limitações |
|---|---|---|---|---|---|---|
| C01 | IMPLEMENTADO | Cognição estratégica escolhe exploração, buscar água/alimento, retornar, abrigo, descanso/sono, investigar, abandonar estratégia ou alterar rota | Objetivos, percepção, memória, perfil | `brain/app/cognition/`, `brain/app/motivation/` | Regressões cognitivas existentes | Escolha atual não produz uma estratégia multi-etapas persistida |
| C02 | VALIDADO | Plano persistente com identidade, objetivo, estado, etapas, pré-condições, limites, conclusão, interrupção, proveniência e histórico | C01, persistência | `brain/app/cognition/plans.py`, `brain/app/cognition/models.py`, `brain/app/memory/sqlite_store.py` | Migrations SQLite 17–18; testes de revisão/histórico/monotonicidade, terminais cancelado/falha, cancelamento explícito, retomada e upgrade schema 15; suíte atual 443 passed | Modelo v1 limitado a oito etapas; campanha de longa duração pendente |
| C03 | EM IMPLEMENTAÇÃO | Plano limitado permite concluir, falhar, cancelar, interromper e replanejar sem inventar conhecimento | C02, percepção, executor | `brain/app/cognition/orchestrator.py`, `brain/app/cognition/plans.py`, `brain/app/providers/offline_policy.py`, `brain/app/simulation/world.py`, runtime/API | Novos planos guardam predicados avaliados no backend (`action_available`, `action_succeeded`, `target_unavailable`, `new_discovery`, `critical_goal_changed`); resultado autoritativo progride plano, etapas persistem atomicamente com o resultado; teste de continuidade/resume; revisão estática independente sem achado concreto; suíte 443 passed | Campanha longa e replanejamento reativo em série ainda não demonstrados |
| C04 | IMPLEMENTADO | A* usa grade espacial, arestas caminháveis, evita corte diagonal e alimenta `approach` | Manifesto e conversões v1/v2 | `brain/app/planning/grid_navigation.py`, `brain/app/simulation/world.py` | `test_grid_navigation*.py`; suíte completa 379 passed | Grade/obstáculos declarados não provam colisão contra toda vegetação visual |
| C05 | PENDENTE | Executor motor contínuo suporta segmentos sucessivos, orientação, paradas, interrupções e interações válidas | C02, C04, relógio/fisiologia | `brain/app/simulation/world.py`, `godot/scripts/` | Nenhuma campanha contínua | Ainda uma ação/ciclo, sem executor de plano |
| C06 | PENDENTE | Navegação reconhece destinos inalcançáveis, replaneja bloqueios e distingue mapa físico de conhecimento do agente | C04, C05, percepção parcial | Navegação, percepção, memória espacial | Testes de A* e componentes; falta validação prolongada integrada | Colisão contínua decorativa não está modelada globalmente |
| C07 | PENDENTE | Agendador solicita cognição por eventos relevantes, não por tick ou microdeslocamento | C01–C05 | `brain/app/cognition/orchestrator.py` | Sem scheduler estratégico | Atualmente ciclos cognitivos continuam discretos |
| C08 | PENDENTE | Integra necessidades, motivações, objetivos, percepção, memória, experiência, perfil e condições percebidas na decisão estratégica | C01, clima, memória | Cognição, comportamento, percepção | Peças existentes testadas isoladamente | Não demonstrado num plano autônomo contínuo |

## Autonomia, limites e inferências

| ID | Estado | Requisito verificável | Dependências | Arquivos relevantes | Testes/evidência | Limitações |
|---|---|---|---|---|---|---|
| A01 | IMPLEMENTADO | Runtime supervisionado com início, pausa, retomada, encerramento e parada emergencial | Planos/executor | Runtime/API/launcher | Rotas de pause/resume/interrupt e comandos `p/r/x`; runtime real limitado por operação | Controles do launcher não foram exercitados em TTY; parada cancela entre operações ou durante request conforme suporte async |
| A02 | VALIDADO | Backend aplica limites de tempo real, tempo virtual, ações, inferências, tokens, orçamento e falhas consecutivas | A01, provider admission, relógio | Provider/API/SQLite schema 20 | Testes cobrem reserva de token antes do transporte, limite de tempo simulado antes do commit, ledger de chamadas, contador de slots e limite de falhas do runtime; suite final abaixo | Sem preço confiável não há orçamento monetário; tokens são cotas de uso estimadas conservadoramente, não custo cobrado |
| A03 | VALIDADO | Limites interrompem com segurança; pause/resume mantém estado sem ações duplicadas | A01–A02, checkpoints | SQLite/runtime/API | Testes de reinício invalidam operação autorizada, não permitem start sem autorização em processo atual, pausa mantém contador e interrupção termina estado | Nenhuma operação real foi feita; timeout do endpoint ainda depende da implementação async e dos limites de transporte |
| A04 | VALIDADO | Provider real controlado por autorização, reserva pré-transporte e sem retry automático | — | `brain/app/providers/`, `brain/app/security/` | API completa testada com `httpx.MockTransport`; teste observou uma chamada simulada e nenhuma chave no estado público | Transporte remoto/NIM não foi chamado |
| A05 | IMPLEMENTADO | Cancelamento seguro, orçamento persistente e métricas de uso por operação no runtime V1 | A02, A04 | Provider, SQLite, API | Schema 20 persiste reservas e usage informado; teste de falha não reembolsa e teste API reconcilia 71 tokens reportados | Sem estimativa monetária; sem relatório independente |
| A06 | IMPLEMENTADO | Política offline escolhe ações a partir das motivações e opções atuais, sem provider real | A01, C07 | `brain/app/providers/offline_policy.py` | Testes contextuais de fome, sede, descanso e waypoint; ciclo API aprovado | Heurística determinística, não LLM; campanha multi-dia não validada |

## Persistência e retomada

| ID | Estado | Requisito verificável | Dependências | Arquivos relevantes | Testes/evidência | Limitações |
|---|---|---|---|---|---|---|
| P01 | IMPLEMENTADO | Checkpoint versionado guarda posição, orientação, fisiologia, entidades mutáveis, descobertas, tick e sequência | — | `brain/app/simulation/world.py`, `brain/app/memory/sqlite_store.py` | Round-trip, identidade e corrupção; suíte 379 | Escopo compatível do runtime experimental |
| P02 | VALIDADO | Resultado, relógio e checkpoint são confirmados atomicamente; criação inicial também grava relógio/checkpoint/limites em uma transação | P01 | SQLite/orchestrator/runtime persistente | Testes de rollback da inicialização e commit de ação; ledger de inferência incluída na transação inicial | Sessões interrompidas antes da transação inicial podem ficar como sessões vazias encerradas; nenhum estado parcial é retomado |
| P03 | IMPLEMENTADO | Retomada explicitamente solicitada valida sessão, agente, ambiente e fingerprint | P01 | `brain/app/cognition/controller.py`, API routes | Teste de resume e recusa de legado | Endpoint usa runtime experimental genérico, não mundo funcional 3D |
| P04 | IMPLEMENTADO | Criar e retomar existência persistente baseada no manifesto 3D funcional sem Live Demo temporário, seleção V1/V2 e versão recuperada por checkpoint | P01–P03, carregador 3D | `brain/app/experiments/persistent_world3d.py`, `brain/app/persistent_v1_app.py`, `brain/run_world_010.py` | Testes runtime/API criam, executam e reabrem checkpoint V2; regressão V1; suite atual 439 passed | Falta execução gráfica Godot ligada ao launcher e prova gráfica da retomada após consumo; parâmetros V2 são experimentais |
| P05 | PENDENTE | Persistir objetivo/plano, ambiente dinâmico, disponibilidade de recursos e eventos sem repetir efeitos | C02, E01–E07 | SQLite, mundo, ecossistema | Checkpoint atual não guarda plano/ecossistema dinâmico | Nenhuma retomada integral |
| P06 | VALIDADO | Reinicialização da app recupera a mesma sessão por resume explícito, sem avanço offline nem início automático de inferência | P04–P05, controles | `brain/app/persistent_v1_app.py`, `brain/tests/test_persistent_v1_app.py` | Teste API encerra uma app e compara pose, fisiologia, recursos, tick, entidades, relógio e checkpoint; smoke real reiniciou Uvicorn com SQLite descartável e retomou a mesma sessão/pose/biologia/relógio | Retomada após consumo mutável e reinicialização gráfica Godot ainda não demonstradas |
| P07 | VALIDADO | Migração formal aditiva com compatibilidade histórica e rollback | Persistência V1 | `brain/app/memory/sqlite_store.py` | Migration schema 16 testada em banco descartável rebaixado para schema 15; checkpoint legado recebe teto padrão e ciclos já persistidos; sessão sem checkpoint não recebe orçamento; testes existentes comprovam rollback transacional de migrations | Nenhum banco histórico real foi aberto ou migrado |

## Fisiologia temporal, sono e ambiente dinâmico

| ID | Estado | Requisito verificável | Dependências | Arquivos relevantes | Testes/evidência | Limitações |
|---|---|---|---|---|---|---|
| F01 | VALIDADO | Contrato fisiológico versionado V2 usa duração simulada e preserva modelos históricos | Relógio, parâmetros aprovados | `brain/app/simulation/biology_v2.py`, `world.py`, `world3d.py`, runtime persistente | Testes puros, checkpoint V2, ciclo temporal e reabertura; regressão integral 439 passed | Parâmetros experimentais, sem validação biológica; V1 continua padrão e preserva checkpoints |
| F02 | VALIDADO | Metabolismo basal, esforço de deslocamento, fome, sede, energia e saúde atualizados uma vez por transição | F01, executor | `biology_v2.py`, `world.py`, `orchestrator.py`, `sqlite_store.py` | Testes de duração, movimento, descanso, consumo, idempotência por sequência, gaps, SQLite e checkpoint; teste integrado de consumo V2 | Aplicado após resultado autoritativo e avanço do relógio; campanha prolongada ainda não validada |
| F03 | PENDENTE | Descanso/sono com fadiga, duração, recuperação, interrupção e limites fisiológicos | F01–F02, plano | Simulação, animação Godot existente | Ações wait/rest já existem apenas sob contratos atuais | Sono funcional não implementado |
| F04 | PENDENTE | Ecossistema versão/revisão nova com recuperação gradual de água/frutos e esgotamento temporário reproduzível | P05, relógio | `brain/app/simulation/ecosystem.py`, manifests | Ecosystem v1 finito testado | Histórico v1 deve permanecer imutável |
| F05 | PENDENTE | Temperatura, luminosidade e chuva simplificadas afetam apenas regras explicitamente definidas | F01, clima | Clock/ecosystem, percepção | Atmosfera Godot visual existente | Clima não deve vazar estado global ao agente |
| F06 | PENDENTE | Abrigos funcionais descobertos legitimamente, acessíveis e sem benefícios fora da posição válida | F03, F05, navegação | Entidades/ambiente/percepção | Estruturas atuais são referências | Sem abrigo funcional/benefício |
| F07 | PENDENTE | Mudanças de recursos/clima são percebidas legitimamente, sem revelar posições/estados ocultos | F04–F06, percepção | Perception/memory | Nenhum runtime dinâmico | Snapshot de operador isolado do contexto cognitivo |

## Memória, aprendizado e perfil

| ID | Estado | Requisito verificável | Dependências | Arquivos relevantes | Testes/evidência | Limitações |
|---|---|---|---|---|---|---|
| M01 | IMPLEMENTADO | Memórias episódica, semântica, procedural e espacial, aprendizado autoritativo e perfil adaptativo persistem | — | `brain/app/memory/`, `brain/app/behavior/` | Testes existentes na suíte completa | Capacidades de etapa não equivalem a validação multi-dia |
| M02 | PENDENTE | Recuperação seletiva/consolidação controlam crescimento e relevância após milhares de transições | M01, runtime | Memória/contexto | Nenhum teste de escala prolongada | Não descartar experiências indiscriminadamente |
| M03 | PENDENTE | Conhecimento desatualizado e contraditório é rastreado com proveniência | M01–M02 | Memory models/store | Sem testes de envelhecimento/conflito V1 | Política não definida |
| M04 | PENDENTE | Aprendizado de rotas, recursos, estratégias, abrigos e condições decorre somente de consequências observadas, idempotente | M01, F | Learning/world | Testes históricos de aprendizado | Sem integração com plano multi-etapas |
| M05 | PENDENTE | Personalidade influencia estratégias proporcionalmente sem forçar ação e com prioridades fisiológicas/físicas | C08, M01 | Behavior/cognition | Perfil adaptativo existente | Comparativo entre identidades não executado nesta entrega |
| M06 | PENDENTE | Contexto compacto/versionado preserva percepção, necessidade, objetivo, plano e memórias relevantes sem estado global | C01–C08, M01–M05 | Orchestrator/prompts | Contexto atual testado em ciclos | Sem contexto de plano persistente |

## Godot, observabilidade, diário e operação

| ID | Estado | Requisito verificável | Dependências | Arquivos relevantes | Testes/evidência | Limitações |
|---|---|---|---|---|---|---|
| G01 | VALIDADO | Godot representa mundo, raposa, ações, ambiente temporal, entidades, câmeras e interfaces existentes | — | `godot/scenes/SimulationWorld3D.tscn`, `godot/scripts/` | Cena carregada headless e viewer integrado observado em 2026-12-02 | Não foram validados todos os modos de câmera/ações nesta continuação |
| G02 | VALIDADO | Snapshot fornece pose, biologia, objetivo, memória resumida, perfil, relógio, entidades e identidade espacial pelo WebSocket existente | P04, C02, A01 | Runtime/API, `godot/scripts/SimulationLiveAdapter3D.gd` | Auto conexão CLI, snapshot de existência persistente e reconciliação visual em 2026-12-02 | HUD atual não expõe todo estado como observatório V1 |
| G03 | IMPLEMENTADO | Diário consultável por dia virtual deriva de eventos autoritativos sem inferências extras | Clock, eventos, persistência | `brain/app/observability/existence_diary.py`, `brain/app/persistent_v1_app.py` | Testes de ordenação/proveniência/filtro e rota GET | Evento sem ciclo/tempo confirmado não recebe dia inventado; sem UI Godot |
| G04 | VALIDADO | Launcher separa demonstração, mock histórico limitado, existência offline e modo real com bloqueio por autorização | — | `brain/run_world_010.py` | CLI exige as cinco cotas para `existence-real`; fluxo API testado via MockTransport; offline remove NVIDIA env vars | Real não iniciado nesta tarefa |
| G05 | VALIDADO | Launcher cria/retoma existência persistente e integra backend/viewer com limites explícitos | P04, A01, G02–G03 | launcher/API/Godot | Smoke anterior viu conexão/movimento/resume; smoke atual concluiu três ciclos offline em SQLite descartável | Na execução atual a nova janela não foi enumerada pelo CUA; não renovar evidência visual com o smoke atual |
| G06 | IMPLEMENTADO | Modo real disponível somente após autorização específica e limites persistentes | A02, A04–A05 | `persistent_real_operation.py`, `persistent_v1_app.py`, launcher, SQLite schema 20 | Fluxo completo autorizado com provider MockTransport; ausência de TTY é negada antes de criar provider; restart invalida autorização | Não autorizar nem executar NIM real; confirmar TTY real e observar Godot são verificações futuras |
| G07 | IMPLEMENTADO | Operador pode iniciar, pausar, retomar, consultar estado e interromper no Windows | G03–G05 | API/launcher/docs provider | Endpoints existentes; launcher lê `p/r/x`; testes API cobrem start/interrupção | Sem painel de controle no Godot; a sessão real não foi iniciada |

## Validação integrada e entrega

| ID | Estado | Requisito verificável | Dependências | Arquivos relevantes | Testes/evidência | Limitações |
|---|---|---|---|---|---|---|
| V01 | PENDENTE | Campanha offline reativa e limitada de pelo menos sete dias virtuais | A–M, P, F | `brain/app/experiments/persistent_world3d.py`, `brain/app/providers/offline_policy.py` | r7: 600 ciclos, incapacitou dia 5; r8: 600 ciclos, observou dia 7 e incapacitou dia 7; r9: 503 ciclos, 441,95 m, 27 células, consumiu 5 alimentos e incapacitou dia 9 sem água | Nenhuma campanha demonstrou sobrevivência sustentável; política offline valida infraestrutura, não cognição LLM |
| V02 | PENDENTE | Demonstrar navegação, recursos, descanso/sono, regeneração, abrigo, clima, memória e adaptação numa mesma campanha | V01 | Runner, Godot | Sem evidência integrada | Dependente de módulos pendentes |
| V03 | VALIDADO | Persistência, pause, resume explícito, reinicialização da app e reconciliação por snapshot no runtime 3D | A01–A03, P04–P06 | Runtime/API/SQLite/launcher | Smoke local descartável: ação, reinício do processo, restauração da pose/relógio e nova ação; teste API cobre checkpoint | Não prova persistência integral de recursos em campanha prolongada |
| V04 | PENDENTE | Testes de estabilidade: milhares de transições, DB, memória, eventos, contexto, falhas e orçamento | V01–V03 | Suíte/benchmark | Sem campanha longa | Nenhum resultado pode ser extrapolado de mocks curtos |
| V05 | EM IMPLEMENTAÇÃO | Validação gráfica real do runtime integrado com evidências atuais | G01–G05 | Godot/launcher | Smoke atual iniciou renderer Compatibility e backend concluiu três ciclos | Nova janela não apareceu na enumeração CUA; snapshot/ação não foram confirmados visualmente nesta sessão |
| V06 | PENDENTE | Revisão independente integral de segurança, autoridade, persistência, cognição, navegação e fluxo | V01–V05 | Implementação final | Revisão anterior foi focada em checkpoint/A* | Não declara projeto integral aprovado |
| V07 | VALIDADO | Atualizar documentação, estado, roadmap, índice e comandos somente com fatos validados | Todas | `docs/` | Checklist, estado, roadmap, índice, relatório V1 e guia operacional do provider atualizados | Revisão independente indisponível; reabrir após próximas verificações |

## Progresso nesta retomada

### Integração do provider estratégico supervisionado — 2026-12-02

| ID | Estado | Requisito verificável | Evidência atual | Limitações |
|---|---|---|---|---|
| RP01 | VALIDADO | `NvidiaNimProvider` integrado ao runtime persistente por decisão estratégica, mantendo o executor autoritativo | `PersistentRealNimProvider`, rotas da existência e teste API com resposta cognitiva válida através de `httpx.MockTransport`; 51 testes focados | Nenhuma chamada real; a janela Godot da sessão recém-lançada não foi observável nesta sessão |
| RP02 | VALIDADO | Autorização de uso único vinculada a sessão, agente, ambiente, provider, modelo, endpoint e limites, exigindo confirmação local TTY | `PersistentRealOperationScope` é hasheado e salvo; `LocalOperatorApproval` já verifica TTY/frase exata; testes de autorização local existentes e fluxo API simulado | Não foi digitada frase de autorização para transporte real; isso permanece ação futura do operador |
| RP03 | VALIDADO | Reservar tentativas e tokens antes do transporte, sem retry/refund, registrar uso reportado e falhas | Ledger SQLite schema 20, attempts idempotentes por ciclo; testes comprovam uma tentativa mock e rejeição por limite antes de transporte | Estimativa de custo omitida: não há preço confiável versionado |
| RP04 | VALIDADO | Limites persistentes de chamadas, tokens, tempo real, tempo simulado, slots de ação, falhas e uma operação concorrente | Migration 20, mutex OS global, runtime gate, teste de limite de tokens e API; pausa/resume conserva o ledger | Slots de ação contam ciclos cognitivos conservadoramente; interrupção só cancela a inferência se o transporte assíncrono permitir cancelamento |
| RP05 | IMPLEMENTADO | Launcher `existence-real` mostra orçamento, abre Godot, solicita frase específica, inicia e suporta pausa/retomada/interrupção | Fluxo CLI implementado; chamadas ficam limitadas a API loopback; teclas `p`, `r`, `x` tentam pause, resume e cancelamento | Não executar este launcher nesta tarefa; o fluxo interativo não foi exercitado com TTY real nem com NIM |
| RP06 | VALIDADO | Sem fallback para modo real, credencial não carregada antes da aprovação, sem autorização persistente após reinício | `create_app` parte sem API key; credencial é lida somente após TTY; `resume()` interrompe operações pendentes; teste MockTransport não registra segredo no estado | A segurança foi revisada localmente; revisão independente indisponível por limite de threads |
| RP07 | VALIDADO | Aplicação offline continua utilizável e não ganha acesso externo | Smoke gráfico offline atual, database descartável, launcher, retomada e suíte com proteção de rede; detalhes em `project-vulpes-v1-real-provider.md` | Snapshot sincronizado e movimento/heading/animação/relógio/fisiologia observados; controle `p/r` ainda não foi operado manualmente nesta sessão |

## Progresso nesta retomada

- Planos estratégicos persistidos foram adicionados com schema SQLite v17. A sequência possui no máximo oito etapas, ID, objetivo, estado/progresso, pré-condições, critérios, proveniência e histórico revisionado por sessão. O resultado do plano é confirmado na mesma transação do ciclo, relógio e checkpoint; replay idempotente não cria revisão duplicada.
- Orquestrador executa a próxima etapa ativa sem chamar o provider novamente, mas revalida a ação contra as opções autorizadas da percepção atual. Etapa indisponível ou motivação crítica divergente interrompe o plano e reabre decisão cognitiva. Propostas são limitadas a alvos visíveis ou posições/locais já presentes nas opções de navegação; consumo futuro precisa corresponder a recurso observado e alcance coerente. Provider offline agora propõe abordagem repetida limitada mais consumo para motivação crítica.
- Testes focados SQLite + runtime + API: **61 passed**. Incluem o teste HTTP de cancelamento após retomada e o teste concorrente que confirma que o cancelamento aguarda o ciclo em voo antes de gravar o estado terminal. Suíte completa em `brain/`: **417 passed, 2.270 warnings**.
- Revisão independente de schema v18/cancelamento: **APROVADO COM RESSALVAS**, sem defeito de implementação; pediu teste direto da rota HTTP, coberto após a revisão. Também foi adicionada validação local de concorrência: cancelamento aguarda a ação em voo completar e grava o terminal depois. A revisão independente v17 ressalvou critérios textuais não interpretados. Validação backend/SQLite offline; sem execução gráfica Godot ou campanha prolongada.
- Migração v17 é aditiva e os testes usam SQLite temporário; bancos históricos não foram abertos para escrita. Nenhuma inferência externa/NVIDIA foi chamada.

- Revisão independente do runtime encontrou risco alto: a existência 3D aceitava novo ciclo após um registro próprio em `started`/`execution_started`. `resume()` agora bloqueia esse estado, preservando o intent e evitando replay ou execução sobre resultado ambíguo; teste reproduz a condição.
- A criação inicial da existência grava relógio, checkpoint e teto cumulativo de ciclos na mesma transação SQLite. Falha injetada durante o checkpoint confirma rollback dos três componentes.
- O runner offline tolera falhas pontuais para permitir nova avaliação, reinicia o streak após sucesso e para depois de cinco falhas consecutivas. O streak é reconstruído dos ciclos persistidos recentes na retomada; teste cobre ambos os lados do limite.
- Regressão completa após essas alterações: **402 passed, 2.144 warnings**. 44 testes focados de runtime e persistência também passaram. A primeira tentativa de suite na raiz falhou na coleta por path de import do launcher; a execução correta a partir de `brain/` passou integralmente. Nenhuma dependência foi instalada.
- Revisão corretiva independente concluída: **APROVADO COM RESSALVAS**. O testador não encontrou defeito concreto na transação inicial, bloqueio de intent ambíguo ou streak de falhas; revisão estática, sem executar testes. Risco residual de falhas reais de processo/SQLite não reproduzidas permanece coberto apenas pelos testes reportados.

- Runtime offline persistente 3D, API loopback, resume explícito, snapshot WebSocket e rota de diário implementados; launcher `existence-offline` aceita 1–10.000 ciclos por operação e remove variáveis cujo nome contém NVIDIA antes de iniciar o servidor. Isso não habilita provider real.
- Snapshot persistente agora inclui contexto espacial exigido pelo `SimulationLiveAdapter3D`. Teste confirma criação, 1 ciclo offline, leitura do diário, encerramento da app e retomada explícita com igualdade de pose, biologia, recursos, tick, entidades, relógio e revisão de checkpoint.
- Defeito de arredondamento em destinos diagonais de exploração corrigido; teste reprodutor falhava antes e passou depois da tolerância de 1e-6 m no validador compartilhado.
- Migration SQLite schema 16 adiciona limite cumulativo de ciclos/inferências por existência offline. Padrão 100.000, configurável na criação entre 1 e 1.000.000; o valor não pode ser aumentado na retomada. Cada ciclo reserva uma unidade atomicamente antes do executor e reservas são persistentes mesmo se o processo for reiniciado, impedindo contorno por várias operações.
- Revisão independente detectou que o `LiveEventHub` reiniciava sequence e IDs após processo restart. Resolvido com `stream_epoch` aditivo em envelope WS v1, epoch nos IDs e validação por snapshot/evento no `LiveSocketClient`; teste de retomada comprova snapshot em novo epoch com sequence 0 e ID distinto. Revisões focadas aprovaram o stream e runtime. Outro revisor encontrou a falta de budget em sessões legadas; após backfill, aprovou a correção com ressalvas por não ter executado testes nem auditado toda a V1.
- Regressão completa após migration v16 e teste de upgrade schema 15: **399 passed, 2.117 warnings**. Testes focados prévios da migration/orçamento, runtime/API e launcher: 52 passed; três testes focados finais de upgrade/reserva/resume: 3 passed. Baseline anterior documentada: 379. Warnings são principalmente depreciações de pytest-asyncio e Starlette/httpx.
- Smoke real do processo local Uvicorn: health, criação de existência, um ciclo offline, checkpoint revision 1, encerramento do processo, retomada explícita e igualdade de pose/biologia/relógio observadas. `last_sequence` reiniciou de 13 para 0; a nova implementação define isso como novo `stream_epoch`. DB temporário e sidecars foram removidos após verificar ausência de listener. Nenhum viewer Godot gráfico conectado.
- `compileall`, `pip check` e `git diff --check` passaram após migration v16; a fixture de upgrade acrescentou apenas testes. Nesta validação a execução Godot headless não pôde ser repetida: `godot` não está no PATH desta sessão; o relatório anterior documenta Godot 4.4 headless com exit 0 e erros do editor `Progress dialog`/`task_step` no shutdown.
- Nenhum processo Uvicorn + janela Godot gráfica foi iniciado nesta continuação; portanto não há captura visual nova nem validação de sincronização em tela. Nenhuma chamada NVIDIA foi feita.
- Próximo trabalho autorizado: disponibilizar o executável Godot para conexão gráfica e comprovar retomada após consumo; implementar plano multi-etapas, demais limites persistentes, fisiologia V2, ecossistema/clima/abrigos dinâmicos e campanha reativa de sete dias. A missão continua PARCIAL/NÃO APTO.

## Regra de continuidade

Ao retomar: releia esta checklist e `docs/project-vulpes-v1-artificial-life.md`; confirme `git status` e processos; preserve toda alteração existente. Atualize um requisito para `VALIDADO` somente com teste/execução registrado e não encerrar a missão enquanto existirem requisitos obrigatórios pendentes que possam ser trabalhados sem bloqueio externo.

### Checkpoint de operação real preparada — 2026-12-02

- Godot 4.4 resolvido e executável validado no caminho `C:\Users\User\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64.exe`, que já é o fallback do launcher. Smoke offline e retomada do mesmo session ID em janela gráfica atual concluídos; não arquivar captura como PNG. Pausa/retomada por `p/r` não exercitada manualmente.
- Existe banco experimental dedicado `artifacts/project-vulpes/real-first-existence-proposed-20261202.sqlite3`, Session ID `2f288330db254ae1aef7b54b2a6e9e20`, preparado às 08:00 com physiology v2, spawn oficial, biologia proposta, perfil neutro e nenhuma memória adquirida. Nenhum ciclo, autorização ou provider foi iniciado nessa existência.
- Orçamento proposto para a primeira operação: 30 chamadas, 120.000 tokens reservados, 1.800 s reais, 43.200 s simulados e 30 slots de ação. Valores são limites máximos, não previsão de utilização; o cálculo conservador de tokens pode encerrar antes do teto de chamadas.
- Suíte `brain/`: **473 passed, 2.468 warnings**. Nenhuma chamada real NVIDIA. Subagente independente indisponível por limite de threads. V1 permanece parcial/não apta: sono, clima/ecossistema dinâmicos, abrigo funcional, memória em escala e observatório/controles mais completos ainda pendem; primeira operação real aguarda decisão explícita do operador.

### Continuação da fisiologia temporal V2 — 2026-12-02

- `brain/app/simulation/biology_v2.py` implementa estado/configuração/transição versionados em microsegundos, custos e efeitos de ação, consumo somente das unidades emitidas pelo mundo, limiar crítico de saúde e aplicação idempotente por sequência. Os parâmetros permanecem experimentais e não são apresentados como biologia validada.
- `SimulationWorld` aceita V1 ou V2, nunca ambos; preserva checkpoints V1 e valida checkpoints V2 separadamente. V2 é aplicada pelo orquestrador após resultado `SUCCEEDED`/`FAILED` e duração confirmada pelo relógio; evento biológico, resultado e checkpoint seguem o commit de ação existente. V1 segue como padrão.
- Corrigida a disponibilidade de `drink`, `eat` e `rest` para o mundo sem fisiologia V1. Testes cobrem descanso, consumo medido por evento, relógio, checkpoint e reabertura de existência V2. Nova criação V2 recebe identidade ambiental distinta; resume escolhe contrato pelo checkpoint e rejeita mismatch sem migrar sessões.
- Regressão focada runtime/API/launcher, mundo, V2, relógio e SQLite: **127 passed**. Suíte completa de `brain/`: **439 passed, 2.306 warnings** (2026-12-02). Nenhum banco histórico foi utilizado; zero inferências/chamadas NVIDIA.
- Revisão independente adicional da V2 não concluída: o subagente testador atingiu limite de uso antes de entregar achados. Nenhum resultado foi declarado como aprovação independente.
- Próxima continuação: ecossistema/ambiente dinâmicos e sono/abrigos; completar limites persistentes e critérios executáveis; campanha offline reativa de sete dias; execução gráfica e retomada após consumo; revisão independente integral. Não declare V1.0 concluída.
- Critérios de execução dos planos novos foram substituídos por tokens avaliados pelo backend: disponibilidade atual, resultado autoritativo bem-sucedido e interrupções por alvo indisponível, nova descoberta ou motivação crítica diferente. O `OfflinePolicyProvider` deixou de emitir critérios narrativos. Testes runtime/SQLite focados: **60 passed**; a suíte completa ainda precisa ser repetida após esta alteração.

### Continuação do runtime offline e exploração — 2026-12-02

- Schema SQLite v19 persiste um teto cumulativo independente de inferências por existência. A reserva é transacional, monotônica e ocorre antes da chamada do provider; resume lê o mesmo ledger. Sessões legadas recebem backfill conservador porque não tinham contagem histórica de chamadas. Endpoint e launcher expõem `max_total_inferences`; modo real não foi habilitado.
- `wait` e `rest` sem parâmetro recebem ticks padrão do contrato temporal (60 s e 3.600 s por política corrente). `can_exert` impede esforço quando energia é zero. A política offline só força descanso quando energia numérica está efetivamente zerada; se uma necessidade crítica não tem recurso perceptível, tenta a próxima necessidade crítica com ação/recurso disponível. A exploração prefere waypoint visível alinhado ao rumo e filtra destino pelo resolvedor A*. Waypoints fora do campo de visão foram descartados por violar percepção parcial.
- Teste focado de runtime, navegação e relógio: **50 passed**; testes adicionais da seleção de memória espacial passaram. Suíte completa `brain/`: **448 passed, 2.369 warnings**. `compileall`, `pip check` e `git diff --check` passaram. Godot 4.4 headless carregou `SimulationWorld3D.tscn` e saiu com código 0; isso não substitui validação gráfica.
- Campanhas descartáveis V2 alcançaram o dia virtual 7, mas não demonstraram sustentabilidade. A mais recente terminou no dia 9 após 530 ciclos/525 ticks, saúde 0, fome/sede 100, sem consumo, com cinco respostas `action_not_available`. Os bancos temporários foram descartados. Isto não conta como campanha bem-sucedida de sete dias.
- Revisão independente focada do orçamento, relógio e política: **APROVADO COM RESSALVAS**, sem defeito funcional concreto; ressalva que o provider offline é garantido pela composição do runtime, não por imutabilidade contra alteração interna em processo. Não cobriu V1 integral, campanha, renderer ou interface gráfica.
- Revisão independente complementar de A*, waypoints, ações de necessidade crítica e retorno a locais lembrados: **APROVADO COM RESSALVAS**, sem novos achados concretos; observou que locais lembrados podem ser antigos, mas caminho e estoque são revalidados antes de mover/consumir. Campanha diagnóstica de 120 ciclos após a melhoria da memória ainda não consumiu recursos: dia virtual 3, saúde 92, fome 82,7, sede 100; havia um local alimentar lembrado, mas nenhum approach de memória foi escolhido. Assim, a melhoria unitária está coberta por teste, porém seu efeito integrado continua pendente.
- Nenhum provider externo foi chamado; nenhum banco histórico recebeu escrita. A missão continua PARCIAL/NÃO APTO. Próximo trabalho: corrigir descoberta e uso reativo de recursos sem revelar conhecimento global, depois completar ecossistema/clima/sono/abrigos, limites restantes e integração gráfica persistente.

### Continuação — waypoint de memória dentro do alcance — 2026-12-02

- A investigação de percepção da `food-berries-01` confirmou: no anchor (17,35; 2,0), virada para leste, o arbusto a oeste fica fora do campo visual; em distância inferior ao alcance e com orientação de aproximação, a entidade torna-se visível e `eat` é disponibilizado. O critério de hidratação não foi reaberto.
- `SimulationWorld.remembered_approach_waypoint` termina a aproximação a 1,49 m da posição lembrada e só emite waypoint quando a progressão é válida e `_approach_step` encontra deslocamento caminhável. O orquestrador usa a função e publica alcance/posição por memória já conhecida; o executor continua revalidando o passo. `OfflinePolicyProvider` evita plano calculado a partir de distância nula/não finita. Runtime para sem reservar nova inferência após incapacidade.
- Teste integrado da chegada a `food-berries-01`: orientação leste, fonte visível, ação eat disponível no alcance; teste de desvio de obstáculo confirma o executor usando o waypoint A* retornado, sem atravessar o segmento bloqueado. Foco runtime/memória e detour: 12 testes direcionados aprovados. A campanha limitada a 600 ciclos confirma 5 consumos de alimento, mas termina no dia virtual 9 por incapacidade, sem hidratação. V01 continua pendente.
- Suíte integral `brain/`: **453 passed, 2.405 warnings**. `compileall`, `pip check` e `git diff --check` passaram após patch final. Godot gráfico/headless não executado. Revisão independente estática final **APROVADO**; não executou testes.
- Arquivos temporários de diagnóstico removidos; somente o SQLite temporário foi usado. Nenhuma chamada externa/NVIDIA; nenhum banco histórico escrito. Próximo passo: executar checks de qualidade, confirmar revisão, continuar descoberta/exploração de água e campanha reativa; missão PARCIAL/NÃO APTO.

### Continuação — campanha reativa e resposta a dados parciais — 2026-12-02

- Instrumentação descartável confirmou que a localização alimentar chega à memória espacial, mas o contexto pode omitir a entrada de `remembered_places_outside_current_perception` quando o objeto está sendo tratado pela percepção atual. As opções de aproximação de memória passaram a carregar `memory_kind`; o provider offline usa essa classificação apenas em um waypoint já emitido pelo orquestrador, sem receber o manifesto ou coordenadas ocultas.
- Corrigido `OfflinePolicyProvider` para não calcular um plano de aproximação/consumo quando distância, alcance ou passo não são números finitos. Nesse caso usa somente a aproximação autoritativa disponível e aguarda nova percepção; evita `TypeError` para `distance_m: null` e não presume distância.
- O runtime persistente agora para com `stop_reason=incapacitated` antes de reservar novo ciclo ou inferência quando a fisiologia autoritativa declara incapacidade. Teste confirma que ambos os ledgers permanecem inalterados.
- Campanha V2 descartável limitada a 600 ciclos: terminou no dia virtual 9, saúde 0, sem eat/drink. O agente produziu 61 decisões de aproximação com referência de memória e alcançou a coordenada do arbusto, porém não chegou a consumi-lo antes da incapacidade; a meta de sete dias sustentáveis continua **PENDENTE**. O teste foi feito em sessão SQLite temporária; nenhuma tentativa externa.
- Teste focado do runtime: **25 passed**. Suíte completa em `brain/`: **451 passed, 2.396 warnings**. `compileall`, `pip check` e `git diff --check` passaram. A revisão independente complementar foi solicitada e ainda não concluiu na hora deste registro.
- Godot headless/gráfico não foi repetido nesta continuação. Nenhum provider NVIDIA ou externo foi chamado; bancos e memórias históricas permaneceram intocados.

### Atualização de continuidade — integração gráfica e limite de contexto — 2026-12-02

- Campanha r9 preservada em `artifacts/project-vulpes/campaign-scan-r9-2026-12-02.json`: 503 ciclos/502 ticks, 441,95 m, 27 células de 10 m exploradas, cinco `eat`, nenhuma água, incapacidade no dia virtual 9 (saúde 0, fome/sede 100). O resultado da política offline não é tratado como falha automática da cognição LLM. Não foram repetidas campanhas.
- Corrigida regressão de contexto introduzida pelo crescimento das opções de scan/exploração. Sob pressão do limite, o prompt reduz primeiro ações indisponíveis, scans redundantes e waypoints exploratórios secundários; também remove a transição biológica duplicada do evento quando o resultado autoritativo continua presente. Todas as ações restantes disponíveis, o evento `resource.consumed` e resultados confirmados continuam preservados. Testes adicionados em `brain/tests/test_cognition.py`.
- Launcher `brain/run_world_010.py` passa sessão/porta como argumentos do processo Godot; `SimulationWorld3D.gd` conecta automaticamente no startup. O modo `existence-real` agora tem recusa explícita coberta por teste; não carrega credenciais nem ativa fallback.
- Smoke gráfico real com backend local/offline e SQLite descartável `artifacts/project-vulpes/continue-r10-gui.sqlite3`: snapshot sincronizado, uma ação `approach` deslocou Python/Godot de (0,0) para (3,0), heading/yaw reconciliados, animação Walk e relógio avançaram 3 s simulados. Reinício/retomada do mesmo session ID restaurou (3,0) e 3 s sem ação automática; uma segunda ação deslocou para (6,0) e 6 s. Screenshot foi inspecionado na janela Godot pelo CUA, mas não salvo em PNG no repositório. A cena SimulationWorld3D também carregou headless.
- r9 e campanhas anteriores permanecem registradas; não se declarou sobrevivência. O smoke gráfico comprova somente inicialização, snapshot, movimento, relógio e retomada básica, não fisiologia/consumo prolongado nem pausa/controles visuais completos.
- Verificação final: **466 passed, 2.441 warnings** na suíte `brain/`; `compileall`, `pip check`, Godot 4.4 headless e `git diff --check` aprovados. O primeiro resultado completo foi 450 passed/13 falhas; correção focalizada do prompt eliminou as falhas sem remover testes.
- Revisão independente não ocorreu: `multi_agent_v1` recusou nova thread por limite de agentes ativos. Provider real continua bloqueado: runtime persistente aceita somente provider offline e não existe ledger persistente de tokens/custo/tempo nem autorização operacional específica integrada. Zero chamadas NVIDIA.
- Estado V1: **PARCIAL / NÃO APTO**. Pendentes incluem cognição real autorizada, campanha offline sustentável (usada só para infraestrutura), planos/scheduler e executor contínuos mais amplos, sono, clima, regeneração, abrigo, memória em escala e observatório/controles completos.

### Checkpoint mais recente — integração do provider supervisionado — 2026-12-02

- Integração NIM persistente supervisionada: migration SQLite 20, escopo de operação vinculado à existência/modelo/endpoint/cotas, autorização local TTY de uso único, reservas pré-transporte, contabilização conservadora sem retry/refund, limite de tempo simulado e real, slots de ação, contagem de falhas, lock de SO, invalidade no restart e comandos de pausa/retomada/cancelamento no launcher. Estado de provider: APIs e transporte NIM foram testados apenas com `httpx.MockTransport`; nenhum NIM externo executado.
- Testes: suite `brain/` **473 passed, 2.468 warnings**. `compileall`, `pip check`, Godot 4.4 headless e `git diff --check` passaram. Novos testes cobrem autorização TTY ausente, restart, limite de tempo simulado, limite de tokens, falha sem refund e mutex.
- Smoke do launcher offline em banco descartável completou três ciclos. Renderer iniciou, mas a janela dessa execução não apareceu na enumeração CUA; integração visual atual segue **EM IMPLEMENTAÇÃO**, apesar da evidência gráfica anterior permanecer válida para o fluxo offline anterior.
- Revisão independente não obtida por limite de threads ativos. Nenhuma chamada NVIDIA/crédito; bancos históricos não utilizados. r9 segue incapacitante e não se declara sobrevivência offline.
- Próxima continuidade: validar a nova janela/snapshot do launcher em execução gráfica quando disponível; obter revisão independente; continuar os itens ainda PENDENTE/EM IMPLEMENTAÇÃO desta checklist, sem iniciar modo real até autorização pessoal específica.
- O estado global segue **PARCIAL / NÃO APTO**; modo real está implementado e testado offline, mas não foi executado com NIM e aguarda autorização específica do operador.

### Incidente da primeira operação real — 2026-12-02

- **VALIDADO (diagnóstico):** cinco chamadas foram reservadas. Todas terminaram `finish_reason=stop`; tentativas 3–5 foram rejeitadas por `observe` com `target.heading_degrees`, campo inválido. O conteúdo bruto e os detalhes de validação das tentativas 1–2 não estão no banco, portanto a causa delas é indeterminada. Nenhuma ação foi executada.
- **VALIDADO (integridade):** mesmo banco/session, spawn `(0,0)`, tick 0, dia 1 08:00, fisiologia inicial, recursos intactos. Duas hipóteses pendentes; plano encerrado/interrompido com zero etapas. SHA256 do banco original e sua cópia de análise coincide: `C130322D72E6243C50F3FD3554AA40BF702D2CF7059B7BE7BAA69C08D4B76A82`.
- **VALIDADO (correção offline):** parsing distingue truncamento/JSON vazio/malformado/campos ausentes; estrutura de scan explicitada; ação é validada contra o schema específico antes do executor; ledger de novas operações marca resposta semanticamente inválida sem reembolsar reserva; sequência de falhas é delimitada ao operation ID corrente. A operação anterior e suas linhas não foram alteradas.
- **VALIDADO:** 479 testes, rede protegida; `compileall`, `pip check`, `git diff --check`. Revisão independente estática sem defeito concreto, mas sem execução de testes pelo revisor.
- Próximo passo permitido: operador pode, quando desejar, recuperar a mesma sessão, preparar um novo operation ID e revisar/autorizar pessoalmente o escopo. Nenhuma autorização foi criada nesta correção. V1 global continua **PARCIAL / NÃO APTO**.

### Verificação final da continuação — 2026-12-02

- Reexecução direcionada de provider + launcher: **9 passed**. Suíte completa `brain/`: **473 passed, 2.468 warnings**. `compileall`, `pip check` e `git diff --check` passaram.
- A confirmação do operador foi exercitada por TTY falso dentro do teste HTTP; o transporte NIM foi substituído por `httpx.MockTransport`. Nenhuma chave real foi carregada e nenhum pedido externo foi realizado.
- Godot headless não pôde ser repetido nesta verificação porque o executável não está disponível no caminho esperado nem no PATH. A conexão gráfica do smoke mais recente continua sem confirmação visual; capturas históricas são evidência de versões anteriores, não desta integração.
- Revisão independente não obtida: limite de threads ativos. O estado geral permanece **PARCIAL / NÃO APTO**. O modo real está protegido e testado com transporte simulado, mas não houve teste de endpoint/credencial real. A campanha offline r9 permanece malsucedida e é reportada separadamente, sem ser usada isoladamente como impedimento da preparação do provider real.

### Incidente da segunda operação real — 2026-12-03

- **VALIDADO (diagnóstico):** operação 3ba281953c1c461ca11165a54021c46d fez nove transportes reais sob autorização pessoal do operador. Nenhum retorno teve inish_reason=length; houve sete respostas parseáveis/aceitas e duas respostas InvalidJSON terminadas em stop. O banco não preserva corpo bruto, reasoning ou prompt completo, então a sintaxe exata dos dois JSON malformados e a causa do target exploration-front rejeitado como ActionNotAvailable não podem ser determinadas retrospectivamente.
- **VALIDADO (limite):** antes de uma décima chamada, a reserva conservadora excederia o saldo de tokens. O limite de tokens interrompeu a operação; chamadas reservadas 9/30, tokens reservados 117.431/120.000, tokens reportados 42.207/120.000, 27,69 s, dez slots de ação reservados. Não houve transporte para a chamada bloqueada.
- **VALIDADO (efeitos):** seis ações autoritativas/avanços temporais; posição (≈0, −3), tick 6, dia 1 às 08:02:33, physiology v2 íntegra; fontes de água 8 cada, alimentos 5 cada. Sem descobertas ou consumo. O plano ficou interrompido; memórias e ajustes de perfil registrados correspondem a eventos anteriores. A transação SQLite revertida foi a reserva negada e preservou a atomicidade.
- **CORRIGIDO E VALIDADO OFFLINE:** reserva negada agora tem diagnóstico próprio udget_exhausted, limpa metadados obsoletos, não gera fallback wait nem é classificada como erro do provider. Duplicidade de cycle ID é detectada antes da inserção. Suíte rain/: **480 passed, 2.531 warnings**; compileall e pip check passaram. git diff --check passou sem erros; apenas avisos Git de normalização LF/CRLF.
- **Revisão independente:** APROVADO COM RESSALVAS por inspeção estática do store, wrapper, orquestrador, loop persistente e teste. Revisor não tinha pytest; portanto não executou testes independentemente.
- O ledger e os registros da operação autorizada não foram editados. Não houve chamada adicional durante a análise/correção. A operação terminou limit_reached; retomá-la exige preparar e autorizar um novo operation ID pessoalmente. O estado geral V1.0 continua **PARCIAL / NÃO APTO**.

### Continuação — existência contínua e Observatório Cognitivo — 2026-12-03

| Requisito | Estado | Evidência / limite |
|---|---|---|
| Não encerrar permanentemente a existência ao atingir saúde zero; estados fisiológicos explícitos | VALIDADO | Contrato v3 e FSM em `brain/app/simulation/continuous_life.py`; regressões históricas v1/v2 preservadas; testes de transição passaram. |
| Colapso temporário, ausência de ações voluntárias/inferências, relógio e ambiente por transições autoritativas | VALIDADO | Runtime persistente integra avanço limitado sem provider, sem movimentação, transação de checkpoint/relógio/evento; coberto por testes do runtime. |
| Recuperação emergencial gradual, limitada e com estabilização | VALIDADO | Até quatro horas virtuais, sem consumo inventado ou restauração instantânea; parâmetros artificiais documentados no relatório complementar. |
| Persistir recuperação/idempotência e retomar sem avançar offline | VALIDADO | Checkpoint guarda estado e IDs processados; teste rejeita ID repetido com sequence nova, inclusive após intervalo; runtime teste registra retorno às 10:00 após quatro horas virtuais. |
| Godot representar estado de vida autoritativo | IMPLEMENTADO | Adaptadores consomem snapshot/evento e escolhem clipe existente. Cena headless carregada; captura válida da pose em viewport gráfico atual não obtida. |
| Observatório com estado, intenções, memórias, descobertas, diário e perfil | IMPLEMENTADO | HTML local + API somente leitura; testes verificam ausência de contexto do provider/inventário global e launcher smoke abriu a interface. Visualização funcional atual observada por árvore de acessibilidade, sem captura PNG confiável. |
| Diferenciar intenção declarada, ação solicitada e resultado autoritativo; não expor CoT nem criar chamadas | VALIDADO | Renderização classifica categorias; API filtra contexto do provider; testes e inspeção de implementação. |
| Fluxo gráfico integrado backend/Godot/Observatório | IMPLEMENTADO; VALIDAÇÃO VISUAL ATUAL PENDENTE | Runtime e launcher funcionam offline; nesta validação o CUA não associou a captura ao viewport Godot, então sincronização visual não recebeu confirmação. |
| Privacidade do Observatório local | VALIDADO | Token efêmero do launcher obrigatório para API e WebSocket; Session ID isolado não basta; testes de negação e autorização passaram. |
| Suíte e verificações de entrega | VALIDADO | 496 testes, compileall, pip check, git diff --check e Godot headless aprovados; 2.540 warnings de dependências/testes reportados. |
| Revisão independente após correções | VALIDADO (estática) | Testador confirmou os quatro achados corrigidos e os headers privados. Não executou pytest; testes runtime foram executados pelo agente principal. |

Relatório complementar: [existência contínua e Observatório](project-vulpes-v1-continuous-observatory.md). V1.0 permanece **PARCIAL / NÃO APTO** até fechar captura visual do runtime atual, revisão independente e requisitos prolongados restantes do checklist. Nenhuma chamada real NVIDIA foi realizada; existência real histórica e ledger não foram alterados.

### Observação, segurança e migração V3 — 2026-12-03

| Requisito | Estado | Evidência / limite |
|---|---|---|
| Token efêmero do launcher para API/WebSocket do Observatório; Session ID isolado não autoriza acesso | VALIDADO | Testes de bearer ausente/válido; middleware também protege POST /v1/existences; loopback. |
| Snapshot mantém eventos publicados durante sua leitura | VALIDADO | Teste intercala evento e verifica sequência maior que a fronteira. Revisor sugere corrida ponta a ponta via WebSocket. |
| Painel prioriza intenção/atividade e separa declaração de resultado | IMPLEMENTADO | HTML passou suíte; renderização dessa revisão final não foi inspecionada. |
| Runtime backend + Observatory offline | VALIDADO COM RESSALVAS | UI vista em navegador; runtime descartável avançou 25 ciclos. Captura não arquivada; viewport Godot não identificado de modo confiável. |
| Recuperação fisiológica sincronizada visualmente no Godot | PENDENTE | FSM e recuperação passaram testes/headless; sem evidência gráfica confiável. |
| Migração da existência V2→V3 | VALIDADO EM CÓPIA; ORIGEM NÃO MIGRADA | Cópia conserva estado/ledger. Origem real sem ações offline e sem migração. |
| Eficiência do ledger, contexto e planos | VALIDADO EM CÓDIGO/TESTES; EVIDÊNCIA REAL PENDENTE | Reserva antes do transporte; contexto limitado a 12.000 caracteres; plano ativo executa passos válidos sem nova inferência. |
| Testes e revisão independente | VALIDADO | 66 direcionados, 501 suíte completa. Revisão estática aprovou duas correções; não executou testes nem revisou a corrida WebSocket de ponta a ponta. |

| Regressão HTTP 401 no launcher offline/real | VALIDADO | Bearer efêmero incluído no POST de criação nos dois modos; o middleware segue exigindo autenticação. Fluxo PowerShell solicitado concluiu 100 ciclos; 502 testes passaram. |
| Atualização do Cognitive Observatory no fluxo manual | VALIDADO | UI renderizada informou Connected, session c19731f1cba64b06b0206d4d4a7abc70, tick 100, objetivo, relato e approach/succeeded. |
| Atualização do viewport Godot no fluxo manual | PENDENTE | Processo Godot 4.4 foi lançado pelo launcher, mas ferramenta de captura não identificou com confiança seu viewport; não declarar inspeção visual do mundo. |

### Cognitive Observatory nativo — integração gráfica

| Requisito | Estado | Evidência / limite |
|---|---|---|
| Janela Godot com mundo 3D, raposa e painel cognitivo nativo | VALIDADO | Launcher offline gráfico, 1024×600, sessão `ccb23a6b5eb24f9788a83d1f7ce1fa2f`; 8 ações e recuperação da mesma sessão com mais 2. |
| Indicadores, intenção, plano, cinco abas, modo offline e horário autoritativo | VALIDADO | Observação ao vivo via CUA; F9–F13 percorrem as abas. Eventos/diário formatados sem CoT ou informação global. |
| Agrupamento de deslocamentos no fluxo e diário | VALIDADO | Fluxo reduziu dez deslocamentos contíguos a um grupo; dados subjacentes permanecem completos. |
| Reconciliação Godot após snapshot e reconexão | VALIDADO | Estado F3 apresentou sync espacial/temporal e divergência vazia; sessão recuperada com o mesmo ID em DB descartável. |
| Botões com clique de mouse e múltiplas resoluções | PENDENTE | Wiring dos sinais está coberto; automação de clique não produziu mudança conclusiva. Só 1024×600 inspecionada. |
| Capturas PNG arquivadas das seis telas | PENDENTE | As seis telas foram inspecionadas visualmente; screenshots do CUA não foram gravados como arquivos no repo. |
| Colapso/recuperação em viewport integrado | PENDENTE | Cobertura existente de contrato/headless; sem demonstração gráfica nesta sessão. |
| Revisão independente das correções do Observatório | VALIDADO COM RESSALVAS | Testador confirmou estáticamente payload.action.kind, diário, eventos e conexão manual. Não executou testes; apontou falta de teste dos atalhos e conexão manual. Teste agora cobre F9–F13; conexão manual segue sem teste dedicado. |
| Regressões | VALIDADO | Baseline e suíte final: 502 passed, 2.558 warnings. Launcher targeted 15 passed; diário 3 passed; testes Godot do painel/adapter passaram; compileall, pip check, headless e diff check passaram. |

Relatório: [Cognitive Observatory nativo](project-vulpes-v1-native-observatory.md). Evidência gráfica de smoke não equivale à validação das resoluções, clique, colapso fisiológico ou a todos os requisitos prolongados da V1.0. Sem chamadas NVIDIA; dados históricos preservados.

### Refinamento visual do Observatório — 2026-12-03

| Requisito | Estado | Evidência / limite |
|---|---|---|
| Theme personalizado e hierarquia visual nativa | VALIDADO (renderização integrada observada) | Theme próprio aplicado a painel, abas, botões, barras e toolbar; sessão offline Godot 4.4 observada em 1024×600. |
| Compactação do fluxo cognitivo sem alterar eventos | VALIDADO | Teste agrupa decisões adjacentes idênticas e mantém contagem; runtime mostrou 12 decisões agrupadas e resultado agregado após 18 ciclos. |
| Campos opcionais e valores nulos não vazam como `<null>` | VALIDADO | Regressão verifica intenção, objetivo e atividade nulos; Godot 4.4 headless passou. |
| Eventos atrasados não substituem snapshot mais recente | VALIDADO; REVISÃO ESTÁTICA APROVADA COM RESSALVA | Sequência do adapter é anexada apenas à cópia apresentada ao Observatório; painel ignora sequência antiga. Teste cobre evento 19 após snapshot 20. Fallback por `cycle_id` se snapshot/evento não trouxer sequência. |
| Painel cabe em viewports estreitas | VALIDADO GEOMETRICAMENTE | Teste em 280/320 px e 1280/1600/1920 px; viewport estreita pode ter proporção de painel maior por limite físico, sem sair da tela. |
| Smoke gráfico offline após refinamento | VALIDADO COM RESSALVA | 18 ciclos, movimento e sincronização vistos ao vivo; automação foi encerrada após entrada manual detectada. Não foi possível salvar as capturas finais desta rodada. |
| Cinco telas PNG da versão refinada e interação por mouse | PENDENTE | Screenshot CUA anterior à última correção permanece preservado, mas não comprova a versão atual; clique não foi testado nesta rodada. |
| Regressões Godot e diff | VALIDADO | `test_cognitive_observatory_tabs.gd`, `test_live_adapter_event_routing.gd`, cena principal headless e `git diff --check` passaram. |

Relatório atualizado: [Cognitive Observatory nativo](project-vulpes-v1-native-observatory.md). Não houve chamadas NVIDIA, mudança no backend ou acesso ao banco real.

### Evolução cognitiva — 2026-12-04

| Requisito | Estado | Evidência | Limitação |
|---|---|---|---|
| Reserva e reconciliação de tokens | VALIDADO | Testes do ledger; teto reportado em excesso fecha a operação antes da ação | Nenhum tráfego real; custo faturado não foi medido |
| Contexto cognitivo conciso | VALIDADO | Episódios operacionais permanecem no SQLite e são excluídos do contexto repetitivo; hipóteses e descobertas continuam disponíveis | Sem benchmark com provider real |
| Plano multi-ação sem inferência por etapa | VALIDADO | Duas ações usando uma inferência, com retomada entre etapas; etapa retomada usou zero chamadas | Validação mock, não avaliação de estratégia real |
| Intenção, objetivo, plano, ação e resultado distintos | VALIDADO | Campos no ciclo/snapshot e apresentação no Observatório; política offline não fabrica intenção | Sem inspeção gráfica nova nesta etapa |
| Personalidade baseada em evidências independentes | VALIDADO | Aproximações repetidas não alteram persistência; planos multi-ação concluídos exigem concordância | Amostra experimental pequena |
| Fisiologia V3 por movimento | VALIDADO | Energia reduzida, evento fisiológico persistido, checkpoint e retomada consistentes | Sem campanha prolongada |
| Horário virtual de eventos novos | IMPLEMENTADO | Ciclos/eventos usam snapshot temporal autoritativo quando disponível | Sem preencher horários históricos ausentes; não inspecionado graficamente nesta etapa |
| Migração V2→V3 da existência real | PENDENTE | Ferramenta copy-only e procedimento documentados | Não executada; requer autorização para copiar/migrar o banco real |
| Validação visual integrada atual | PENDENTE | Godot headless aprovado | Sem sessão gráfica/captura nesta tarefa |
| Cognição real | PENDENTE | Provider permanece protegido por autorização e orçamento | Zero chamadas NVIDIA; próxima operação exige autorização pessoal específica |

Suíte completa após correção da compatibilidade E-003: 507 passed / 2.603 warnings. `compileall`, `pip check` e Godot 4.4 headless passaram. Relatório: [evolução cognitiva](project-vulpes-v1-cognitive-evolution-2026-12-04.md). V1.0 continua parcial.
