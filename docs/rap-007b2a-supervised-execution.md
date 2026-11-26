# RAP-007B.2A — Preparação para execução supervisionada

## Objetivo e bloqueio padrão

Esta etapa prepara a infraestrutura para futuras execuções reais supervisionadas sem executar chamadas à NVIDIA NIM. O modo `real` do novo serviço é bloqueado por padrão, mesmo quando `NVIDIA_API_KEY` está configurada.

`ExperimentController` usa `SupervisionRequiredProvider` quando nenhum provider é injetado. Assim, as rotas genéricas `POST /cognition/cycle`, `/cognition/run-limited`, `/experiments/cycles` e `/experiments/runs` respondem **403** antes de criar um ciclo ou alterar o mundo. O visualizador e a demonstração `mock` continuam funcionando com providers explicitamente injetados.

## Componentes reutilizados

A implementação não cria um segundo motor de simulação nem um orçamento paralelo. Ela reutiliza:

- `CognitiveOrchestrator` para percepção, decisão, ação e auditoria;
- `BudgetedAIProvider` para reservar a tentativa antes do provider;
- `experiment_budgets` e `experiment_call_attempts` para persistência;
- `LiveEventHub.publish` para o mesmo fluxo FastAPI → WebSocket → Godot;
- `GET /observatory/experiments/{experiment_id}` para consultar consumo, tentativas, autorização e estado terminal.

O serviço está em `app.experiments.supervised.SupervisedExecutionService`. Em `mode="mock"`, ele aceita somente a classe exata `ScriptedMockProvider`, cujos resultados são dados ou exceções offline e não incluem callbacks nem transportes. Em `mode="real"`, aceita somente a classe exata `NvidiaNimProvider` e mantém a operação bloqueada até autorização local explícita. O provider separado `ScriptedLiveDemoProvider` serve apenas à demonstração local e não é admitido por este serviço.

## Limites e condições de parada

Cada operação define `experiment_id`, `max_cycles` e `max_calls`:

- `max_cycles`: valor do tipo `int` (`bool` e `float` são rejeitados) de 1 até `COGNITION_MAX_CYCLES`, com teto estrutural de 20;
- `max_calls`: valor do tipo `int` (`bool` e `float` são rejeitados) de 1 a 3, preservando o limite do esquema já existente;
- a reserva da tentativa ocorre antes de qualquer chamada ao provider e nunca é reembolsada;
- a disponibilidade do orçamento é conferida antes de cada novo ciclo;
- o registro persistido do ciclo é comparado ao resultado antes da próxima inferência.

| Motivo | Estado final | Significado |
|---|---|---|
| `cycle_limit` | `completed` | Atingiu `max_cycles` sem excedê-lo. |
| `call_budget_exhausted` | `completed` | Parou antes de criar um ciclo sem orçamento. |
| `operator_stop` | `stopped` | `stop()`/`close()` solicitou parada na fronteira entre ciclos. |
| `action_rejected` | `stopped` | Não há replanejamento nem nova chamada após rejeição. |
| `provider_error` | `aborted` | O provider falhou; nenhuma ação foi executada pelo fallback. |
| `invalid_model_response` | `aborted` | A decisão não passou pela validação local. |
| `cycle_integrity_error` | `aborted` | O ciclo persistido está ausente ou diverge do resultado. |
| `cancelled` | `aborted` | Cancelamento antes do commit terminal é persistido pelo owner ativo e propagado; não há replay de ações ambíguas. |
| `execution_error` | `aborted` | Outra exceção foi registrada e propagada, sem ser escondida. |

A construção do orquestrador, o loop, o finish normal e a leitura final de status ficam protegidos. Cancelamento antes do commit terminal persiste `aborted`/`cancelled` quando este owner ainda pode fazê-lo e é sempre reerguido. **Cancelamento imediatamente após um commit terminal bem-sucedido preserva o estado já gravado (`completed`, `stopped` ou `aborted`), não tenta um segundo finish e propaga `CancelledError`.** Exceções genéricas anteriores ao commit persistem `aborted`/`execution_error` quando pertencem ao owner e permanecem visíveis. Cleanup de falha/cancelamento é idempotente e não interfere em outro owner; falha de cleanup ou estado já terminal nunca substitui a exceção original. `close()` solicita parada e aguarda a fronteira do ciclo atual. Ele não cancela uma inferência já em andamento e não fecha o `SQLiteMemoryStore`, cuja propriedade permanece com o chamador.

## Autorização explícita e específica

`prepare()` cria o orçamento real com `authorization_state="blocked"`. Para habilitar somente essa operação, `request_local_authorization()` exige stdin e stdout em um terminal interativo e pede a frase `AUTORIZO RAP-007B.2A <12 caracteres do hash do escopo>`. O hash cobre:

- `experiment_id` e `session_id` exatos;
- os mesmos `max_cycles` e `max_calls`;
- modelo e base URL exatos;

O terminal interativo e `os.getlogin()` são sinais locais de contexto, não prova inequívoca de consentimento humano. A confirmação resultante é opaca, vinculada ao escopo e de uso único.

A concessão recebe um UUID e timestamp persistidos. O escopo é verificado novamente em três pontos: antes de iniciar a execução, a cada reserva e dentro de `BudgetedAIProvider`, que envia modelo e endpoint do provider concreto. Mudanças de modelo, endpoint, sessão ou limites impedem a chamada. Uma API Key isolada não altera nenhum desses estados.

