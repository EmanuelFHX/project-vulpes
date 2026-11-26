# RAP-010 — Aprendizado por experiência

## Estado e escopo

Esta entrega acrescenta aprendizado determinístico por experiência persistida. Ela não treina nem altera pesos do modelo, não faz aprendizado por reforço e não representa consciência, emoção ou intenção subjetiva. Toda validação foi planejada para providers offline e bancos temporários; nenhum runner E-004/E-005 foi executado.

O schema atual é SQLite v10. A migração v10 é aditiva: cria `learned_knowledge` e `learning_evidence`, com referências aos ciclos fonte, evidências únicas por ciclo/conhecimento e escopos por agente, experimento e identidade de continuidade. Bancos históricos não foram abertos nem migrados nesta entrega.

## Memória e conhecimento

- **Episódica:** a fonte canônica continua sendo `cognitive_cycles`; projeções existentes em `memories` são usadas para recuperação resumida. O ciclo inclui percepção anterior, ação efetivamente enviada ao ambiente, disponibilidade no instante da decisão, resultado, estado posterior e transição fisiológica.
- **Semântica:** fatos estruturados (`subject`, `predicate`, `object_value`, aplicabilidade e resultado esperado) são derivados apenas de transição fisiológica persistida após ação válida. Drink, eat e rest comparam `action_delta`; `metabolic_delta` é preservado separadamente para não atribuir ao ato efeitos do tick.
- **Procedural:** registra evidência limitada à sequência observada em que a mesma interação estava fora de alcance, houve aproximação validada, a interação tornou-se disponível e a tentativa posterior foi bem-sucedida. A descrição afirma que a aproximação *pode* habilitar aquela interação; não é regra universal nem executor de ações.

Justificativas declaradas pelo provider não são entradas da consolidação. Pré-condições rejeitadas (`out_of_reach`, objeto não visível/inexistente, ação indisponível) são classificadas à parte e não reduzem confiança. Falhas sem efeito físico verificável não geram conhecimento. Evidências repetidas do mesmo ciclo são idempotentes por UUID determinístico e chave única SQLite.

## Evidência e confiança

A confiança é um **indicador de engenharia**, não probabilidade calibrada: `score=(apoios+1)/(apoios+contradições+2)`. Com menos de duas evidências, o estado é `insufficient`. A partir de duas, os cortes são `high` em 0,80 ou mais, `moderate` em 0,65 ou mais e `low` abaixo disso; `supported` só é usado para níveis moderado/alto. Conflitos diminuem o indicador e podem retornar o conhecimento a `uncertain`. Contagens são evidências observadas, não prova de verdade absoluta.

Uma evidência aponta para ciclo, ação, ciclos de origem, estado antes/depois e deltas diretos/metabólicos. A revisão de contradições requer resultado validado e transição autoritativa comparável; rejeição ou recurso indisponível não é contraevidência.

## Identidade, isolamento e continuidade

Por padrão, o escopo é a sessão atual e o experimento atual. A identidade do agente é `agent_id`; sessões do mesmo agente não compartilham conhecimento implicitamente. A configuração `COGNITION_LEARNING_CONTINUITY_ID` habilita recuperação entre sessões que usam explicitamente o mesmo identificador, sempre mantendo agente e `experiment_id` iguais. Experimentos independentes continuam isolados. Conhecimento semântico de uma classe não inclui posição de instâncias do ambiente.

## Recuperação e orçamento de contexto

A recuperação filtra por motivações/objetivos, recursos perceptíveis e estado/ações disponíveis. O backend nunca consulta a localização oculta para escolher memórias. Um recurso lembrado não é garantia de disponibilidade física; `SimulationWorld` continua validando toda ação.

Limites configuráveis:

| Configuração | Padrão | Limite |
| --- | ---: | ---: |
| `COGNITION_LEARNING_EXPERIENCE_LIMIT` | 3 | 0–10 |
| `COGNITION_LEARNING_SEMANTIC_LIMIT` | 3 | 0–10 |
| `COGNITION_LEARNING_PROCEDURAL_LIMIT` | 2 | 0–10 |
| `COGNITION_LEARNING_EVIDENCE_LIMIT` | 2 | 0–10 |
| `COGNITION_LEARNING_CONTEXT_MAX_CHARS` | 2400 | 200–10000 |

