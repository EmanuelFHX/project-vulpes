# Roadmap documentado

## V1.0 — controles de observação — 2026-12-07

Cursor visível por padrão e captura limitada a RMB sobre o mundo; botões, abas e scroll da UI permanecem sem captura, Esc/soltura/troca de câmera liberam. Toggle opcional acelera o repouso a 10× sem saltos: plano continua em passos <=60 s persistidos e retorna à escala do operador ao concluir. A UI explicita elapsed/máximo, energia/alvo e velocidade; planos legados sem baseline não recebem percentagem inventada. Regressões de modo/event echo foram corrigidas e cobertas; clique gráfico manual continua pendente por indisponibilidade do controle de desktop. Sem ação no banco real, zero NVIDIA. Ver [relatório](../project-vulpes-v1-observation-controls-2026-12-07.md).

## V1.0 — progressão gradual do repouso — 2026-12-07

Repouso estratégico V3 avança em commits autoritativos persistidos de até 60 s, coordenando relógio, fisiologia e checkpoint, sem novas inferências/slots por intervalo. Pausa, encerramento/reabertura e retomada foram demonstrados em DB descartável; equivalência fisiológica 1h vs 60×60s passou. Godot observado no repouso e na transição 18:59→19:01; taxa medida na escala 1× ~11,8 s virtuais/s contra alvo 12. 547 testes passaram. Revisão independente aprovada com ressalvas; sono continua pendente. Zero NVIDIA e banco real preservado. Relatório: [ritmo temporal natural](../project-vulpes-v1-natural-time-2026-12-07.md).

## V1.0 — ritmo temporal natural — registro inicial, granularidade horária supersedida — 2026-12-07

Relato histórico: operação 7 e escalas estão diagnosticadas no relatório; a validação inicial ainda tinha descanso horário e não tinha prova gráfica contínua. A continuação acima supersede essas limitações. V1.0 permanece parcial.

## V1.0 — timeout do provider real — 2026-12-07

Operação 6 diagnosticada sem reexecução: duas esperas alcançaram ~60 s; telemetria antiga não registrou classe/fase nem uso e a terceira tentativa foi interrompida pelo operador. Timeout configurable e autenticado no escopo, prazo externo limitado, reserva desconhecida mantida e estado da inferência exposto no Observatório. Falha do provider agora termina a operação persistente após um ciclo, sem nova reserva cognitiva automática. Suíte completa: 541 passed; testes Godot headless, compileall, pip check e diff check passaram. Revisão independente aprovou a correção com ressalva de sanitização de result_error. Ver [relatório](../project-vulpes-v1-provider-timeout-2026-12-07.md). Nenhuma chamada NVIDIA; V1.0 parcial.

## V1.0 — reprodução visual da movimentação — 2026-12-07

Integração gráfica offline reproduz rotas autoritativas segmento a segmento; snapshots periódicos não apagam a fila durante operação normal. Fila limitada com reconciliação explícita em sobrecarga; controles de apresentação 0,5×–2× sem alterar o relógio. Relatório registra 30 ciclos e amostras gráficas reais. Suíte: 535 passed; testes Godot relevantes, compileall, pip check e diff check passaram. Operação real 5: direção 180° rejeitada porque a única direção exploratória autorizada era 225°; encerramento por limite de tempo simulado, pois rest de 1h excedia saldo por 18 s. Limites restantes: não há clipe deitado, não se validou colisão com cada elemento decorativo nem colapso/recuperação em GUI; vídeo não produzido (ffmpeg indisponível). Banco real preservado e nenhuma inferência real nesta correção. V1.0 permanece parcial. Ver [relatório](../project-vulpes-v1-natural-movement-2026-12-07.md) e [checklist](../project-vulpes-v1-implementation-checklist.md).

## V1.0 — confiabilidade estratégica (atualização 2026-12-06)

