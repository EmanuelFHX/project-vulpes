# RAP-007B.2A-FINAL — relatório consolidado

**Resultado: APTO COM RESSALVAS NÃO IMPEDITIVAS.** As verificações de backend, segurança, persistência e regressão passaram. A validação visual Godot não pôde ser repetida porque nenhum executável Godot foi encontrado; o procedimento manual ao final usa uma base temporária. A RAP-007B.2B não foi iniciada.

## 1. Escopo e arquitetura

O backend Python/FastAPI continua sendo autoridade sobre o mundo, a percepção, as decisões, as ações e a memória. SQLite persiste sessões, ciclos, eventos, descobertas e orçamento. O `LiveEventHub` publica envelopes ordenados por sessão; o WebSocket e o Godot apenas observam esses dados. Providers offline e `httpx.MockTransport` foram usados nas verificações.

O modo real continua bloqueado por padrão. Não foi adicionada rota para autorizar ou iniciar inferência real. O smoke test e os runners históricos continuam atrás do fluxo de admissão existente; nenhuma autorização foi concedida nesta tarefa.

## 2. Modelo de ameaças e achados RAP-AUD

| Achado | Situação final | Evidência principal |
|---|---|---|
| RAP-AUD-01 — provider mock | Resolvido | O serviço supervisionado aceita a classe exata `ScriptedMockProvider`, que recebe apenas resultados offline; marcadores, wrappers, subclasses e providers arbitrários são rejeitados. Sem fallback de provider real no modo mock. |
| RAP-AUD-02 — autorização | Resolvido | Confirmação local explícita, concessão opaca e de uso único vinculada a operação, sessão, limites, modelo e endpoint. API key não concede autorização. TTY e `os.getlogin()` são contexto local, não prova inequívoca de consentimento humano. |
| RAP-AUD-03 — admissão e orçamento | Resolvido | Reserva durável antes do provider, nunca reembolsada; uma tentativa por reserva; owner e estado ativo verificados. Não há retry implícito (`max_retries=0` no SDK). Testes cobrem concorrência, cancelamento, operação abandonada, chamadas contadas e runners. |
| RAP-AUD-04 — endpoint e segredo | Resolvido | Endpoint real canônico `https://integrate.api.nvidia.com/v1`, HTTPS obrigatório, userinfo/host/porta/caminho ambíguos rejeitados, redirects e proxies de ambiente desativados. Exceções e logs não expõem API key. |

### Isolamento da suíte

`brain/tests/conftest.py` bloqueia resolução DNS externa, conexões e binds IPv4/IPv6 fora de loopback, `sendto` UDP externo, além de APIs usuais de subprocesso e multiprocessing. A proteção cobre `socket.connect`/`connect_ex`, `asyncio` Selector e Proactor do Windows, `create_connection`, HTTPX mock e ASGI, preservando TCP de loopback. A configuração de testes desativa leitura de `.env` e remove `NVIDIA_API_KEY` do processo de teste.

Essa guarda é processual, não isolamento do sistema operacional. Extensões nativas, chamadas diretas a WinSock/Win32, mecanismos de processo fora das APIs interceptadas ou processos já existentes podem contorná-la. Nenhuma regra de firewall nem permissão persistente foi alterada.

Durante a primeira versão de um sentinela, o caminho Proactor do Windows escapou da interceptação e uma tentativa TCP para um endereço TEST-NET reservado a documentação (`198.51.100.10`) terminou em timeout do sistema antes de TLS/HTTP. Não houve chamada à NVIDIA ou a serviço real. A guarda Proactor foi corrigida; os sentinelas seguintes confirmaram bloqueio explícito antes da chamada de socket. Nenhuma tentativa desse tipo foi repetida.

## 3. Persistência, migração e concorrência

O schema agora é v7. A migração v7 é aditiva e formaliza a variante v6 que podia não conter `experiment_budgets.execution_owner`. Ela verifica a coluna e registra `schema_migrations` e `PRAGMA user_version` na mesma transação. Cada migração relê a versão depois de obter `BEGIN IMMEDIATE`, evitando repetição de DDL quando duas conexões iniciam juntas.

Testes descartáveis confirmaram:

- upgrade v5→v7 preserva orçamento, tentativas e histórico;
- upgrade das duas variantes v6, com e sem `execution_owner`;
- rollback da coluna e da versão após falha parcial da migração;
- reexecução segura da migração e abertura simultânea de duas conexões;
- reserva do último crédito por conexões SQLite independentes, sem ultrapassar o orçamento.

Reservas, tentativas e resultados ficam associados ao experimento e à sessão. `execution_owner` impede que outra instância reivindique ou finalize a operação. Uma operação persistida como `running` após interrupção abrupta não é retomada: novas chamadas ficam bloqueadas e exigem recuperação manual, sem reembolso de tentativas potencialmente enviadas.

Os bancos preexistentes em `data/` não foram abertos por serviços nem migrados. SHA-256 dos arquivos SQLite, WAL e SHM antes e depois das verificações permaneceu igual.

## 4. Regressão cognitiva