Quando necessário, detalhes de evidência são removidos primeiro; depois são omitidos registros de menor prioridade, começando por procedimentos. O prompt é serializado integralmente como JSON e nunca é truncado no meio. A percepção atual, objetivos/motivações, fisiologia e ações disponíveis permanecem obrigatórios; se só esses dados excederem o limite global, o ciclo falha antes do provider.

Cada ciclo guarda métricas locais de experiências e conhecimentos candidatos/selecionados/omitidos, evidências detalhadas, caracteres do subcontexto de aprendizado, caracteres do contexto serializado e limite configurado. São métricas de tamanho local, não estimativas de tokens. Tokens só podem ser relatados pelo provider numa execução válida; esta etapa não fez inferências.

## Integração e recuperação após falhas

O orquestrador existente faz avaliação motivacional, recuperação, decisão, validação e ação. Após o resultado ser committed no SQLite, uma consolidação local examina o ciclo persistido em transação SQLite. Ela não chama o modelo. O ciclo/action não é repetido se a consolidação falhar: o resultado físico já persistido permanece definitivo e o ciclo recebe `consolidation_error` ou `consolidation_interrupted`. Eventos de aprendizado só são publicados depois da consolidação persistida. Reconexão/snapshot apenas lê experiências e conhecimento, não reaplica evidências.

Snapshots e eventos do WebSocket incluem experiências recentes, conhecimentos, confiança, evidências resumidas, conhecimento recuperado e métricas. O Godot e o Observatório exibem esses dados; não alteram a base autoritativa.

## Demonstrações e testes

`tests/test_learning.py` verifica aquisição e reforço com duas ações offline independentes, idempotência do mesmo ciclo, rejeição de pré-condição sem contraevidência, procedimento observado, continuidade explicitamente configurada entre sessões, isolamento por experimento, contradição sintética controlada, limite JSON e falha de consolidação sem repetir ação/inferência. `test_live_websocket.py` também verifica snapshot, eventos e recuperação no ciclo posterior. A migração v9→v10 é testada em banco temporário, incluindo rollback e reexecução segura.

Os cenários A–H da especificação são cobertos por esses testes compostos: aquisição, reforço, pré-condição inválida, recuperação seletiva e orçamento, relação procedural, continuidade entre sessões, revisão contraditória sintética e escala do contexto. Dados sintéticos são usados apenas para testar revisão; regras do ambiente não são alteradas.

## Validação e limitações

Executar dentro de `brain` com o ambiente virtual existente:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_learning.py tests/test_sqlite_memory.py tests/test_cognition.py tests/test_live_websocket.py -q
.venv\Scripts\python.exe -m compileall -q app tests
.venv\Scripts\python.exe -m pip check
```

A rede externa permanece bloqueada pelo guard dos testes; testes locais de ASGI/WebSocket podem precisar da permissão temporária de loopback do sandbox. Não instalar dependências.

Na validação final da RAP-010, a suíte completa concluiu com **256 testes aprovados**; permaneceram 1558 warnings conhecidos do `pytest-asyncio`. `compileall` e `pip check` passaram (`No broken requirements found`). O Godot 4.4 executou em modo headless com `--quit-after 2` e terminou com código 0, sem erros de carregamento dos scripts. Ruff não estava disponível no ambiente e não foi instalado.

A revisão independente aprovou a correção que vincula a evidência fisiológica ao `action_id` do ciclo, com ressalva de que a revisão foi estática e não executou os testes nem validou visualmente snapshots. O teste dessa correção passou dentro da suíte completa.

O visualizador Godot 4.4 é somente leitura. O teste headless confirma que o projeto carrega, mas não substitui a validação visual de eventos de aprendizado e snapshots em uma sessão mock conectada. Essa inspeção visual não foi realizada nesta tarefa.

As validações utilizaram providers offline e bancos temporários. Não houve chamadas à NVIDIA nem migrações em bancos históricos.

O sistema aprende apenas relações simples para as quais existe medida direta no ciclo atual. Ainda não há causalidade estatística, generalização espacial, memória de localização, planejamento procedural, validade temporal dos recursos, explicações causais ou aprendizado compartilhado global. Uma futura melhoria poderá estudar expiração de evidências sem alterar os registros históricos.
