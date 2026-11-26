# Raposa Artificial

Experimento local de simulação cognitiva e vida artificial. O backend Python é a autoridade sobre percepção, memória, decisões, ações e estado. O projeto inclui clareira experimental, memória SQLite, ciclo cognitivo finito, observatório, replay e observação ao vivo no Godot, além de infraestrutura para futuras execuções reais supervisionadas. A execução cognitiva supervisionada da etapa RAP-007B.2A mantém o modo real bloqueado por padrão e não chama a NVIDIA sem concessão explícita. O diagnóstico manual e separado `app.providers.smoke_test`, descrito abaixo, não é uma execução cognitiva e faz uma chamada externa quando deliberadamente executado.

## Requisitos

- Windows 10/11
- Python 3.12 ou superior
- PowerShell

## Instalação e execução

Na raiz do projeto, crie e ative um ambiente virtual e instale o backend:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".\brain[dev]"
if (-not (Test-Path .\brain\.env)) { Copy-Item .env.example brain\.env }
```

O backend inicia sem fazer chamadas ao provedor. A configuração padrão usa `nvidia/nemotron-3-ultra-550b-a55b` em `https://integrate.api.nvidia.com/v1`. `brain\.env` contém os valores locais; não copie o exemplo por cima de um arquivo existente, pois isso substituiria a chave local.

O adaptador usa o SDK OpenAI com `stream=False`, `NVIDIA_MAX_TOKENS=384` por padrão (configurável de 1 a 2048), timeout configurável e `max_retries=0`. Envia `chat_template_kwargs.enable_thinking=False`, lê somente `message.content` e nunca registra nem retorna `reasoning_content`. A decisão JSON é validada localmente com Pydantic; respostas inválidas e ações não permitidas são rejeitadas sem executar ação. Metadados sanitizados incluem `finish_reason`, uso de tokens, latência, erro de validação/campos e tamanho, sem guardar o texto bruto.

