# Project Vulpes V1 — operação supervisionada com provider real

> **Atualização 2026-12-02:** a primeira operação real (`025eefaaf0b64bf886ee72c3bd86de05`) foi executada e terminou `failed` após cinco falhas consecutivas. A sessão e o banco permanecem preservados. O comando histórico abaixo, quando executado, retoma a mesma existência, mas o launcher cria um **novo operation ID** e exige nova autorização TTY específica; a operação encerrada não pode ser reutilizada. Ver [diagnóstico da operação](project-vulpes-v1-first-real-operation-diagnosis.md). Nenhuma nova operação foi autorizada ou executada nesta correção.

> **Atualização 2026-12-03:** a nova operação `3ba281953c1c461ca11165a54021c46d` encerrou `limit_reached` ao reservar 117.431/120.000 tokens em nove chamadas. Seis ações válidas ocorreram; duas respostas foram JSON inválido e uma ação `approach` foi rejeitada por alvo indisponível. O ciclo seguinte foi bloqueado antes do transporte por saldo insuficiente; o runtime o registrou incorretamente como `provider_error` com diagnósticos velhos. Correção offline validada com 480 testes; a operação e seus registros permanecem intactos. O teto de 30 chamadas não significa que 30 serão possíveis sob a política conservadora de reserva. Ver [diagnóstico](project-vulpes-v1-second-real-operation-diagnosis.md). Outra operação exige novo escopo e autorização TTY.

## Estado

No checkpoint original deste relatório, a integração NIM estava implementada e validada exclusivamente com `httpx.MockTransport`, ainda sem chamadas reais. A operação supervisionada ocorreu depois e está registrada no aviso no início e no diagnóstico vinculado; não use o status histórico como status atual. O modo real não inicia por fallback e cada nova operação exige autorização local renovada.

Provider fixo nesta implementação:

- Provider: NVIDIA NIM.
- Modelo: `nvidia/nemotron-3-ultra-550b-a55b`.
- Endpoint: `https://integrate.api.nvidia.com/v1`.

## Escopo e salvaguardas

Uma autorização cobre um único `operation_id` e vincula sessão, agente, ambiente, provider, modelo, endpoint e todos os limites. O processo imprime o escopo e solicita uma frase aleatória derivada do ID e hash; a confirmação exige stdin/stdout TTY. A API key só é carregada depois dessa confirmação. A key nunca é incluída no snapshot/ledger.

O ledger SQLite schema 20 reserva o slot de chamada e o teto conservador de tokens antes do transporte. Tentativas falhas são contabilizadas e não reembolsadas; não há retry. Uso informado pelo provider é registrado para reconciliação. O mutex do sistema operacional impede operações reais concorrentes mesmo com bancos SQLite diferentes. Ao reiniciar, operação autorizada/ativa vira `interrupted`; retomar a existência não restaura autorização nem chama o provider.

Limites por operação: 1–10.000 chamadas, 1–1.000.000 tokens reservados, 1–3.600 segundos ativos, 1–604.800 segundos simulados e 1–10.000 slots cognitivos. A configuração também respeita o limite cumulativo de inferências da existência. A política para custo é não estimar até haver uma tabela de preço confiável. O limite de falhas consecutivas é conservador e fixo em cinco.

O limite de token reservado usa tamanho UTF-8 do prompt mais margem fixa e toda a saída máxima configurada. É deliberadamente conservador; o ledger nunca reduz reserva não utilizada.

## Operação offline

O smoke desta continuação usou somente banco descartável `artifacts/project-vulpes/real-provider-integration-smoke.sqlite3`, três ciclos e provider offline. Snapshot serializado registrou sessão `7300e8bcead54fd9829c6b2747dbfbd6`, três ciclos confirmados, posição (9,0), relógio +9 s. O processo Godot iniciou com renderer Compatibility; a nova janela não apareceu na enumeração do controle gráfico, então não se certificou visualmente a conexão desta execução.

Na validação do fluxo real, o percurso API de autorização/reserva/admissão/validação/contabilização foi executado com provider NVIDIA construído sobre `MockTransport`. Foi observada uma chamada simulada; teste de orçamento provou que tokens acima do teto são rejeitados antes de qualquer transporte. Isso não comprova a disponibilidade do serviço remoto.

## Comandos Windows

Na raiz do checkout, usar um banco próprio (o default também é dedicado, mas explicitar o arquivo ajuda a separar existência de testes/histórico):

```powershell
# Criar existência offline persistente
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-offline --database .\brain\data\vulpes-v1-existence.sqlite3 --cycles 1000 --timeout-seconds 3600

# Recuperar a mesma existência offline; use o Session ID mostrado no primeiro início
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-offline --database .\brain\data\vulpes-v1-existence.sqlite3 --resume-session <SESSION_ID> --cycles 1000 --timeout-seconds 3600
```

Preparar futura operação real nova ou recuperação de existência persistida, sempre com orçamento finito:

