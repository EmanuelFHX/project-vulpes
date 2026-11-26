# RAP-007B.2B — Execução cognitiva supervisionada integrada

## Estado

Implementação local concluída para a demonstração offline de três ciclos. A demonstração é roteirizada e comprova a passagem de estado, percepção, objetivo, resultados e memória entre ciclos; não demonstra inteligência emergente nem autonomia geral. Nenhuma inferência NVIDIA foi executada.

## Arquitetura e fluxo

`LiveDemoService` cria uma sessão SQLite e um único `SimulationWorld`. Ao iniciar a execução, injeta esse mesmo mundo no `SupervisedExecutionService`, que usa o `CognitiveOrchestrator` existente, o provider estrito `ScriptedMockProvider`, a admissão/orçamento existentes e o publisher `LiveEventHub`. A cada ciclo, a percepção é recalculada pelo mundo; resultados, descobertas e objetivos são persistidos no mesmo SQLite e ficam disponíveis ao próximo prompt. A memória contextualiza decisões, enquanto o executor do mundo continua sendo a autoridade das regras físicas.

O provider recebe três respostas de dados fixos: `approach`, `inspect`, `observe`. O schema e a disponibilidade da ação são validados pelo orquestrador. A descoberta de basalto só aparece depois de a inspeção válida produzir o registro persistente. O teste inspeciona o prompt completo: basalto não aparece nos dois primeiros contextos e aparece em `related_discoveries`, percepção e histórico no terceiro. Não há callback, transporte remoto, retry de rede ou fallback real.

Cada sessão admite uma única operação terminal. A quantidade solicitada é limitada a 1–3 ciclos e o orçamento a 3 chamadas; stop encerra no limite seguro entre ciclos. Uma sessão concluída não pode iniciar outra operação. A reconexão do viewer apenas envia snapshot e assina eventos; não inicia a operação.

## Eventos e snapshots

São publicados `operation.started`, `cycle.started`, `decision.accepted`, `action.started`, `action.completed`/`action.rejected`, `discovery.recorded`, `cycle.completed` e `operation.completed`, usando envelopes e sequência por sessão existentes. O snapshot contém posição atual, percepção visível, objetivo, último ciclo, última sequência e `operation_status`. Mantém `status="active"` para compatibilidade com o viewer enquanto a sessão está disponível, inclusive após concluir a operação. O endpoint WebSocket permanece somente leitura e local.

A captura de snapshot é sincronizada com a seção crítica dos ciclos. O envelope usa a sequência do estado capturado, e eventos já cobertos por esse snapshot são removidos da fila antes do envio; eventos posteriores permanecem ordenados para envio. A desconexão manual desativa o retry e é rotulada como desconectada; uma perda inesperada mantém o retry automático.

Rotas locais da demo:

- `POST /live-demo/sessions`: cria sessão sem executar ciclos.
- `POST /live-demo/sessions/{session_id}/run`: inicia de forma explícita até três ciclos mock.
- `GET /live-demo/sessions/{session_id}/runs/{job_id}`: estado e resultado.
- `POST /live-demo/sessions/{session_id}/runs/{job_id}/stop`: solicita parada entre ciclos.
- `GET /live-demo/sessions/{session_id}/cycles`: registros cognitivos persistidos.
- `GET /live-demo/sessions/{session_id}/budget`: orçamento e estado da operação.
- `ws://127.0.0.1:8000/ws/sessions/{session_id}`: observação read-only com snapshot e eventos.

## Demonstração local e visualização

Execute em PowerShell, sem carregar `brain/.env` e sem tocar em `data/`:

```powershell
Set-Location E:\Diversos\Projetos\Raposa-Simulação\brain
.\.venv\Scripts\python.exe -m uvicorn app.live_demo_app:app --host 127.0.0.1 --port 8000
```

Em outro terminal:

```powershell
$session = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/live-demo/sessions
$session.session_id
```

No Godot 4.4, abra `godot/project.godot`, selecione **Observação ao vivo**, cole o identificador e conecte. A conexão não executa ações. Inicie a demonstração explicitamente:

```powershell
$body = @{ cycles = 3 } | ConvertTo-Json
$run = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/live-demo/sessions/$($session.session_id)/run" -ContentType 'application/json' -Body $body
Invoke-RestMethod -Uri "http://127.0.0.1:8000/live-demo/sessions/$($session.session_id)/runs/$($run.job_id)"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/live-demo/sessions/$($session.session_id)/cycles"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/live-demo/sessions/$($session.session_id)/budget"
```

