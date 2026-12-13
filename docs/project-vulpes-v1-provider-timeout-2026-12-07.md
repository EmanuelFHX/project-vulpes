# Project Vulpes V1.0 — timeout do provider — 2026-12-07

## Diagnóstico da operação 6

Auditoria somente leitura do banco `real-first-existence-v3-20261204.sqlite3`:

- Operação `5347dd87437b4c84bfa54f26665dab56`: status persistido `cancelled`, encerrada pelo operador; 3 chamadas reservadas, 36.247 tokens reservados, 0 tokens reportados, 3 slots de ação reservados. Não há utilização conhecida para reconciliar, por isso as reservas de tokens permanecem conservadoras.
- Tentativas 1 e 2 terminaram `failed` após 60,015 s e 60,033 s. Os ciclos registram latências de 59.744 ms e 60.000 ms, respectivamente, sem `finish_reason`, uso de tokens ou resposta final persistida. A tentativa 3 também foi fechada como falha no ledger no instante da interrupção; seu ciclo ficou `interrupted`, sem latência ou resposta. Não há evidência para classificá-la como timeout de leitura/conexão distinto.
- O ciclo persistido não contém tipo/etapa do erro. Portanto, não é possível separar retrospectivamente timeout de leitura HTTP do deadline externo de 60 s. O corpo integral do request/response não foi persistido; as métricas sanitizadas de tamanho estão abaixo e o ledger conserva reservas estimadas por chamada.
- Métricas sanitizadas persistidas mostram prompts de 11.188, 11.169 e 11.169 caracteres (limite 12.000); não foi necessário ler nem reproduzir o conteúdo do prompt. O scope histórico não contém o timeout configurado, então 60 s é o limite efetivo observado no wrapper, mas não há prova de eventual override HTTP via ambiente.
- A operação 5, mesmo modelo e configuração então vigente de 60 s, reservou 9 tentativas. As inferências com latência registrada ficaram entre 2,89–8,35 s; houve uma resposta estratégica rejeitada e depois um ciclo barrado antes de nova ação por tempo simulado. Isso demonstra que o timeout não é universalmente curto; não prova que as falhas da operação 6 foram do provider externo.
- A contrapressão é aplicada antes de novos ciclos, não dentro da chamada HTTP. O runtime espera serialmente cada inferência; não foi encontrada evidência de interferência do agendador ou da fila visual no transporte.

## Correções

- `NVIDIA_TIMEOUT_SECONDS` configura o timeout da requisição (padrão 60 s; faixa validada de >0 a 3.600 s). HTTPX usa timeout de conexão limitado a 10 s ou ao timeout configurado, e o limite restante é aplicado à leitura/envio/pool. Redirects e retries do SDK continuam desativados.
- O timeout faz parte do escopo canônico persistido, é exibido na preparação/autorização TTY e é comparado à configuração antes de autorizar. Alterar a variável depois de preparar a operação invalida a autorização; reinícios não autorizam operações.
- O deadline externo usa o menor entre o tempo real restante autorizado e timeout HTTP + 250 ms, permitindo que o HTTPX classifique primeiro o timeout normal sem ultrapassar o teto global. Se o SDK converter o cancelamento global em outro erro, a expiração do deadline ainda é detectada. Tentativas falhas/canceladas registram uso desconhecido e não devolvem tokens.
- Uma falha de provider numa operação real encerra aquela operação após o primeiro erro; não inicia outro ciclo cognitivo automaticamente. Nova tentativa exige operação e autorização pessoal próprias. Não há ação fallback. O modo offline conserva sua política de falhas existente.
- Eventos efêmeros do ciclo indicam início/fim da inferência, duração, estado e etapa sanitizada. O Observatório distingue espera, timeout, indisponibilidade, bloqueio e interrupção; após encerramento usa o motivo sanitizado do ciclo, sem confundir conexão com execução ativa.

## Validação e preservação

- Testes direcionados de provider, ledger, runtime cognitivo e eventos: 61 aprovados, incluindo cancelamento do operador durante request bloqueado e preservação da reserva.
- Suíte Python completa com o guard de rede do `tests/conftest.py`: 541 passed, 2.711 warnings (principalmente depreciação de `pytest-asyncio`/Starlette); executada antes do teste dedicado de cancelamento, que foi validado isoladamente junto aos módulos afetados.
- Godot 4.4 headless `test_cognitive_observatory_tabs.gd`: PASS, incluindo apresentação do timeout final. `compileall`, `pip check` e `git diff --check`: PASS.
- Teste de timeout global simulado confirma cancelamento limitado, tentativa falha e reserva não reembolsada. Testes existentes cobrem timeout de conexão e leitura com `httpx.MockTransport`.
- Integridade SQLite observada: `PRAGMA integrity_check = ok`. O relógio segue em elapsed `18.351.000.000 us`, revision 23; o último ciclo/ação autoritativos são anteriores à operação 6. Nenhum ciclo desta operação executou ação ou avançou o relógio.
- SHA-256 do arquivo principal após a operação do usuário e a inspeção read-only: `64ad2d595ddcff6c43816a8011599c65c1473767526c25e8a1049dc1db4ed0b5`. O valor difere do checkpoint da operação 5; não se atribui essa diferença à correção atual nem se declara identidade binária entre checkpoints. O arquivo SQLite original não foi aberto para escrita por esta tarefa.
- Zero chamadas NVIDIA nesta continuação. A operação 6 não foi repetida.
- Revisão independente: apontou inicialmente que `provider_error` poderia iniciar outra inferência. A correção encerra a operação persistente no primeiro erro; re-revisão estática aprovou com ressalva de que depende de `result_error` continuar sanitizado. O teste de ciclo único e a validação Godot foram executados localmente.

## Timeout recomendado e próxima operação

Manter 60 s como padrão é proporcional aos sucessos observados da operação 5 e evita prolongar uma espera sem evidência de que isso resolveria a ocorrência. `NVIDIA_TIMEOUT_SECONDS=90` pode ser configurado antes de preparar uma futura operação se o operador preferir tolerância maior; esse valor passa a integrar o escopo e continua subordinado ao limite global. Aumentar o timeout não garante resposta e não reduz reserva de tokens.

Comando de preparação para uma futura operação — não executado nesta investigação:

```powershell
$env:NVIDIA_TIMEOUT_SECONDS = '60'
& .\brain\.venv\Scripts\python.exe .\brain\run_world_010.py `
    --mode existence-real `
    --database .\artifacts\project-vulpes\real-first-existence-v3-20261204.sqlite3 `
    --resume-session 2f288330db254ae1aef7b54b2a6e9e20 `
    --real-max-calls 30 `
    --real-max-tokens 120000 `
    --real-max-real-seconds 1800 `
    --real-max-sim-seconds 43200 `
    --real-max-actions 30
```

O comando apenas prepara uma operação no launcher. A autorização continua manual no TTY e não é concedida automaticamente por configuração, retomada ou chave presente. Esta tarefa não iniciou outra operação.