## Migração SQLite v7

A migração é aditiva e não reescreve registros anteriores. Ela adiciona a `experiment_budgets`:

- `execution_mode`: `legacy`, `mock` ou `real`;
- `max_cycles`;
- `authorization_state`: `blocked`, `authorized`, `revoked` ou `not_required`;
- `authorization_id`, `authorized_by`, `authorized_at`, `authorized_model` e `authorized_base_url`;
- `execution_state`: `not_supervised`, `prepared`, `running`, `completed`, `stopped` ou `aborted`;
- `stop_reason`;
- `execution_owner`: UUID da instância que obteve a posse da execução, nulo antes da largada e em registros antigos.

Os registros antigos recebem `execution_mode="legacy"`, `authorization_state="not_required"` e `execution_state="not_supervised"`, preservando o comportamento E-001/E-002/E-003. Bancos v6 podem ter sido criados com ou sem `execution_owner`; a migração v7 verifica a estrutura sob `BEGIN IMMEDIATE`, acrescenta a coluna somente quando ausente, registra a versão e mantém os registros existentes. Cada migração relê `user_version` depois de adquirir o bloqueio SQLite para que aberturas concorrentes não repitam DDL com base numa versão obsoleta. Os testes usam apenas bancos descartáveis.

## Idempotência, reinicialização e reconexão

- O `experiment_id` é único e impede preparar novamente a mesma operação.
- Cada instância do serviço gera um UUID próprio. A largada reivindica `execution_owner` atomicamente somente enquanto a linha está `prepared`, sem owner e com `calls_reserved=0`. Se duas instâncias leram `prepared`, apenas uma inicia; a perdedora não executa cleanup nem altera a linha ativa da vencedora.
- O finish exige o mesmo owner e nunca atualiza a linha de outra instância. Um finish normal sem posse da linha ativa falha claramente. Cleanup só ocorre para uma largada reconhecida pela posse persistida, é não interferente e preserva a exceção/`CancelledError` original.
- Um lock serializa chamadas concorrentes de `run()`; a segunda chamada retorna o mesmo resultado sem provider ou eventos adicionais.
- Cada ciclo usa uma chave determinística `<experiment_id>:cycle:<ordinal>`.
- `(experiment_id, ordinal)` continua único em `experiment_call_attempts`.
- Resultados terminais só podem ser reutilizados pela mesma sessão, modo e limites.
- `current_goal()` e os snapshots consultam somente a sessão ativa; objetivos anteriores permanecem no histórico, mas não vazam para novas sessões ou prompts.
- Orçamento, autorização e estado terminal sobrevivem ao fechamento e à reabertura do SQLite.
- Uma execução deixada como `running` após falha de processo **não é retomada automaticamente**. Esse comportamento evita repetir uma ação com commit ambíguo e exige intervenção manual.
- Reconexões WebSocket recebem snapshot e não iniciam jobs. O teste de duas reconexões confirmou preservação dos mesmos três ciclos concluídos.
- O Godot permanece somente visualizador. Desconexão manual mantém `auto_reconnect=false`; perda inesperada permite reconexão após o intervalo de dois segundos. A rotina de retry foi corrigida para não abrir uma conexão a cada frame.

## Exemplo exclusivamente mock

```python
from app.config import Settings
from app.experiments.supervised import SupervisedExecutionService
from app.memory.sqlite_store import SQLiteMemoryStore

settings = Settings(_env_file=None, cognition_max_cycles=3)
store = await SQLiteMemoryStore.open("mock-supervision.sqlite3")
try:
    service = SupervisedExecutionService(
        store,
        settings,
        experiment_id="RAP-007B2A-mock-demo",
        max_cycles=3,
        max_calls=2,
        provider=mock_provider,  # obrigatório; a classe/instância declara is_mock = True
        mode="mock",
        event_publisher=live_event_hub.publish,
    )
    await service.prepare()
    result = await service.run()
    assert result.budget["calls_reserved"] <= 2
    await service.close()
finally:
    await store.close()
```

Nenhum teste ou exemplo desta etapa usa a API real da NVIDIA.

## Verificação

```powershell
brain\.venv\Scripts\python.exe -m pytest brain\tests -q
brain\.venv\Scripts\python.exe -m compileall -q brain\app brain\tests
brain\.venv\Scripts\python.exe -m pip check
```

A suíte cobre bloqueio mesmo com chave simulada presente, escopo de autorização, limites, paradas, persistência e upgrade, concorrência, idempotência, integridade dos ciclos, eventos, reconexões e preservação dos testes anteriores.

## Limitações restantes

- O estado físico do mundo continua sendo recriado por sessão; memórias e auditoria são persistentes.
- Uma execução interrompida pelo processo não possui recuperação automática de mundo nem retomada de job.
- O orçamento máximo permanece em três chamadas por operação.
- Esta etapa não expõe uma rota pública para autorizar ou executar o modo real. Uma etapa futura pode montar o serviço em uma API local mantendo a concessão explícita e o bloqueio padrão.
- A rotina de reconexão do Godot foi corrigida, mas o executável não estava disponível para validar o GDScript visualmente nesta etapa. A integração de backend foi verificada pelos testes de eventos, snapshot e reconexão.
