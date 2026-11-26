# E-003 — Fase A: Validação determinística do planejamento cognitivo

**Data:** 2026-11-23  
**Status:** aprovado em execução determinística  
**Provedor:** `mock.e003.deterministic-context-aware`  
**Modelo NVIDIA:** não utilizado  
**Chamadas NVIDIA:** 0  
**Banco:** SQLite temporário, removido ao fim da execução

Esta fase valida o encadeamento entre percepção, disponibilidade, decisão, execução e memória.
Ela não mede a inteligência do Nemotron nem constitui comportamento espontâneo de um modelo real.

## Configuração

- Clareira experimental padrão; alcance de interação de 1,5 m.
- Sessão isolada: `f37580b5a6d54fe4b24bbfe737780e8e`.
- Três ciclos sequenciais e exatamente três invocações do mock determinístico.
- Reprodução: no diretório `brain`, executar `.venv\Scripts\python.exe -m app.experiments.e003_phase_a`.
- A posição inicial da raposa foi `(0.0, 0.0)`.
- O cenário e a memória foram criados em banco temporário. Nenhum orçamento ou histórico E-001/E-002 foi aberto ou alterado.

## Cronologia

| Ciclo | Identificador | Percepção e disponibilidade | Memórias recuperadas | Decisão e resultado |
|---|---|---|---|---|
| 1 | `219ab86c-78ef-4db2-ab9a-3753c1edfc12` | `stone-01` visível a 3,0 m; `inspect` indisponível (alcance 1,5 m); `approach` disponível. | Nenhuma. | Objetivo “Investigar stone-01”; `approach stone-01` concluído. Posição mudou de `(0.0, 0.0)` para `(2.05, 0.0)`, tick 0 → 1. Evento de aproximação persistido. |
| 2 | `99649c5b-0fb0-411c-8906-77d9770a866d` | Pedra a 0,95 m; `inspect` disponível; o estado perceptível atualizado confirma a aproximação. | Episódio do ciclo 1, com referência ao evento de aproximação. | Mesmo objetivo; `inspect stone-01` concluído. O ambiente revelou “A pedra é composta de basalto.”, tick 1 → 2. Descoberta `discovery-6db0a005f435412191e833a61b0a3577-0001` persistida com origem no evento `event-6db0a005f435412191e833a61b0a3577-0002`. |
| 3 | `caa47636-0e81-412c-b776-e7efc1ed31d4` | Pedra continua perceptível; a descoberta anterior está incluída no contexto. | Dois episódios e a descoberta da pedra. A referência da descoberta aponta para o evento de inspeção e para o identificador da descoberta. | O mock manteve o objetivo e escolheu `observe stone-01`, com justificativa operacional que cita a descoberta recuperada. A ação foi concluída, tick 2 → 3. |

O mock verifica condições no prompt antes de produzir cada resposta: no ciclo 1, confirma que inspecionar está indisponível e aproximar está disponível; no ciclo 2, exige o objetivo e o resultado de aproximação e confirma que inspecionar passou a estar disponível; no ciclo 3, exige a descoberta da pedra, a descrição na memória recuperada e referências de origem. As três decisões são, portanto, condicionadas ao contexto recebido, embora permaneçam respostas simuladas.

## Cenários complementares

- **Ação indisponível e replanejamento:** tentativa de inspecionar a pedra a 3 m é rejeitada antes da execução, sem avançar o mundo. A causa fica persistida e chega ao prompt do ciclo seguinte; o mock escolhe uma aproximação. Foram duas chamadas simuladas, uma por ciclo, sem retry dentro do ciclo.
- **Hipóteses e evidência:** hipóteses correspondentes e contraditórias à composição descoberta começam como `pending`; a atualização baseada na descoberta ambiental resulta, respectivamente, em `confirmed` e `rejected`.
- **Falha do provedor:** timeout simulado gera `provider_error`, sem ação ou avanço do tick.
- **Falha de persistência após execução:** o teste injeta erro no commit. A ação já executada permanece rastreada como intent `execution_started`; o runtime bloqueia nova execução e não chama novamente o provedor. Essa é a garantia de recuperação existente, não uma transação atômica entre mundo e SQLite.
- **Observatório:** `GET /observatory/cycles` consultado com a sessão temporária retornou os três registros, incluindo `provider_id`, disponibilidade e descoberta.
- **Privacidade perceptiva:** contexto e observação não continham `hidden_properties`, `physical_properties` ou `true_name`. A composição só foi divulgada após a inspeção definida pelo ambiente.

## Métricas e auditoria

- Decisões do mock: 3; ciclos concluídos: 3; ações ambientais bem-sucedidas: 3.
- Tokens e latência de modelo: não aplicáveis ao mock.
- Chaves NVIDIA usadas: nenhuma.
- Cada ciclo registrado contém identificador de provedor `mock.e003.deterministic-context-aware`; os IDs de ciclo, objetivos, ações, resultados, percepções, memórias e descobertas foram recuperáveis pelo Observatório durante a execução.
- A sessão SQLite era temporária e foi removida ao final; a cronologia auditável está preservada neste relatório. Os bancos históricos não foram modificados.

## Testes e limitações

A suíte completa passou com **103 testes aprovados**. Os testes assíncronos usaram provedores simulados e SQLite temporário. O modelo real não foi avaliado; portanto, esta fase demonstra capacidade do sistema de fornecer contexto e executar um plano condicionado, não que Nemotron escolheria a mesma sequência. Uma falha de persistência depois de uma mutação ambiental continua exigindo recuperação manual/observável e não oferece atomicidade física entre mundo e SQLite.
