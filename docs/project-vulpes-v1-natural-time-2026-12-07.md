# Project Vulpes V1.0 — ritmo temporal natural

Data: 2026-12-07. Continuação da missão V1.0. Nenhuma operação real foi iniciada nesta alteração.

## Operação real 7 — diagnóstico somente leitura

Banco `artifacts/project-vulpes/real-first-existence-v3-20261204.sqlite3`, operação `c14393a4898f47f0aa860f25952a8b48`, sessão `2f288330db254ae1aef7b54b2a6e9e20`.

O ledger registrou 21 inferências/ciclos reservados, 31 slots de ação, 112.639 tokens, 92,773 s ativos e limite de 12 h virtuais. O horário foi de dia 1, 13:05:51 a dia 2, 00:06:36. A cronologia autoritativa das transições, incluindo continuações de planos sem inferência nova, contém:

| Atividade | Quantidade | Tempo virtual |
|---|---:|---:|
| Descanso | 11 | 11 h |
| Aproximação | 15 | 45 s |
| Observação, investigação, alimentação, hidratação e outras | 0 | 0 |
| **Total** | **26 ações concluídas** | **11 h 00 min 45 s** |

Dez aproximações foram continuações persistidas do plano e não consumiram inferência. As 11 ações de descanso corresponderam a 11 decisões/ciclos e consumiram 11 inferências (52,4% dos 21 ciclos reservados). O avanço médio foi aproximadamente 427 segundos virtuais por segundo real ativo, cerca de 35,6 vezes mais rápido que a escala-alvo 1× (12 s virtuais/s): cada descanso de uma hora era confirmado como uma única transição autoritativa sem contrapressão baseada na duração virtual.

A operação encerrou por `simulation_time_limit`, não por limite de chamadas, tokens ou tempo real. Restavam 59 min 15 s do orçamento virtual de 12 h; a ação seguinte de descanso duraria 1 h e excederia o saldo em **45 s**, sendo recusada antes de iniciar. As quatro respostas inválidas foram registradas separadamente e não avançaram o relógio.

O banco foi aberto em modo somente leitura, `PRAGMA integrity_check=ok`; SHA-256 observado antes da implementação: `5894b25197f978d4e7b8030170ab4fd35bf336cef5b8baea1722f2ed4f0d28c6`.

## Alterações

- O runtime aceita escalas configuráveis: `0,5×` = 6 s virtuais/s (um dia em 4 h); `1×` = 12 s/s (2 h); `2×` = 24 s/s (1 h); `5×` = 60 s/s (24 min); `10×` = 120 s/s (12 min). A escala é configuração do ciclo e evento do backend, não um relógio visual independente. Durações fisiológicas e relógio autoritativo permanecem independentes da taxa de renderização.
- No modo live, o executor aguarda o viewer autenticado terminar a reprodução visual e comunicar fila/duração pendente zero antes de iniciar outra ação/ciclo. A telemetria só controla ritmo: não autoriza ações ou inferências. Heartbeat expirado/desconexão libera a espera; deadline e pausa também a interrompem. Modo accelerated não espera a apresentação e continua limitado pelos orçamentos existentes.
- A telemetria WebSocket inclui ações pendentes e microssegundos virtuais pendentes, com validação e compatibilidade com clientes legados.
- Repouso estratégico cria plano persistido de até oito intervalos autoritativos de uma hora. Cada etapa é revalidada; necessidade crítica, indisponibilidade da ação, pausa, orçamento ou conclusão interrompem a continuação. As etapas seguintes não exigem uma inferência por hora. O plano não ultrapassa o limite geral de oito ações. A fisiologia existente calcula o intervalo uma vez no commit de cada etapa; nenhuma recuperação é concedida pelo Godot.
- O Godot mantém o horário textual derivado do snapshot autoritativo e interpola a iluminação sobre a duração apresentada. Não falsifica o relógio nem avança tempo por FPS. O limite atual é a granularidade do contrato: cada descanso é commitado em blocos de uma hora, não em sub-ticks.
- Corrigida compatibilidade para evento legado `approach` sem `movement_path`: reconcilia para a posição autoritativa de resultado em vez de inventar trajetória retilínea que poderia atravessar obstáculos. Eventos modernos continuam reproduzindo os waypoints A*.
- A documentação de contrapressão foi atualizada: o watermark histórico de oito ações foi substituído pelo critério atual de fila e duração pendente zeradas.