A operação real 4 executou dois planos de três observações (6 ações em 4 inferências), sem descobertas porque o alvo funcional mais próximo ficava a 18,06 m (sensor 8 m). O contrato estratégico compacto e exploração em três aproximações limitadas foram validados em SQLite descartável: percepção inicialmente vazia, rumo autorizado, A*, percepção atualizada ao alcançar a fruta. Rumo explícito não autorizado é rejeitado; rumo frontal autorizado corresponde à ação frontal. Diagnósticos sanitizados e teste Godot headless também cobertos. Banco V3 original somente leitura, integrity_check `ok`; suíte completa 534 passed, 2.657 warnings; nenhuma nova chamada real. V1.0 parcial. Ver [relatório](../project-vulpes-v1-cognitive-reliability-2026-12-06.md) e [checklist](../project-vulpes-v1-implementation-checklist.md).

## Confiabilidade cognitiva — 2026-12-06

A terceira operação real foi diagnosticada sem reexecução: cinco JSONs completos tinham etapas planas incompatíveis com `ProposedPlanStep.action`, por ambiguidade entre prompt e parser. Normalização compatível, diagnóstico legível no Observatório e testes mock implementados. Validação final: 516 testes Python, compileall, pip check, diff check e Godot headless aprovados. Structured output para o endpoint/modelo específicos continua não confirmado e não foi habilitado. A operação encerrada exige novo escopo e autorização pessoal; nenhum tráfego NVIDIA nesta correção. Ver [relatório](../project-vulpes-v1-cognitive-reliability-2026-12-06.md) e [checklist V1.0](../project-vulpes-v1-implementation-checklist.md). V1.0 parcial.

## Evolução cognitiva — 2026-12-04

Eficiência de reserva/ledger, contexto estratégico e fisiologia V3 corrigidos e testados. Suíte integral: **507 passed, 2.603 warnings**; compileall, pip check e Godot headless passaram. Plano mock de duas ações usou uma inferência e retomou sem inferência elementar. Existência real preservada; zero chamadas NVIDIA. Migração V2→V3 da origem real, smoke gráfico desta mudança e experiência real continuam pendentes. Consulte [relatório](../project-vulpes-v1-cognitive-evolution-2026-12-04.md) e [checklist](../project-vulpes-v1-implementation-checklist.md). V1.0 parcial.

## Atualização — Observatório nativo Godot — 2026-12-03

Experiência principal do Observatório integrada ao viewer nativo. Smoke gráfico offline fez 8 ações e retomou a mesma sessão descartável por mais 3, com sync autoritativo e cinco abas visualmente inspecionadas. Suíte: 502 passed/2.558 warnings; revisão estática independente aprovada com ressalva sobre teste da conexão manual (não executou testes). Clique de mouse e múltiplas resoluções não certificados; nenhuma PNG arquivada. Consulte [relatório](../project-vulpes-v1-native-observatory.md) e [checklist V1.0](../project-vulpes-v1-implementation-checklist.md). V1.0 continua parcial.

## Project Vulpes V1.0 — continuação 2026-12-03

Implementado e testado offline: physiology contract v3 de existência contínua (colapso temporário/recuperação) e Observatório Cognitivo local conectado ao runtime persistente. Suíte: 496 passed; Godot headless e smoke de uma ação pelo launcher aprovados. Revisão independente estática confirmou correções, sem rodar testes. Permanecem por fechar: captura visual atual do viewport/pose, campanha prolongada integrada e requisitos V1 pendentes no [checklist](../project-vulpes-v1-implementation-checklist.md). Ver [relatório](../project-vulpes-v1-continuous-observatory.md). Não houve inferência real nem chamada à NVIDIA.

## Atualização pós-operação real supervisionada — 2026-12-03

