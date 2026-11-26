# RAP-009 — Motivação e objetivos internos

## Escopo

Esta etapa converte os valores fisiológicos mantidos pelo SimulationWorld em motivações e objetivos verificáveis. A avaliação é determinística: não executa ações, não avança ticks e não consulta dados ocultos. O provider escolhe a decisão e a ação; o ambiente valida alcance, disponibilidade, consumo e consequências.

Motivações são estados computacionais, não sentimentos subjetivos, consciência ou evidência de aprendizado autônomo. Os cenários mock verificam a transmissão de estado, não comportamento emergente. Nenhuma chamada real à NVIDIA foi realizada.

## Arquitetura

- app.cognition.motivation calcula candidatos, prioridades, estabilidade e satisfação usando apenas estado biológico público.
- CognitiveOrchestrator avalia antes da inferência, inclui objetivo e motivações no contexto JSON e não seleciona ações por pontuação.
- SimulationWorld mantém autoridade sobre percepção, regras físicas, ações e fisiologia.
- SQLiteMemoryStore reutiliza cognitive_goals como objetivo corrente e registra histórico aditivo em cognitive_goal_transitions.
- Ciclos persistem o objetivo observado, motivações e transições. motivation.assessed, goal.transitioned e snapshots alimentam Godot e Observatório; os visualizadores apenas exibem dados.

O contexto inclui percepção, motivações, objetivo ativo, ações disponíveis, memórias e resultados anteriores. O prompt esclarece que motivações descrevem necessidades sem prescrever ações. Localizações de recursos não percebidos não são acrescentadas pelo avaliador.

Após ação aceita e resultado persistido, o orquestrador verifica satisfação e avalia novamente prioridades no estado resultante; isso não executa outra ação nem avança outro tick. O ciclo mantém a avaliação usada antes da decisão e também persiste a avaliação posterior, inclusive quando não há motivos ativos, usada por snapshots e reconexões.

## Escala e parâmetros

Intensidade e prioridade usam 0–100. A pontuação é intensidade × prioridade / 100, também entre 0 e 100. São parâmetros experimentais, não valores biologicamente validados.

| Motivação | Ativação | Prioridade base |
|---|---:|---:|
| Hidratação | sede ≥ 30 | 60 |
| Alimentação | fome ≥ 30 | 55 |
| Descanso | déficit de energia ≥ 30 | 50 |
| Exploração | candidato disponível | intensidade 20, prioridade 20 |

Prioridades fisiológicas são multiplicadas por 1 + peso × (100 − saúde)/100, limitadas a 100. O peso padrão é 1.0. Hidratação e alimentação ficam críticas em intensidade 75, alinhadas ao nível fisiológico crítico da RAP-008; descanso fica crítico quando o déficit de energia chega a 75; saúde ≤ 25 torna necessidades fisiológicas ativas críticas.

Empates seguem ordem estável: hidratação, alimentação, descanso e exploração; IDs resolvem o último empate. A troca normal exige que a pontuação exceda a do objetivo ativo em mais de 5 pontos. Necessidades críticas ignoram essa margem. Objetivos internos e externos competem por pontuação e estabilidade.

## Objetivos e ciclo de vida

Há no máximo um objetivo ativo por agente e sessão na estrutura corrente:

- Hidratação: sede ≤ 20.
- Alimentação: fome ≤ 20.
- Descanso: energia ≥ 80.
- Exploração: descoberta registrada pelo backend.

O ciclo persistido é candidate → active → suspended/completed/abandoned. Ativações e suspensões são registradas; mudanças de prioridade menores que 5 pontos atualizam o valor sem criar histórico. Objetivos suspensos podem ser retomados com o mesmo identificador.

A conclusão não depende do texto do modelo: o backend verifica a fisiologia resultante ou uma descoberta emitida pelo ambiente. Ações rejeitadas e falhas do provider não satisfazem objetivos. Um objetivo interno concluído não é recriado pelo texto genérico do modelo no mesmo ciclo.

## Persistência e migração

Schema v9 acrescenta metadados em cognitive_goals e a tabela cognitive_goal_transitions. A migração é aditiva, preserva o objetivo v8 e inicializa registros antigos como externos ativos. Testes usam bancos temporários e sintéticos, verificam rollback, reexecução e isolamento de sessão. Nenhum banco persistente nem histórico experimental foi migrado.

## Cenários mock

| Cenário | Evidência |
|---|---|
| A — Hidratação | test_internal_hydration_goal_persists_through_approach_and_completes_on_result cobre percepção de água, aproximação, consumo e satisfação após o limiar fisiológico. |
| B — Competição | test_motivation.py cobre ativação, prioridade, desempate e urgência; a seleção muda quando o estado muda. |
| C — Interrupção | test_motivation.py cobre prioridade crítica sobre objetivos; test_sqlite_memory.py valida transições ativa/suspensa e retomada. |
| D — Recurso desconhecido | test_hydration_goal_does_not_reveal_unperceived_water_location preserva a necessidade sem inserir no contexto uma fonte fora da percepção. |
| E — Estabilidade | test_hysteresis_keeps_current_goal_until_margin_crossed preserva o objetivo diante de diferenças pequenas e permite troca quando a margem diminui. |

test_biological_context_keeps_unknown_properties_out_and_reports_motives verifica que propriedades ocultas, como potabilidade, não chegam ao provider.

## Execução mock

No PowerShell, na pasta brain, execute:

    rtk proxy .venv\Scripts\python.exe -X utf8 -m uvicorn app.live_demo_app:app --host 127.0.0.1 --port 8000

Abra http://127.0.0.1:8000/observatory, escolha Necessidades biológicas, crie a sessão mock e use Iniciar 3 ciclos mock. Criar a sessão não inicia ciclos. Para Godot, informe o ID exibido no Observatório e conecte a ws://127.0.0.1:8000/ws/sessions/<session_id>. Reconectar solicita snapshot sem repetir ações. O provider é roteirizado e offline.

Validação automatizada, a partir da pasta brain:

    rtk proxy .venv\Scripts\python.exe -m pytest tests\test_motivation.py tests\test_cognition.py tests\test_sqlite_memory.py tests\test_live_websocket.py -q

## Visualização, limitações e decisões

Snapshots incluem active_goal, goal_transitions e motivações do último ciclo. Eventos comunicam avaliação e transições. Godot e Observatório não calculam prioridades nem selecionam objetivos. Reconexão restaura os dados e não inicia execução.

Limitações: parâmetros heurísticos sem calibração biológica; exploração é genérica e só se satisfaz com descoberta registrada; memória antiga não garante recurso disponível ou acessível; não há execução contínua.

Decisões: manter o único registro corrente de objetivo; adicionar apenas histórico de transições; normalizar a pontuação a 0–100 para dar significado coerente à histerese de 5 pontos; permitir que motivação suficientemente forte substitua objetivo externo e que necessidade crítica o interrompa.