Os testes exercitaram percepção, campo de visão, alcance, validação de ação, movimento, inspeção, observação, memória, descobertas, objetivos, histórico, orquestração, auditoria e replay. A demonstração scripted reproduziu `approach → inspect → observe`: a raposa percebe a pedra, aproxima-se, inspeciona dentro do alcance, descobre basalto, persiste a descoberta e observa novamente. O resultado e a memória permanecem consistentes.

## 5. FastAPI, WebSocket e Godot

Os testes do backend validaram snapshots iniciais e após reconexão, sequência monotônica por sessão, isolamento, mensagens somente leitura, fila cheia, última posição e último ciclo. A reconexão restaura estado por snapshot e não reinicia ciclos nem repete ações.

Foi corrigida uma regressão no [LiveSocketClient.gd](../godot/scripts/LiveSocketClient.gd): `_open()` estava um nível fora da condição `retry_elapsed >= RETRY_SECONDS`, causando tentativas a cada frame. A chamada agora fica dentro do intervalo de dois segundos. A tentativa inicial permanece imediata; desconexão manual continua desativando `auto_reconnect`.

O executável não foi localizado no PATH, em locais usuais de instalação do Windows ou no projeto. Portanto, não houve validação visual desta execução. Os testes de integração do backend passaram, mas não substituem a observação gráfica.

### Procedimento manual visual

1. No Godot 4.4, abra `godot/project.godot` e selecione **Observação ao vivo**. Inicie o servidor mock com banco descartável, em PowerShell a partir de `brain`:

   ```powershell
   .\.venv\Scripts\python.exe -c "from pathlib import Path; from tempfile import gettempdir; import uvicorn; from app import live_demo_app as d; p=Path(gettempdir())/'raposa-007b2a-visual.sqlite3'; d.DATABASE_PATH=p; d.settings.memory_db_path=p; uvicorn.run(d.app,host='127.0.0.1',port=8000)"
   ```

2. Em outro PowerShell, crie uma sessão, conecte o viewer com seu ID e inicie três ciclos:

   ```powershell
   $s = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/live-demo/sessions
   $body = @{ cycles = 3 } | ConvertTo-Json
   Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/live-demo/sessions/$($s.session_id)/run" -ContentType 'application/json' -Body $body
   ```

3. Confirme movimento, descoberta de basalto, desconexão inesperada e reconexão com snapshot sem novo ciclo; pare e reinicie o viewer e abra o replay local. A demonstração permanece somente mock. O arquivo em `%TEMP%` é descartável; não use os bancos históricos.

## 6. Verificações e evidências

Ambas as execuções completas finais, independentes, usaram `brain/.venv/Scripts/python.exe -m pytest`, banco padrão separado em `%TEMP%`, `NVIDIA_API_KEY` removida do processo e guarda de rede ativa:

- Execução A: **187 aprovados**, zero falhas, skips ou xfails; 1.252 warnings.
- Execução B: **187 aprovados**, zero falhas, skips ou xfails; 1.252 warnings.
- `compileall -q brain/app brain/tests`: aprovado.
- `pip check`: “No broken requirements found.”
- Ruff: indisponível (`No module named ruff`); não instalado.
- Sentinelas: DNS externo, IPv4/IPv6 TCP, UDP, bind fora de loopback e subprocesso bloqueados; TCP loopback, `MockTransport` e `ASGITransport` preservados.
- Godot visual: pendente por falta do executável nesta máquina.
- Revisão independente: encontrou a corrida de migração e o retry Godot; ambos foram corrigidos. A revisão confirmou o retry dentro do intervalo de dois segundos após a correção.

Os warnings observados são de depreciação de `asyncio`/políticas no `pytest-asyncio`, conhecidos na baseline. Não foram suprimidos e nenhuma dependência foi atualizada.

## 7. Arquivos, decisões e limitações

Arquivos criados: `brain/tests/test_network_isolation.py` e este relatório. Arquivos modificados: `brain/app/memory/sqlite_store.py`, `brain/tests/test_sqlite_memory.py`, `brain/tests/test_e001_budget.py`, `brain/tests/conftest.py`, `godot/scripts/LiveSocketClient.gd`, `README.md` e `docs/rap-007b2a-supervised-execution.md`. Cópias anteriores dos arquivos modificados foram guardadas em `backups/rap-007b2a-final/`; não incluem `.env` nem bancos.

Decisões dentro da autorização fornecida: registrar schema v7 para consolidar a variante v6; adicionar a guarda processual de rede aos testes; corrigir o intervalo de retry Godot. Nenhuma dependência foi instalada, nenhum banco persistente foi alterado, nenhuma permissão persistente foi concedida, nenhum commit/push foi feito e nenhuma chamada real à NVIDIA foi realizada.

Limitações restantes: não há isolamento de rede de nível de sistema operacional; Ruff não estava instalado; Godot não pôde ser revalidado visualmente. A pendência visual deve ser concluída antes de qualquer experimento real que dependa da observação do viewer. O modo real continua bloqueado por padrão.

## 8. Recomendação

Pode-se avançar para planejamento da RAP-007B.2B sem iniciar inferência real. Conclua a verificação visual manual do viewer antes de qualquer experimento real que dependa dele. A RAP-007B.2B não foi iniciada nesta tarefa.