A segunda operação (`3ba281953c1c461ca11165a54021c46d`) chegou a `limit_reached` por tokens reservados (117.431/120.000), não pelo teto de chamadas/tempo nem por cinco falhas consecutivas. Seis ações foram aplicadas; duas respostas JSON inválidas e uma tentativa de aproximação com alvo não autorizado foram rejeitadas sem efeito. A recusa de reserva era esperada, mas apareceu como erro genérico e reaproveitou metadados antigos. O runtime foi corrigido e passou 480 testes com rede protegida; nenhum novo tráfego NIM foi feito. Próximo uso exige novo escopo/autorização, e ajustar o teto de tokens depende de revisão do operador. Relatório: [segunda operação](../project-vulpes-v1-second-real-operation-diagnosis.md). V1 permanece **PARCIAL / NÃO APTO**; revisão independente desta última correção pendente.

## Atualização de operação real supervisionada — 2026-12-02

A primeira operação real ocorreu e falhou após cinco respostas inválidas/rejeitadas. A causa comprovada nas tentativas 3–5 é `observe` com `heading_degrees` dentro de `target`; tentativas 1–2 não têm conteúdo bruto/diagnóstico suficiente. Não houve avanço do mundo nem consumo de recursos. A correção de prompt/validação, classificação de respostas e escopo de falhas por nova operação está implementada e passou **479 testes** com proteção de rede. A operação antiga permanece encerrada e seu ledger não foi reescrito. Nova operação só após revisão pessoal de escopo e autorização TTY. V1 geral continua **PARCIAL / NÃO APTO**. Evidência: [diagnóstico](../project-vulpes-v1-first-real-operation-diagnosis.md).

## PROJECT VULPES V1.0 — execução consolidada parcial — 2026-12-02 (checkpoint mais recente)

Checkpoint (2026-12-02): integração NIM do runtime persistente permanece validada apenas com `MockTransport`, sem tráfego externo. Suíte: **473 passed, 2.468 warnings**. Godot 4.4 foi encontrado no caminho padrão do launcher; smoke gráfico offline atual confirmou snapshot, sincronização, movimento, animação, relógio, fisiologia e retomada explícita da mesma existência. Banco separado de primeira existência V2 às 08:00 está preparado sem autorização ou ação. Orçamento proposto: 30 chamadas, 120.000 tokens, 1.800 s reais, 43.200 s simulados, 30 slots de ação. Revisão independente indisponível por limite de threads; NIM remoto não testado, pausa/retomada por tecla não exercitada. r9 não comprovou sobrevivência, o que não impede preparo do provider. V1 geral **PARCIAL / NÃO APTO**; existência real segue sem autorização pessoal. Consulte [provider](../project-vulpes-v1-real-provider.md) e [checklist V1.0](../project-vulpes-v1-implementation-checklist.md).

### Registro anterior preservado

Continuação em 2026-12-02 integrou o contrato experimental `biology_v2` ao relógio autoritativo, resultado da ação e checkpoint versionado; o runtime persistente cria V2 sob identidade ambiental própria e detecta o modelo no resume. V1 permanece default. Testes focados: **127 passed**; suite integral: **439 passed, 2.306 warnings**. A fisiologia V2 não é biologicamente validada. Ainda faltam ecossistema dinâmico, sono/clima/abrigos, critérios executáveis, limites completos, campanha offline de sete dias, Godot gráfico e revisão independente integral. A missão continua **em andamento / NÃO APTO**. Checkpoint: [checklist persistente](../project-vulpes-v1-implementation-checklist.md).

Progresso requisito a requisito e arquivos de continuidade: [checklist V1.0](../project-vulpes-v1-implementation-checklist.md).