```powershell
# Nova existência; todas as cinco cotas são obrigatórias
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-real --database .\brain\data\vulpes-v1-existence.sqlite3 --real-max-calls 10 --real-max-tokens 20000 --real-max-real-seconds 600 --real-max-sim-seconds 86400 --real-max-actions 20

# Existência anterior; retomada não retoma autorização anterior
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-real --database .\brain\data\vulpes-v1-existence.sqlite3 --resume-session <SESSION_ID> --real-max-calls 10 --real-max-tokens 20000 --real-max-real-seconds 600 --real-max-sim-seconds 86400 --real-max-actions 20
```

Esses comandos **não foram executados** nesta implementação, pois isso poderia iniciar tráfego real após a frase de autorização. Para uma operação futura, em PowerShell interativo, o operador pode carregar a chave sem eco nem argumento de linha de comando e iniciar uma operação limitada assim:

```powershell
$secret = Read-Host 'NVIDIA_API_KEY' -AsSecureString
$secretPtr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
    $env:NVIDIA_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($secretPtr)
    & .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-real --database .\brain\data\vulpes-v1-existence.sqlite3 --real-max-calls 10 --real-max-tokens 20000 --real-max-real-seconds 600 --real-max-sim-seconds 86400 --real-max-actions 20
} finally {
    Remove-Item Env:NVIDIA_API_KEY -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($secretPtr)
    $secret.Dispose()
}
```

O launcher mostra o snapshot e os limites, então o backend exibe a frase específica para digitação no terminal. Essa confirmação autoriza múltiplas decisões somente dentro daquele escopo. `p` pausa, `r` retoma a mesma operação pausada, `x` cancela; Ctrl+C fecha o launcher e encerra a autorização sem renovação. Fechar o Godot interrompe a operação real. Reiniciar exige um novo `operation_id`, limites e confirmação.

Não use `setx` nem argumentos de linha de comando para a chave. A presença de uma chave no ambiente não equivale a autorização.

## Validação e limites atuais

- Suite completa `brain/`: **473 passed, 2.468 warnings**.
- `test_persistent_real_operation.py`: **7 passed**; cobre transporte mock, falha sem reembolso, teto de tokens/tempo simulado, TTY obrigatório, restart e mutex do SO.
- `compileall`: passou.
- `pip check`: `No broken requirements found`.
- Godot 4.4 headless, `SimulationWorld3D` project path: exit code 0.
- `git diff --check`: passou antes das atualizações documentais; repetir após finalizar docs.
- Nenhuma chamada externa, chave real, inferência real ou crédito NVIDIA.
- Revisão independente: não obtida; limite de threads ativos impediu criar um agente testador. Revisão local não substitui auditoria independente.
- Sem execução real, não se validaram credencial, TLS, comportamento/rejeições do endpoint remoto nem utilização real reportada.
- A nova janela Godot do smoke atual não foi visível na enumeração CUA; integração gráfica atual não certificada.
- Sono, clima, recursos dinâmicos, abrigos funcionais, sobrevivência longa e observatório completo permanecem pendentes conforme checklist V1.

Consulte `project-vulpes-v1-implementation-checklist.md` para o estado requisito a requisito. A V1 geral continua **PARCIAL / NÃO APTO**.

### Verificação operacional adicional — 2026-12-02

- Godot 4.4 encontrado e executado no caminho já configurado como padrão pelo launcher: `C:\Users\User\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64.exe`. O console correspondente também existe. Não foi instalada outra versão nem foi necessário definir `RAPOSA_GODOT_EXE` para o launcher atual.
- Smoke gráfico atual, somente offline, em `artifacts/project-vulpes/v1-operational-verify-20261202.sqlite3`: launcher iniciou backend e Godot, o snapshot mostrou estado `Live sincronizado`, Environment ID funcional e convenção espacial v2. Três ciclos limitados moveram a raposa de (0,0) para (9,0); heading/yaw e animação Walk acompanharam o estado autoritativo. Relógio avançou 9 s; energia mudou de 100 para 80,5 e fome/sede segundo a fisiologia V2. Nenhuma decisão foi inferida externamente.
- Retomada gráfica do mesmo banco e sessão `2ad705f0d7794bffb9ea0c0065c9d466`: snapshot recuperou (9,0) sem iniciar ação sozinho; após um ciclo offline chegou a (12,0), com tick e tempo consistentes. Uma captura foi inspecionada na janela viva, mas não foi arquivada como PNG. Os controles `p`/`r` não foram exercitados manualmente nesta sessão.
- Ambos os launchers iniciados neste smoke foram encerrados; a porta 8120 ficou livre. Janelas de replay histórico preexistentes foram preservadas. No fechamento do Godot surgiram avisos de vazamento de textura GL (107/108, 21.844 bytes cada); são conhecidos e não bloqueantes nesta execução, mas a causa não foi determinada.
- Existência criada em banco experimental dedicado `artifacts/project-vulpes/real-first-existence-proposed-20261202.sqlite3`, sessão `2f288330db254ae1aef7b54b2a6e9e20`, Environment ID `rap-world-001-geography-v2-ecosystem-v1-physiology-v2`, spawn oficial, relógio dia 1 às 08:00, saúde/energia 100, fome 20, sede 25, perfil neutro e sem experiências adquiridas. A operação real posterior está encerrada; veja o diagnóstico abaixo.
- Orçamento proposto para autorização futura: **30 chamadas, 120.000 tokens reservados, 1.800 s reais, 43.200 s simulados e 30 slots de ação**. A reserva de tokens é conservadora (bytes UTF-8 do contexto + margem + saída máxima) e pode interromper antes das 30 chamadas; não há preço confiável para estimar custo monetário.
- Suíte completa atual de `brain/`: **473 passed, 2.468 warnings**. Testes direcionados anteriores do provider/launcher: **9 passed**. `compileall`, `pip check` e `git diff --check` haviam passado antes deste adendo; repetir verificações finais após editar documentação.
- Revisão independente não obtida: limite de threads ativos impediu iniciar outro testador. A revisão local do código não substitui uma revisão independente.
- Nenhuma chamada externa, credencial carregada, inferência real ou crédito NVIDIA. O transporte remoto, chave, TLS e utilização reportada pelo endpoint continuam sem validação real. A campanha offline r9 malsucedida não bloqueia a preparação do provider, mas a cognição real ainda não foi demonstrada.