O modelo permite ativar ou desativar o modo de raciocínio pelo chat template; a NVIDIA documenta o parâmetro `enable_thinking` e o uso do SDK OpenAI na [model card NVIDIA](https://build.nvidia.com/nvidia/nemotron-3-ultra-550b-a55b/modelcard) e na [referência API NVIDIA NIM](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-ultra-550b-a55b).

Inicie a API:

```powershell
python -m uvicorn app.main:app --app-dir brain --host 127.0.0.1 --port 8000
```

Em outro terminal, consulte `http://127.0.0.1:8000/health`. A API também oferece documentação interativa em `http://127.0.0.1:8000/docs` e um canal de conectividade WebSocket em `ws://127.0.0.1:8000/ws` (mensagens `ping`/`pong`).

### Ciclo cognitivo (RAP-005)

`POST /cognition/cycle`, `/cognition/run-limited`, `/experiments/cycles` e `/experiments/runs` bloqueiam execução real por padrão e respondem **403**, mesmo com `NVIDIA_API_KEY` configurada. A negação ocorre antes de criar ciclo, executar `wait`, alterar o mundo ou iniciar job. Execução real exige `SupervisedExecutionService` e uma concessão explícita; o fallback determinístico de runtimes genéricos com providers de teste não é um desbloqueio nem é usado como ação pelo serviço supervisionado. Contexto e número de memórias têm limites em variáveis `COGNITION_*` no `.env.example`.

### Laboratório e Observatório (RAP-006)

Abra `http://127.0.0.1:8000/observatory` para acompanhar percepção, memórias selecionadas, objetivo, hipótese, ação, resultado, descobertas e métricas. A interface permite iniciar sessão, executar ciclo, iniciar até três ciclos e interromper entre ciclos. Rotas de controle, cognição e observatório aceitam somente conexões loopback. Uma chamada manual aceita `Idempotency-Key` para que repetir a mesma requisição retorne o ciclo existente sem executar outra ação.

Rotas de consulta: `GET /observatory/sessions`, `/observatory/cycles?limit=50&offset=0`, `/observatory/cycles/{cycle_id}`, `/observatory/goals`, `/observatory/hypotheses?status=pending|confirmed|rejected` e `/observatory/metrics`. Controles: `POST /experiments/sessions`, `GET /experiments/session`, `POST /experiments/cycles`, `POST /experiments/runs` com `{"cycles": 3}`, `GET /experiments/runs/{job_id}` e `POST /experiments/runs/{job_id}/stop`.

### Execução supervisionada (RAP-007B.2A)

As rotas genéricas de execução bloqueiam o provider real por padrão e respondem 403 antes de criar um ciclo. Uma futura execução real usa `SupervisedExecutionService` e exige autorização explícita vinculada a operação, sessão, limites, modelo e endpoint; a presença de `NVIDIA_API_KEY` não desbloqueia chamadas. O orçamento persistente reutiliza `experiment_budgets` e `experiment_call_attempts`; a migração v7 também consolida o campo `execution_owner` em bancos v6 com variantes estruturais. O limite permanece entre uma e três chamadas por operação.

O modo mock supervisionado aceita somente a classe exata `ScriptedMockProvider`, baseada em dados offline; marcadores, wrappers, subclasses e providers arbitrários não são aceitos. A demonstração ao vivo usa um provider scripted separado e também permanece offline. Ciclos, orçamento, condições de parada, idempotência e eventos WebSocket continuam protegidos. Consulte [`docs/rap-007b2a-supervised-execution.md`](docs/rap-007b2a-supervised-execution.md) para o contrato e um exemplo exclusivamente mock. O Godot continua apenas como visualizador.

A RAP-007B.2B integra a demo a `SupervisedExecutionService` e ao mesmo `SimulationWorld` durante três ciclos mock. O entrypoint standalone usa SQLite temporário, fornece consulta de ciclos/orçamento e preserva snapshots compatíveis com o Godot. Consulte [`docs/rap-007b2b-supervised-cognitive-execution.md`](docs/rap-007b2b-supervised-cognitive-execution.md) para execução local e evidências.

### Visualização Godot (RAP-007)

`godot/project.godot` oferece replay auditável da E-003 e observação ao vivo somente leitura. O Godot não decide, executa ações nem altera o estado autoritativo. Consulte [`docs/rap-007a-godot-replay.md`](docs/rap-007a-godot-replay.md) e [`docs/rap-007b1-live-websocket.md`](docs/rap-007b1-live-websocket.md).

## Testes

```powershell
python -m pytest .\brain\tests -q
```

Os testes usam transporte HTTP simulado; não fazem chamadas à NVIDIA.

## Smoke test real (manual)

Este comando faz exatamente uma requisição externa, sem streaming e sem retries automáticos, com limite curto de tokens:

```powershell
python -m app.providers.smoke_test
```

Execute-o somente depois de autorização explícita para consumir a API. A instalação do backend e os testes não executam este smoke test. Ele apenas diagnostica conectividade do adaptador: não executa um ciclo cognitivo, não usa `SupervisedExecutionService`, não concede autorização supervisionada e não altera o bloqueio 403 das rotas genéricas.

## Estrutura

- `brain/app/api`: rotas HTTP e WebSocket.
- `brain/app/schemas`: contratos de observação, ação, resultado e mensagens de transporte.
- `brain/app/providers`: interface de provedor e adaptador NVIDIA NIM.
- `brain/app/perception` e `brain/app/simulation`: sensores, estado do mundo e executor de ações (RAP-003).
- `brain/app/memory`: contratos, integração e persistência SQLite (RAP-004).
- `brain/app/cognition`: orquestrador, contratos de decisão e ciclos limitados (RAP-005).
- `brain/app/experiments/supervised.py`: autorização e execução supervisionada (RAP-007B.2A).
- `brain/app/observatory.html`: interface local sem framework para acompanhar experimentos (RAP-006).
- `brain/app/config.py`: configurações de ambiente.
- `brain/tests`: testes automatizados do backend e da supervisão.
- `godot/`: replay e observação ao vivo somente leitura (RAP-007).
- `world/`, `shared/`, `data/` e `docs/`: mundo, contratos, dados locais e documentação experimental.

Consulte [`docs/rap-003-perception-actions.md`](docs/rap-003-perception-actions.md) para os contratos, pré-condições de ação e limitações geométricas do MVP. Consulte [`docs/rap-004-persistent-memory.md`](docs/rap-004-persistent-memory.md) para o esquema, a recuperação e a integração do SQLite.
Consulte [`docs/rap-005-cognitive-cycle.md`](docs/rap-005-cognitive-cycle.md) para o formato de decisão, os modos manual/limitado e as proteções do orquestrador.
Consulte [`docs/rap-006-lab.md`](docs/rap-006-lab.md) para garantias transacionais, recuperação, rotas e cenários determinísticos.
Consulte [`docs/rap-007b2a-supervised-execution.md`](docs/rap-007b2a-supervised-execution.md) para autorização, orçamento, migração v6, paradas e idempotência.

## Git

O workspace inicial estava vazio e sem repositório Git. Para começar o histórico local, execute `git init` na raiz. O `.gitignore` exclui arquivos `.env`, bancos locais e dados gerados.