A implementação integrada permanece **em andamento**. Schema SQLite v18 adiciona estados terminais `failed` e `cancelled`; a API e o runtime permitem cancelar plano ativo, interrompendo primeiro a execução em curso e persistindo o cancelamento. Retomada e migração desde schema 15 são cobertas por testes. Testes focados: **57 passed**; suíte integral: **415 passed, 2.261 warnings**. Revisão independente desta última mudança indisponível por limite de threads. Critérios de plano ainda são descritivos, sem predicados estruturados; fisiologia V2, ecossistema dinâmico, controles completos de orçamento, Godot gráfico e campanha de sete dias continuam pendentes. Nenhuma inferência real foi autorizada ou executada. Detalhes: [PROJECT VULPES V1.0](../project-vulpes-v1-artificial-life.md) e [checklist](../project-vulpes-v1-implementation-checklist.md). Missão permanece **NÃO APTO**.

## Atualização RAP-WORLD-010 — 2026-12-02

RAP-WORLD-010 entregue como estabilização operacional: launcher local para demo e mock offline limitado, instruções reproduzíveis e cleanup dos processos iniciados. Smoke verificou inicialização do backend e criação de sessão; o viewer não foi conectado e nenhum ciclo foi executado. Teste focal do launcher: 7 passed; suíte completa: 367 passed; regressões headless 007E A–D e 008–009E.2 aprovadas; revisão independente sem problemas concretos. Benchmark 009F reaproveitado; nova captura seria contaminada pelos processos gráficos preexistentes. Limitações e comandos em [relatório operacional](../rap-world-010-estabilizacao-operacional.md). Não há próxima RAP autorizada por este registro.

## Atualização RAP-WORLD-009E.1A — 2026-12-01

Refinamento espacial concluído como proposta, sem cadastro funcional: [relatório 009E.1A](../rap-world-009e1a-refinamento-espacial.md). 20 candidatos têm posições e associação descritas; 19 conectam à componente da clareira pela grade v2. `rock-shelter-02` permanece na margem leste isolada pelo rio. Quatro berries são instâncias temporárias da bancada, não do bake principal. Capturas reais e validadores Godot/Python passaram; revisão independente estática aprovada com ressalvas. Aguardar decisão conjunta sobre itens, quantidades, âncoras, água e identidade do conteúdo. Não iniciar RAP-WORLD-009E.2 nem 009F.

Este arquivo registra planos e seu estado observado; não cria requisitos, prioridades de produto nem datas.

## Próximos passos mencionados nas fontes

| Linha | Próximo trabalho mencionado | Estado e dependência |
|---|---|---|
| Cognição/memória | E-006 sugere testar recuperação seletiva de memória em cenários controlados e medir composição do contexto local. | Proposta no relatório E-006; não é prova de falha nem autorização para novo experimento real. Começar com mock e protocolo próprio. |
| Mundo visual | RAP-WORLD-008 implementou tecnicamente oito modos de câmera, interfaces de observação e capturas; ver [relatório 008](../rap-world-008-sistema-observacao-cameras.md). | Testes estruturais/funcionais e renderizações passaram. Clique real de mouse e aprovação artística seguem pendentes. A RAP-WORLD-009B adiciona integração espacial v2 e live WebSocket somente leitura; veja [relatório 009B](../rap-world-009b-integracao-espacial-v2.md). |
| Integração 3D | [009A](../rap-world-009a-auditoria-integracao.md), [009A.1](../rap-world-009a1-compatibilizacao-geografica.md), [009A.2](../rap-world-009a2-convencao-espacial.md), [009B](../rap-world-009b-integracao-espacial-v2.md), [009C](../rap-world-009c-representacao-acoes-cognitivas.md) e [009D](../rap-world-009d-sincronizacao-temporal-ambiental.md). | Convenção espacial v1/v2, WebSocket v1 somente leitura e ações visuais mock implementados. A 009D auditou ticks, UTC e relógio atmosférico; não há contrato de hora do dia nem equivalência tick/tempo civil. A interface identifica o horário integrado como visual e não sincronizado. Sincronização autoritativa aguarda decisão arquitetural conjunta; nenhuma etapa posterior iniciada. |
| Segurança/execução | Fluxos reais futuros continuam exigindo autorização específica, limite e viewer/estado observável. | Nenhuma autorização histórica é reutilizável. Consulte [SECURITY](SECURITY.md). |