O runtime gráfico offline e a retomada básica foram validados. Isto não equivale à aprovação geral da V1.0 nem à execução real supervisionada.

### Preparação operacional futura — não executar nesta tarefa

O launcher aceita `RAPOSA_GODOT_EXE` e já contém o caminho encontrado acima como fallback. Para PowerShell, na raiz do projeto:

```powershell
$env:RAPOSA_GODOT_EXE = 'C:\Users\User\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64.exe'
```

No comando real, a credencial deve ser inserida em prompt oculto na mesma janela, sem `setx` nem argumento CLI. O bloco completo e o escopo dos valores propostos são registrados no relatório de continuidade e deverão ser copiados somente quando o operador decidir iniciar a operação. Não execute automaticamente após restart.

Comandos offline reproduzíveis (não contatam NIM):

```powershell
# Criar existência offline descartável
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-offline --database .\artifacts\project-vulpes\offline-existence.sqlite3 --cycles 3 --timeout-seconds 120

# Recuperar: substituir pelo Session ID impresso na criação
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-offline --database .\artifacts\project-vulpes\offline-existence.sqlite3 --resume-session <SESSION_ID> --cycles 1 --timeout-seconds 120
```

Para nova operação futura, o comando abaixo recupera a sessão existente e prepara um **novo** escopo. O launcher primeiro mostra o snapshot e aguarda Enter; a autorização TTY de frase específica ocorre depois e, se confirmada pessoalmente, inicia chamadas reais. `p` pausa, `r` retoma a mesma operação ainda autorizada no processo atual e `x` interrompe. Fechar o viewer também interrompe. Retomada após reinício exige nova operação e nova autorização; não há renovação automática. Não execute o comando até revisar e aprovar pessoalmente o novo escopo.

Comando PowerShell completo para a existência **já preparada** (com credencial apenas em memória do processo PowerShell):

```powershell
$env:RAPOSA_GODOT_EXE = 'C:\Users\User\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64.exe'
$secret = Read-Host 'NVIDIA_API_KEY' -AsSecureString
$secretPtr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
    $env:NVIDIA_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($secretPtr)
    & .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py --mode existence-real --database .\artifacts\project-vulpes\real-first-existence-proposed-20261202.sqlite3 --resume-session 2f288330db254ae1aef7b54b2a6e9e20 --real-max-calls 30 --real-max-tokens 120000 --real-max-real-seconds 1800 --real-max-sim-seconds 43200 --real-max-actions 30
} finally {
    Remove-Item Env:NVIDIA_API_KEY -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($secretPtr)
    $secret.Dispose()
}
```

Esse comando não referencia nem reinicia a operação falha: o launcher cria outro ID ao preparar a autorização. O limite histórico de saída era 384; o valor atual carregado localmente é 768 tokens por resposta. O novo valor é exibido no escopo antes da confirmação TTY. O teto total de tokens deve ser revisado separadamente; o limite anterior de 120.000 não foi alterado por esta correção.

Para preparar outra existência nova, use outro arquivo SQLite nunca usado e substitua `--resume-session ...` por `--start-time 08:00 --physiology-contract-version 2`. Não reutilize o banco da existência preparada para criar uma segunda raposa. A API key ficará brevemente como variável de ambiente do processo PowerShell e seus filhos durante a execução; o launcher só inicia o runtime provider após confirmação TTY. O operador deve confirmar que está numa janela PowerShell local interativa e revisar no terminal sessão, ambiente, modelo e cotas antes de digitar a frase dinâmica.