O servidor standalone cria o SQLite em `TemporaryDirectory` exclusivo e o apaga no encerramento. O modo mock injeta uma chave fictícia somente para deixar explícito que credenciais do operador não são necessárias; ela não autoriza inferência.

## Testes e evidências

### Observatório local

Abra `http://127.0.0.1:8000/observatory` depois de iniciar o backend mock. A página cria uma sessão vazia sem iniciar ciclos, mostra o identificador para conectar o Godot e oferece controles explícitos para iniciar os três ciclos mock ou solicitar parada entre ciclos. O estado, os ciclos persistidos e o orçamento são atualizados durante a execução. A página usa apenas `/live-demo/...`; não chama as rotas antigas de experimentos nem inicia inferência real.

Teste end-to-end: a página é servida pela aplicação mock, cria uma sessão, inicia explicitamente a operação limitada e consulta os três resultados e o orçamento via ASGI transport. Nenhum servidor externo ou provider real é envolvido.

Use o interpretador já existente, com a fixture de isolamento de rede ativa:

```powershell
Set-Location E:\Diversos\Projetos\Raposa-Simulação\brain
.\.venv\Scripts\python.exe -m pytest
```

Os testes integrados verificam três ações e três chamadas, mundo compartilhado, tick/posição/distâncias atualizados, descoberta somente depois da inspeção, ausência de basalto antes da descoberta, objetivo e basalto no terceiro prompt, persistência SQLite, sequência e ordenação dos eventos, snapshot/reconexão sem ciclos repetidos, operação terminal e parada antes do primeiro ciclo. O teste de corrida publica um evento durante a captura e comprova que um evento coberto pelo snapshot não é retransmitido. Os testes exercitam apenas provider offline e bancos `tmp_path`. O guard de rede permite loopback local necessário ao event loop no Windows e bloqueia DNS e sockets não-loopback no processo de teste; não é firewall do sistema operacional e não se propaga automaticamente a processos externos.

Validação final nesta revisão: **190 testes passaram**, zero falhas/skips/xfails; `compileall` e `pip check` passaram. Foram observados 1.279 warnings de depreciação do pytest-asyncio/Python 3.14; não foram suprimidos nem ocultaram falhas.

Revisão independente estática: a primeira rodada encontrou a corrida snapshot/evento e ela foi corrigida com watermark/filtragem e teste determinístico. Na segunda rodada, o testador não encontrou defeitos adicionais nos contratos snapshot/stream ou na distinção de desconexão manual e perda inesperada.

Validação visual no Godot 4.4: a cena abriu, a observação ao vivo conectou ao backend mock e exibiu os eventos da execução explícita de três ciclos. Foi observado movimento da raposa, inspeção válida e descoberta de basalto. A desconexão manual mostrou `desconectado`, sem retry; a reconexão recebeu snapshot com posição final `x=2.05`, último objetivo “Observar a descoberta de basalto” e ação final `observe`. O viewer permaneceu somente leitura. O banco de demonstração viveu em diretório temporário e foi descartado ao reiniciar o servidor.

Revisão independente final: nenhum defeito concreto encontrado. Ressalva de baixa severidade: o teste do Observatório valida o conteúdo da página e percorre as rotas com ASGI, mas não automatiza cliques em navegador; a parada é coberta pelo teste do serviço supervisionado, não por uma interação gráfica do Observatório.

## Limitações e pré-requisitos para uso real futuro

- A validação visual foi concluída no Godot 4.4 nesta entrega. Antes de qualquer experimento real que dependa do viewer, repita a checagem na configuração e no estado de ambiente que serão usados naquele experimento.
- O roteiro mock é fixo, não representa comportamento emergente.
- A parada é cooperativa no limite entre ciclos; uma chamada já em andamento termina antes da parada.
- O standalone elimina o banco temporário quando encerra; use as rotas de ciclos/orçamento enquanto estiver rodando.
- Qualquer futuro experimento real exige autorização local explícita, modo real previamente autorizado, configuração revisada, orçamento persistente, validação visual concluída e autorização específica do operador. Esta entrega não autoriza nem inicia inferência real.