## Dependências e decisões em aberto

- Avaliação artística humana da consolidação ambiental 007D.1 permanece pendente.
- Revisar artisticamente as capturas 007D.1, 007E e 008 e, se necessário, registrar ajustes autorizados.
- Validar cliques do mouse na interface de câmeras quando o canal gráfico estiver disponível; isso não bloqueia a integração espacial concluída.
- Preservar a revisão artística humana de cenas/capturas, que não é substituída pela validação técnica 009B.
- RAP-WORLD-009C concluiu tecnicamente a representação visual mock das ações; aprovação artística humana ainda pendente. RAP-WORLD-009D concluiu a auditoria e o rótulo visual de não sincronizado; contrato de relógio simulado requer decisão conjunta antes de qualquer alteração no backend ou WebSocket.
- Verificar estado do repositório e das cenas antes de priorizar qualquer item.

Não há cronograma aprovado. Mudanças de ordem ou novas etapas exigem instrução do operador.

## Atualização 2026-11-30

RAP-WORLD-009D.1 concluída tecnicamente: relógio autoritativo orientado por ações e sincronização visual mock; 340 testes Python passaram e regressões Godot 007E–009D.1 passaram. Ver [relatório 009D.1](../rap-world-009d1-relogio-autoritativo.md).

## Atualização RAP-WORLD-009E — 2026-11-30

Infraestrutura visual para registro por ID, snapshots parciais, recursos autoritativos e marcadores de diagnóstico implementada e validada em mocks. Ver [relatório 009E](../rap-world-009e-entidades-recursos-funcionais.md). O manifesto v2 não declara objetos funcionais; recursos de água e alimento pertencem a outro cenário backend e não foram transplantados. Pontos e dados permanentes aguardam decisão conjunta. 009F não iniciada nem autorizada.

## Atualização RAP-WORLD-009E.1 — 2026-12-01

Proposta espacial do Ecossistema Inicial v1 documentada em [009E.1](../rap-world-009e1-ecossistema-inicial-v1.md). 20 IDs candidatos foram estruturados, 14 com referências espaciais e 6 sem posição individual verificável; 13 dos 14 pontos são conectados ao spawn na grade lógica. O abrigo E4 permanece inacessível pela grade e componentes rocha/tronco coincidem com estruturas pai. Nenhuma entidade permanente, geografia, bake, regra ou Environment ID foi alterado. Cadastro e anchors exigem decisões/autorização conjuntas; 009F não iniciada.

## Atualização RAP-WORLD-009E.2 — 2026-12-01

A implementação do bundle com 20 entidades e consumo autoritativo existe. A correção validou visualmente a raposa nas três margens e testou cada fonte via serviço backend offline; o teste mediu água como superfície visual, não collider. Suite Python: 356; compileall, pip check e regressões Godot 007E–009E.2 aprovados. Reordenação em cópia de cena/memória manteve as seis referências e rejeitou instâncias ausentes, deslocadas ou duplicadas. Ver [009E.2](../rap-world-009e2-implementacao-ecossistema-inicial-v1.md). Veredito técnico **APTO COM RESSALVAS NÃO IMPEDITIVAS**: malha aquática sem collider; reinício completo inicia sessão nova e quantidades iniciais, não retomada. Revisão independente não concluída. RAP-WORLD-009F não autorizada/iniciada.


## Atualização RAP-WORLD-009F — 2026-12-01

