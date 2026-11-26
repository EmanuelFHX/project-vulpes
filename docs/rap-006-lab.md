# RAP-006 — Laboratório e observabilidade

## Integridade de execução

O ciclo é gravado antes da inferência (`started`) e recebe intenção durável com UUID da
ação antes de mutar o mundo (`execution_started`). Se essa gravação falha, nenhuma ação
é executada. Resultado ambiental, eventos, descobertas, memórias episódicas/semânticas/
espaciais e estado final do ciclo são confirmados na mesma transação SQLite. A migração 3
liga cada `action_events.cycle_id` ao ciclo; a auditoria pode conferir cada resultado.

SQLite e o estado em memória da simulação não podem participar de uma transação ACID
comum. Se a ação acontecer em memória e o commit SQLite falhar, o ciclo permanece como
intenção não resolvida; o runtime bloqueia novas ações nessa sessão. Ao abrir nova sessão,
intenções abandonadas tornam-se `interrupted` e não são reproduzidas automaticamente.
Como o mundo RAP-003 é reiniciado ao iniciar processo/sessão, sua posição física é
reiniciada, enquanto eventos e auditoria persistem. Não existe garantia de restaurar o
estado físico de uma ação ambígua; há garantia de não duplicá-la automaticamente.

Para ciclos manuais, o cabeçalho opcional `Idempotency-Key` (1–128 caracteres) gera ID
determinístico por agente e sessão. Uma repetição retorna o ciclo salvo; uma intenção sem
resultado gera conflito de recuperação e nunca reexecuta a ação. Jobs limitados têm ID de
execução, bloqueio de concorrência e botão/parada entre ciclos.

## Controles

- `POST /experiments/sessions`: abre nova sessão da clareira para o agente existente, com mundo e objetivo atual reiniciados; objetivos anteriores permanecem apenas no histórico.
- `GET /experiments/session`: tick, objetivo da sessão ativa e estado estritamente perceptível.
- `POST /experiments/cycles`: executa um ciclo somente com provider explicitamente injetado;
  aceita `Idempotency-Key`.
- `POST /experiments/runs` (`{"cycles": 3}`): inicia um job em background com limite da
  configuração somente com provider explicitamente injetado. `GET /experiments/runs/{job_id}`
  consulta estado e resultados.
- `POST /experiments/runs/{job_id}/stop`: interrompe na fronteira entre ciclos.
- `POST /cognition/cycle` e `/cognition/run-limited` permanecem para compatibilidade RAP-005.

**Na configuração padrão, as quatro rotas de execução** (`/experiments/cycles`,
`/experiments/runs`, `/cognition/cycle` e `/cognition/run-limited`) **respondem 403 antes de
criar ciclos, iniciar jobs ou fazer inferência**, mesmo com uma API key configurada. Os
comportamentos acima exigem um provider mock/de teste explicitamente injetado; execução real
não é habilitada por esses controles genéricos e segue o fluxo separado de autorização
supervisionada.

As rotas `/experiments`, `/cognition` e `/observatory` verificam IP loopback. Cada runtime
serializa ciclos com um `asyncio.Lock`; não há duas mutações simultâneas do mesmo mundo.

O esquema SQLite v4 adiciona `experiment_budgets` e `experiment_call_attempts`. A migração v6
mantém essas tabelas e acrescenta escopo de autorização, limites e estado de execuções
supervisionadas. O endpoint `GET /observatory/experiments/{experiment_id}` expõe contagem
reservada/restante, autorização, estado e status das tentativas sem qualquer conteúdo de
prompt ou raciocínio interno. Reservas nunca são devolvidas após falha ou timeout. Consulte
[`rap-007b2a-supervised-execution.md`](rap-007b2a-supervised-execution.md).

## Consultas do Observatório

Todas as consultas aplicam `agent_id` do store e `limit`/`offset` (máximo 500 por página):

- `GET /observatory/sessions`
- `GET /observatory/cycles?session_id=...&limit=50&offset=0`
- `GET /observatory/cycles/{cycle_id}`
- `GET /observatory/goals` (objetivos de sessões e ciclos anteriores)
- `GET /observatory/hypotheses?status=pending|confirmed|rejected`
- `GET /observatory/metrics` (quantidade, latência média e tokens reportados)
- `GET /observatory` serve uma página HTML local simples.

A página renderiza com `textContent` apenas percepção Pydantic, referências de memória,
objetivo, hipótese, ação, resultado, descoberta, justificativa operacional e métricas.
Nunca recebe `reasoning_content`, snapshots internos ou propriedades ocultas não reveladas.

## Experimentos e validação

`brain/tests/test_rap006_observatory.py` contém cenários reproduzíveis com respostas
programadas: aproximação e inspeção progressiva, rejeição, falha de persistência, retomada
após interrupção, idempotência, paginação, concorrência, isolamento por agente e parada de
job. Esses testes verificam contratos e garantias determinísticas; não são avaliações de
qualidade comportamental do Nemotron. Nenhum teste chama NVIDIA NIM. Uma avaliação com
modelo real exige autorização explícita, limite de chamadas e registro separado do custo.

Abra `http://127.0.0.1:8000/observatory` depois de iniciar Uvicorn. A inicialização do
servidor cria o runtime, mas não faz inferência. Na configuração padrão, uma solicitação do
Observatório ou da API a um controle genérico de execução recebe 403 e também não faz
inferência; somente providers explicitamente injetados ou o fluxo supervisionado devidamente
autorizado podem executar cognição.