## Validação executada

- Validação Python: **115 testes focados passaram**; teste de plano persistido de repouso passou incluindo encerramento/retomada e três intervalos sem inferência adicional; suíte completa **545 passed, 2.738 warnings** em 317,76 s.
- Godot 4.4 headless: `test_live_adapter_event_routing.gd` passou, incluindo o fallback para evento legado; `test_cognitive_observatory_tabs.gd`, `validate_rap_world_009c_actions.gd` e `validate_rap_world_009d1_time.gd` passaram; a cena principal executou headless por dois frames. `compileall`, `pip check` e `git diff --check` passaram.
- Smoke gráfico atual no Godot 4.4, AMD Radeon RX 580, modo live offline, banco descartável `artifacts/project-vulpes/natural-time-visual-20261207.sqlite3`: launcher criou sessão nova e executou duas aproximações autoritativas; posição foi de `(0,0)` a `(6,0)`, relógio avançou 6 s, energia mudou de 88 para 87,9994. A captura observada é [natural-time-live-20261207.png](../artifacts/project-vulpes/diagnostics/natural-time-live-20261207.png). Ela confirma a janela 3D e o Observatório conectados e a representação de deslocamento. Não comprova visualmente repouso prolongado, transição dia/noite ao vivo nem campanha em escala de um dia.
- O teste gráfico descartável terminou normalmente ao fechar a janela. O Godot imprimiu dois erros conhecidos de texture GL leak no encerramento; não houve falha de sincronização ou sessão.
- Banco real V3 reaberto somente com URI SQLite `mode=ro` após os testes: `integrity_check=ok`, SHA-256 continuou `5894b25197f978d4e7b8030170ab4fd35bf336cef5b8baea1722f2ed4f0d28c6`. Sidecars observados: WAL de 0 bytes e SHM de 32 KiB. Nenhum ledger ou registro histórico foi alterado.
- Nenhuma chamada NVIDIA, inferência, consumo de crédito, ação offline no banco real ou migração foi executada.

## Limitações

- A escala define o ritmo-alvo da apresentação de atividades temporizadas; caminhar conserva a duração visual da trajetória e latências de provider podem tornar o dia real mais longo.
- Uma etapa de repouso ainda é uma transição fisiológica/temporal atômica de uma hora no backend. O Godot apresenta o intervalo e a iluminação progressivamente; a hora textual autoritativa muda no commit da etapa. Granularidade menor exige evolução formal do contrato temporal/fisiológico e migração explícita, não efetuada aqui.
- Sem viewer recente, o runtime prossegue para não bloquear a existência; a contrapressão live requer o viewer conectado. Viewer autenticado pode falsear apenas sua telemetria de ritmo, sem obter autoridade de ação.
- A revisão independente é estática e não substitui a validação gráfica contínua. Não há nova animação deitada; repouso usa a aproximação existente.

## Revisão independente

O revisor testador reprovou a primeira revisão estática por (a) evento `approach` legado sem rota não reconciliar a pose e (b) documentação ainda afirmar watermark 8. (a) foi corrigido por reconciliação autoritativa segura sem caminho inventado; (b) foi corrigido nesta atualização documental. A revisão final estática foi **APROVADA**: confirmou a reconciliação compatível, o gate temporal atual e o plano de repouso limitado/interrompível. O revisor não executou testes próprios nem GUI; validações dinâmicas acima são do agente principal.

## Continuação — intervalos autoritativos graduais — 2026-12-07

A limitação de commits horários acima está **superada** nesta continuação. Uma decisão V3 de repouso inicia um plano persistente de até oito horas virtuais; o runtime comita progresso em intervalos de no máximo 60 segundos virtuais. Cada commit atualiza conjuntamente relógio, fisiologia, checkpoint e evento. Os intervalos não reservam inferência/ciclo nem novo slot de ação. O início estratégico continua sujeito às reservas normais; todo microssegundo continua sujeito ao limite temporal autorizado. O progresso é derivado do plano persistido e do relógio, sem migração de schema nem alteração do banco real. O contrato funcional do plano é identificado como `rest-progress-v1`.

