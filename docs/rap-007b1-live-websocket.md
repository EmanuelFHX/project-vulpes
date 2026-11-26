# RAP-007B.1 — FastAPI para Godot em tempo real

> Registro histórico da implementação original. A RAP-007B.2B integrou esta demonstração ao `SupervisedExecutionService`, substituiu o provider e mudou o banco da demo para um `TemporaryDirectory`. Para arquitetura e comandos vigentes, consulte [rap-007b2b-supervised-cognitive-execution.md](rap-007b2b-supervised-cognitive-execution.md). Nenhum banco histórico precisa ser migrado ou reutilizado.

## Arquitetura

O backend continua sendo a autoridade do mundo e da cognição. `LiveEventHub` publica eventos observáveis por sessão e mantém uma sequência crescente. O orquestrador recebe uma função publicadora, sem depender do FastAPI ou da interface. Falhas de transporte são isoladas do ciclo. Cada cliente Godot conecta em modo somente leitura a uma sessão específica.

Para demonstrações, `app.live_demo_app` fornece uma aplicação local separada com `ScriptedLiveDemoProvider`. Ela reutiliza `CognitiveOrchestrator`, executor e SQLite; não é um segundo motor de simulação. O provedor escolhe ações a partir da percepção e disponibilidade fornecidas pelo contexto. O banco usado é `data/experiments/RAP-007B1-live-demo.sqlite3`, separado dos bancos de experimentos anteriores.

## Mensagem WebSocket v1

Rota: `ws://127.0.0.1:8000/ws/sessions/{session_id}`.

Envelope JSON:

```json
{
  "schema_version": 1,
  "session_id": "uuid",
  "event_id": "uuid",
  "sequence": 1,
  "event_type": "session.snapshot",
  "timestamp": "2026-11-23T12:00:00Z",
  "payload": {}
}
```

A sequência começa em 1 para cada sessão e aumenta para cada mensagem publicada. `session.snapshot` comunica o estado observável atual e a última sequência publicada. O snapshot inclui posição/orientação disponíveis, objetos visíveis ou já conhecidos, objetivo atual, último ciclo concluído e sequência. Sem sessão ativa, o servidor envia snapshot de espera explícito e encerra a conexão. Nenhum snapshot inclui estado oculto.

Eventos emitidos pelo fluxo, somente após o marco de persistência correspondente: `cycle.started`, `decision.accepted`, `action.started`, `action.rejected`, `action.completed`, `discovery.recorded` e `cycle.completed`. Rejeição não é apresentada como sucesso. Uma descoberta só é transmitida depois de o resultado e a descoberta terem sido persistidos.

## Transporte, ordem e recuperação

O hub usa filas por sessão e publicação sem espera por renderização. Filas limitadas cheias são descartadas; o cliente deve reconectar e receber snapshot atualizado. Uma conexão recebe somente o fluxo do ID solicitado. A rota valida a sessão, aceita apenas conexões locais e não interpreta mensagens do Godot como comandos; qualquer mensagem de cliente encerra a conexão.

O cliente valida versão, sessão e sequência. Duplicatas e números antigos são ignorados. Diante de lacuna, fecha a conexão e reconecta para sincronizar por snapshot, sem solicitar ou repetir ações. Reconectar e reiniciar o viewer não iniciam ciclos.

## Demonstração local (mock)

Em um terminal na raiz do projeto:

```powershell
brain\.venv\Scripts\python.exe -m uvicorn app.live_demo_app:app --app-dir brain --host 127.0.0.1 --port 8000
```

O aplicativo de demonstração é configurado sem ler `.env` e usa somente o provedor mock. Iniciar o servidor não começa ciclos. Criar sessão explicitamente:

```powershell
$session = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/live-demo/sessions
$session.session_id
```

No Godot, abra `godot/project.godot`, escolha **Observação ao vivo**, cole o `session_id` e pressione **Conectar**. A conexão apenas observa. Para executar explicitamente até três ciclos simulados, em outro terminal:

```powershell
$body = @{ cycles = 3 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/live-demo/sessions/$($session.session_id)/run" -ContentType 'application/json' -Body $body
```

Consulte o job retornado:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/live-demo/sessions/$($session.session_id)/runs/<job_id>"
```

A sequência determinística desta demonstração foi `approach → inspect → observe`; a descoberta de basalto foi publicada somente após a inspeção. Para produção, o backend principal usa a mesma rota observadora e publica eventos do orquestrador em execução. Não configure o provedor real para a demonstração.

## Modo replay

O seletor separa **Replay local** de **Observação ao vivo**. O replay continua lendo os dados exportados de E-003 Fase B. Trocar de modo limpa o estado do outro modo para que eventos ao vivo não sejam aplicados ao replay nem vice-versa.

## Testes e validação

- Testes de contrato, sequência, filas, isolamento, sessão de espera, conexão somente leitura e três ciclos do provider mock: `brain/tests/test_live_websocket.py`.
- A suíte completa, compileall e `pip check` foram executados para esta entrega; nenhum teste usa NVIDIA.
- Validação GUI com Godot 4.4: três ciclos renderizados até sequência 16; movimento após aproximação; descoberta de basalto após inspeção; reconexão restaurou snapshot com posição `x=2.05` e último ciclo concluído; o processo foi reiniciado e o replay local voltou a abrir.
- A verificação final do replay e o reinício do visualizador foram feitos sem rodar novos ciclos. O banco E-003 histórico não foi usado pela demonstração.

## Limitações

- O mapa é uma representação visual simplificada, com objetos genéricos e sem colisão/navegação 3D.
- Objetos ao vivo sem geometria fornecida pelo backend são posicionados visualmente a partir da percepção disponível; isso é apenas apresentação.
- Eventos são mantidos em memória no hub; após reinício do servidor, o snapshot reidrata o estado consultável, mas não há replay do fluxo efêmero anterior.
- Telemetria de latência/tokens aparece como nula com o provider mock.
- A reconexão automática vale para perdas inesperadas. O botão de desconectar define `auto_reconnect=false`, fecha a conexão atual e não tenta reconectar enquanto o modo ao vivo estiver selecionado.

## Próximos passos

A preparação de execuções supervisionadas foi implementada em [RAP-007B.2A](rap-007b2a-supervised-execution.md), sem chamadas reais à NVIDIA e sem alterar o visualizador. Refinamento visual, lifecycle de sessão e snapshot/histórico mais rico permanecem como trabalho futuro.