O [diagnóstico hídrico](../rap-world-009f-diagnostico-hidrico.md) identificou a faixa de escavação do canal além da borda excluída pela máscara de caminhabilidade como causa do desnível dos apoios fluviais. A busca sistemática de 01-12 cobriu o raio de 1,5 m das três fontes: 709 pontos coarse por fonte, refinamento e 72.448 amostras completas de pose/orientação/fase. Nenhuma projeção do focinho caiu dentro da malha aquática; capturas e limites estão no relatório. A busca está concluída; decisão conjunta sobre correções permanentes continua pendente. **RAP-WORLD-009F continua NÃO APTO operacionalmente; RAP-WORLD-010 não iniciada.**

Complemento executado em cinco sessões limitadas com backend local, provider scripted offline, SQLite descartável e Godot por WebSocket v1. Esgotamento de comida e água, as três fontes lógicas, inspeção de `burrow-01`, auditoria sanitizada do contexto, reconexão, câmeras/interfaces e bake descartável 10.009/112 foram verificados. Capturas/JSONs estão em `godot/screenshots/rap-world-009f-supplement/`; matriz atualizada no [relatório 009F](../rap-world-009f-experimento-integrado.md). Veredito **NÃO APTO** permanece: consumo nas três fontes não certifica acesso físico; novos pontos fluviais são apenas candidatos e a melhor amostra do lago não resolveu a diferença corporal. Suíte Python 360 passed, compileall/pip check/diff check e regressões Godot 007E–009E.2 aprovadas. Revisão independente desta complementação não concluída. Texturas GL continuam emitindo erro de leak no encerramento; erros do editor headless não foram isolados. Zero chamadas NVIDIA; RAP-WORLD-010 não iniciada.

### Revisão do critério RAP-WORLD-009F — 2026-12-02

O responsável retirou o contato anatômico exato do focinho com a água dos critérios impeditivos da versão inicial. A hidratação integrada nas três fontes já possuía evidência de consumo autorizado, quantidade, fisiologia, relógio e reconciliação; `drink` agora é representado por `Idle_2_HeadLow` provisoriamente no Godot após evento autoritativo. A busca geométrica negativa permanece no histórico e não foi repetida. Regressão: 360 testes Python; regressões Godot 007E A–D, 008, 009B, 009C, 009D.1 e 009E.2 aprovadas. Capturador de água não suporta headless por textura de viewport nula; nenhuma captura gráfica nova foi produzida. Revisão independente não obtida. Ver [relatório atualizado](../rap-world-009f-experimento-integrado.md): **APTO COM RESSALVAS NÃO IMPEDITIVAS**; contato exato não comprovado e postura é provisória. Zero NVIDIA; RAP-WORLD-010 não iniciada.

Atualização 2026-12-03: segunda operação real terminou por limite de tokens reservado antes do 10º transporte. Diagnóstico e correção offline registrados em docs/project-vulpes-v1-second-real-operation-diagnosis.md; operação encerrada exige novo ID e autorização pessoal. Nenhuma chamada foi feita nesta correção. Revisão independente estática aprovada com ressalva de ambiente sem pytest.

## Atualização V1.0 — experiência de observação — 2026-12-03

Auth local e snapshot corrigidos; 501 testes, compileall, pip check, diff check e Godot headless aprovados. Observatory renderizado e runtime offline avançou 25 ciclos. Viewport Godot e pose de recuperação sem captura confiável; corrida WebSocket ponta a ponta pendente. Migração validada em cópia, origem real preservada. Zero chamadas NVIDIA; V1.0 parcial.
# Continuação V1.0 — observação ao vivo (2026-12-07)

- [x] Contrapressão do viewer no modo ao vivo e modo acelerado opcional.
- [x] Telemetria apenas de fila pelo WebSocket autenticado; sem autorização/ações do cliente.
- [x] Teste gráfico descartável de 9 ciclos e reprodução/drenagem da fila.
- [x] Suíte completa: 538 passed (2.684 warnings); revisão estática independente aprovada com ressalvas sobre telemetria de profundidade declarada pelo viewer.
- [ ] Continuar requisitos restantes da V1.0; operação real segue dependendo de autorização pessoal específica.

\n