### Evidência e invariantes

- Uma decisão mock iniciou um repouso de 240 s em fixture descartável; a execução foi pausada depois de dois commits, o processo foi fechado e reaberto, e os 120 s restantes foram concluídos com os mesmos quatro commits totais. O provider foi consultado uma única vez; a retomada não reservou inferência ou ação adicional. A energia aumentou progressivamente e fome/sede continuaram evoluindo.
- A equivalência fisiológica foi comparada entre uma transição de 1 h e 60 transições de 60 s: os atributos e duração crítica coincidiram dentro da precisão numérica (`1e-9`). Não há restauração durante o tempo em que o aplicativo está pausado ou desligado.
- Interrupção por pausa, limite temporal, deadline e necessidades críticas preserva os commits concluídos e encerra o plano com estado explícito. A atividade limitada não se torna um loop ilimitado.
- A 1× configurada, uma observação gráfica de dois intervalos de 60 s levou 10,17 s reais ativos: aproximadamente 11,8 s virtuais/s (alvo 12), cada minuto virtual foi commitado em cerca de 5,09 s. Durante o repouso o Godot apresentou a pose existente `Idle_2_HeadLow` e o Observatório atualizou relógio, energia e progresso. Não há animação deitada; a raposa permanece em pé com a cabeça baixa.
- Em fixture gráfica descartável entre 18:59 e 19:01, dois commits progressivos atravessaram 19:00. Amostras de frames reais do Godot mostraram mudança gradual do céu: RGB no ponto fixo passou de (153,63,41) a (150,62,41) ao longo de 16 frames. Isso valida a interpolação visual ligada ao tempo autoritativo; não altera o relógio pelo FPS.
- Alvos de tempo por escala: 0,5× = 6 s virtuais/s (60 s em 10 s; dia em 4 h); 1× = 12 (5 s/min; dia em 2 h); 2× = 24 (2,5 s/min; dia em 1 h); 5× = 60 (1 s/min; dia em 24 min); 10× = 120 (0,5 s/min; dia em 12 min). A relação 1× foi medida graficamente; as demais taxas são configuração do backend, não medições gráficas nesta rodada. Latência de provider e caminhadas podem alongar o dia real.

Capturas gráficas descartáveis: [repouso durante a sessão](../artifacts/project-vulpes/diagnostics/rest-live-progress-20261207.png), [repouso após reinício](../artifacts/project-vulpes/diagnostics/rest-live-resumed-20261207.png), [progresso retomado](../artifacts/project-vulpes/diagnostics/rest-live-resume-progress-20261207.png), [transição de luz](../artifacts/project-vulpes/diagnostics/rest-daylight-mid-20261207.png). Os frames sequenciais usados para verificar a transição estão em `artifacts/project-vulpes/diagnostics/rest-daylight-live-frames-20261207/`.

### Validação e limites

- Baseline desta continuação: 545 testes. Após a alteração: **547 passed, 2.747 warnings**. Testes focados do runtime cobrem início, intervalos <=60 s, retomada, ausência de novas reservas, fisiologia equivalente e movimento após o término. `compileall`, `pip check`, `git diff --check` e regressão de roteamento de eventos Godot passaram.
- Revisão independente do testador: **aprovada com ressalvas**. Revisou atomicidade de relógio/checkpoint, divisão de até 60 s, retomada, interrupções, limites e gate de apresentação; não executou GUI nem os testes por conta própria. A validação gráfica e a suíte foram executadas pelo agente principal.
- A varredura `--editor --quit` no Godot produz erro de ProgressDialog durante o encerramento da varredura e o encerramento gráfico relata dois texture GL leaks (21.844 bytes); são avisos já conhecidos e não impediram a sessão gráfica. O vídeo não foi produzido.
- Repouso contínuo foi validado; sono funcional continua pendente. O relatório/frames usam somente bancos descartáveis. O banco real V3 e as sete operações permanecem sem escrita; nenhuma autorização ou chamada NVIDIA foi realizada.
