# RAP-005 — Ciclo cognitivo

## Arquitetura

`CognitiveOrchestrator` junta `SimulationWorld`, `SQLiteMemoryStore` e a interface
`AIProvider`. A cada ciclo obtém uma percepção filtrada, recupera memórias recentes,
descobertas apenas de objetos visíveis e hipóteses pendentes, então limita o contexto
serializado. Não consulta snapshots internos do mundo. O modelo retorna JSON dentro de
`ModelFinalResponse.final_response`; o orquestrador valida essa string localmente com
Pydantic e o executor RAP-003 valida de novo ação e parâmetros antes de alterar estado.

O objetivo fica em `cognitive_goals`; ciclos incluem estado, ação, resultado, descobertas,
tempos, uso de tokens e referências das memórias utilizadas em `cognitive_cycles`. Os
logs contêm apenas IDs, status e tipo de ação, nunca prompts, respostas brutas ou
`reasoning_content`.

## Modos e limites

- `POST /cognition/cycle`: um ciclo e no máximo uma chamada ao modelo.
- `POST /cognition/run-limited` com `{"cycles": 3}`: de 1 até `COGNITION_MAX_CYCLES`
  (padrão 5, teto de configuração 20); termina também em falha de provedor/resposta.
- Contexto limitado por `COGNITION_CONTEXT_MAX_CHARS` (12.000 caracteres por padrão),
  mais limites de objetos, experiências, descobertas e hipóteses em `.env.example`.
- Em runtimes genéricos com um provider de teste explicitamente injetado, falha do provedor
  ou JSON inválido pode gerar `wait` determinístico. O `SupervisedExecutionService` usa
  `execute_fallback_on_error=False`: essas falhas abortam sem executar ação de fallback.
  Ação rejeitada não muda o mundo e o modo limitado genérico pode pedir uma nova decisão,
  informando ações rejeitadas; a mesma proposta não é executada novamente.

Uma decisão não garante sucesso. O ciclo registra resultado e solicita replanejamento
após rejeição. Não existe execução ilimitada ou retry automático de chamadas NIM.

## Hipóteses

Hipóteses propostas pelo modelo são sempre gravadas pendentes. Confirmação/rejeição só é
oferecida por `SQLiteMemoryStore.update_hypothesis_from_evidence()` quando há uma
descoberta ambiental persistida para o mesmo objeto e a hipótese usa `property_key=value`.
O método compara a evidência exata e decide confirmado ou rejeitado; texto do modelo não
resolve a hipótese. Nesta etapa, o orquestrador não inventa evidência: hipótese sem
descoberta correspondente fica pendente.

## Execução local

Após iniciar Uvicorn conforme o README, abra `/docs` ou execute um único ciclo:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/cognition/cycle
```

Execução limitada:

```powershell
Invoke-RestMethod -Method Post `
  -ContentType 'application/json' `
  -Body '{"cycles": 3}' `
  http://127.0.0.1:8000/cognition/run-limited
```

Na configuração padrão, esses endpoints respondem **403** antes de criar um ciclo, alterar o mundo ou iniciar um job, mesmo com `NVIDIA_API_KEY`. Eles não consomem chamadas NVIDIA nem executam o fallback `wait` nesse bloqueio. Uma execução real deve usar `SupervisedExecutionService` com autorização explícita e escopo exato; consulte [`rap-007b2a-supervised-execution.md`](rap-007b2a-supervised-execution.md). Testes usam somente provedores simulados explicitamente injetados.
