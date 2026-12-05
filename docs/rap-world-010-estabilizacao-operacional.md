# RAP-WORLD-010 — Estabilização operacional

## Resultado

Foi adicionado um launcher local simples para Windows em `brain/run_world_010.py`, reutilizando a aplicação mock existente (`app.live_demo_app:app`), o manifesto funcional v1, a sessão temporária SQLite do serviço e a cena `SimulationWorld3D.tscn`. O modo mock usa somente `ScriptedMockProvider`, escuta em loopback e limita a execução a 1–3 ciclos. Nenhuma dependência foi adicionada.

O launcher não lê `.env`; também remove do ambiente do processo backend variáveis cujo nome contém `NVIDIA`. A aplicação mock usa provider offline explícito e um banco temporário. O launcher mantém referências apenas aos processos que inicia e limpa esses PIDs ao encerrar. Ele não oferece retomada de sessão após reinício: cada execução mock cria uma sessão temporária nova.

## Requisitos

- Windows.
- Python do ambiente existente `brain/.venv`.
- Executável Godot 4.4 instalado no caminho padrão do launcher ou definido em `RAPOSA_GODOT_EXE`.
- Projeto e manifesto `godot/data/ecosystem_initial_v1.json` presentes.

Não são necessárias credenciais NVIDIA, internet ou instalação de pacotes para iniciar a demonstração/mock.

## Modo demonstração

No PowerShell, na raiz do projeto:

```powershell
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode demo
```

Isso abre `res://scenes/SimulationWorld3D.tscn` sem iniciar backend nem exigir conexão. Os controles locais existentes permanecem disponíveis.

## Modo simulação mock

```powershell
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode mock --cycles 3 --port 8120
```

O launcher verifica porta e manifesto, inicia a API mock em `127.0.0.1`, cria uma sessão descartável `world3d` às 06:00 e abre o Godot. No HUD do Godot, informe o `Session ID` mostrado no terminal e a porta `8120`; conecte. Depois, volte ao terminal e pressione Enter para executar até três ciclos. O viewer permanece aberto até ser encerrado pelo operador. `--cycles` aceita somente 1, 2 ou 3; a porta pode ser alterada com `--port`.

Para usar outro executável Godot nesta janela PowerShell:

```powershell
$env:RAPOSA_GODOT_EXE = 'C:\caminho\Godot_v4.4.exe'
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode demo
```

O modo mock segue o mesmo override. Encerre o viewer normalmente; Ctrl+C cancela o launcher. O cleanup envia Ctrl-Break aos processos próprios e, se necessário, usa fallback sobre os PIDs exatos iniciados pelo launcher. Não encerra processos do Godot/backend que já estavam rodando.

## Testes

Na raiz:

```powershell
& .\brain\.venv\Scripts\python.exe -m pytest .\brain\tests -q
& .\brain\.venv\Scripts\python.exe -m compileall .\brain\app .\brain\run_world_010.py
& .\brain\.venv\Scripts\python.exe -m pip check
```

Testes específicos do launcher:

```powershell
Set-Location .\brain
& .\.venv\Scripts\python.exe -m pytest .\tests\test_world_010_launcher.py -q
```

## Diagnóstico operacional

- **Porta ocupada:** escolha outra porta com `--port`; o launcher não encerra quem a estiver usando.
- **Godot ausente:** defina `RAPOSA_GODOT_EXE` para o executável instalado.
- **Viewer fechou antes de conectar:** o launcher aborta e limpa o backend temporário; nenhuma ação/ciclo é enviado.
- **Falha de conexão:** confirme que o HUD usa o Session ID desta execução e a porta indicada no terminal; o servidor aceita somente loopback.
- **Reinicialização:** iniciar novamente cria uma sessão e um banco descartáveis novos. Não representa retomada integral do mundo anterior.

## Validação e limites

- Suíte Python completa: 367 aprovados. Teste focado do launcher: 7 aprovados, incluindo porta, cleanup dos PIDs próprios, código de saída do Godot, aborto antes da conexão e saída do viewer durante o job.
- Smoke do backend mock: API iniciou, `/health` respondeu, manifesto foi carregado e a sessão descartável foi criada. O teste terminou por EOF do terminal antes da conexão do viewer; **nenhum ciclo foi iniciado**. O encerramento confirmou a aplicação mock parada e a porta liberada.
- A revisão independente não encontrou problemas concretos nos 7 testes e nos caminhos correspondentes; não executou runtime Godot/WebSocket.
- Nenhuma sessão gráfica integrada completa foi repetida nesta etapa. As evidências integradas anteriores permanecem em [RAP-WORLD-009F](rap-world-009f-experimento-integrado.md).
- Benchmark histórico comparável disponível: Godot 4.4/OpenGL Compatibility, RX 580 2048SP, 1280×720, VSync, 10 s; 60,09–60,20 FPS e 16,61–16,64 ms/quadro; sincronização inicial 33 ms; reconexão 69–80 ms. Não foi refeito porque processos gráficos já estavam em execução no ambiente, o que contaminaria a medição.
- Aviso `pytest-asyncio` depreciação continua não impeditivo. Vazamentos de texturas GL e avisos do editor (`Progress dialog`, `MultiMesh.set_transform_format`) permanecem como ressalvas conhecidas sem causa confirmada nesta etapa.
- Não foram executadas chamadas reais à NVIDIA. Manifestos, bancos históricos, geografia e composição ambiental não foram alterados.

## Próxima etapa

RAP-WORLD-010 está concluída com ressalvas operacionais documentadas. Não há autorização implícita para iniciar outra RAP ou inferência real.

## Continuidade V1.0: existência offline persistente

O launcher agora possui o modo offline persistente que usa outro serviço e banco dedicado, separado do mock temporário acima. Este fluxo é parte da continuidade Project Vulpes V1.0, não altera a demonstração histórica:

```powershell
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-offline --cycles 1000 --timeout-seconds 3600
```

O comando cria uma existência em `brain/data/vulpes-v1-existence.sqlite3`; ele não executa providers externos. Após exibir o Session ID, conecte o Godot pelo HUD ao loopback/porta informados e pressione Enter no terminal. A operação é limitada a 1–10.000 ciclos e até 3.600 segundos.

Para retomar, informe explicitamente o mesmo Session ID:

```powershell
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-offline --resume-session <SESSION_ID> --cycles 1000 --timeout-seconds 3600
```

O resume carrega pose, fisiologia, recursos e relógio persistidos e permanece sem executar ciclos até o operador conectar o viewer e confirmar no terminal. Fechar o viewer encerra somente os processos criados por essa instância do launcher. A API local inclui pause e diário, mas a interface de operação completa no Godot ainda não existe. Não use `--mode mock` para retomar uma existência; esse modo continua temporário e limitado a três ciclos.

Na continuação V1, o limite cumulativo padrão é 100.000 ciclos/inferências offline por existência; configure na criação com `--max-total-cycles N` (1–1.000.000). O orçamento SQLite schema 16 não é renovado ao pausar ou retomar. O teto por operação permanece 10.000 ciclos/3.600 segundos. Limites de tokens/custo não se aplicam ao provider determinístico offline e não habilitam provider real.
