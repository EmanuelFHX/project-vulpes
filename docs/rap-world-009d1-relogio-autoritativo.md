# RAP-WORLD-009D.1 — Relógio autoritativo da simulação

**Veredito técnico: APTO COM RESSALVAS NÃO IMPEDITIVAS.** Relógio temporal por sessão, persistência, avanço transacional por ação tentada, contrato temporal no WebSocket v1 e adaptação atmosférica Godot foram implementados e verificados em mock. Nenhuma inferência real foi executada.

## Preparação e preservação

O working tree já continha alterações e arquivos não rastreados das etapas 009A–009D; foram preservados. Backup específico criado em `backups/RAP-WORLD-009D1-pre-change/`, com hashes em `SHA256SUMS.txt`. Na verificação final do inventário, a cópia pre-change de `brain/tests/test_sqlite_memory.py` foi complementada reconstruindo o arquivo e revertendo somente os hunks 009D.1 identificados; o hash foi registrado. Portanto, esse arquivo não é uma captura byte-a-byte independente feita antes da edição, embora o diff conhecido da etapa tenha sido isolado. A baseline anterior registrada foi 301 testes aprovados e 1.819 warnings. Testes de persistência usam bancos temporários. Não houve chamadas NVIDIA/provider, consumo de créditos, alteração de bancos históricos, `git reset`, `git clean` nem instalação de dependências.

## Arquitetura e contrato

`brain/app/simulation/clock.py` implementa `simulation_time` versão 1, independente do protocolo WebSocket, da convenção espacial e da biologia. A representação persistida usa microssegundos inteiros e contém sessão, ambiente, versão, duração do dia, dia/horário inicial, elapsed, limites solares e política de duração. Dia corrente, horário, fração e período solar são derivados, evitando fontes de verdade duplicadas.

Padrões: 86.400 segundos por dia, dia 1, início 06:00. Horário inicial pode ser configurado em `Settings` ou no live demo (`start_time`). Períodos e fronteiras padrão: madrugada até 05:00, amanhecer até 07:00, manhã até 12:00, tarde até 17:00, entardecer até 19:00 e noite até 24:00. Não há astronomia real ou conversão de UTC.

O relógio só avança quando `world.execute` retorna `succeeded` ou `failed` de uma ação tentada e o resultado é confirmado. Tick sozinho, latência, renderização, animação, desconexão e tempo offline não avançam o relógio. `rejected` antes/na validação permanece sem avanço. O Godot nunca incrementa tempo lógico.

## Política inicial de durações

Valores configuráveis; não são metabolismo nem velocidade de animação. Conversão determinística por Decimal para microssegundos.

| Ação | Duração | Base |
|---|---:|---|
| `observe` | 30 s | Fixa; não há duração dinâmica no contrato. |
| `inspect` | 120 s | Fixa; não há medida de duração semântica. |
| `approach` | 1 s/m, base 0 | Distância efetivamente retornada pelo backend, não velocidade visual. |
| `eat` | 60 s | Fixa; não depende de quantidade ou metabolismo. |
| `drink` | 30 s | Fixa; não depende de consumo. |
| `wait` | 60 s por tick solicitado | Regra específica configurável da ação; tick não tem equivalência universal. |
| `rest` | 3.600 s por tick solicitado | Regra específica configurável; não altera recuperação biológica. |

Resultado `succeeded`: duração e resultado persistidos atomicamente. Rejeição: duração zero. Falha após tentativa: usa a política configurada da ação; não aplica efeitos biológicos locais. Falha de persistência/cancelamento não avança relógio isoladamente e bloqueia repetição ambígua. Falha parcial contendo eventos ou transição biológica é recusada: o contrato atual não define sua persistência. Resultado parcial apenas com posição confirmada pode ser guardado no ciclo e a duração de `approach` usa o deslocamento efetivo. Interrupção antes da execução não avança.

## Idempotência e persistência

Schema 14 adiciona `simulation_clocks` e `simulation_time_advances`, sem reescrever sessões existentes. O avanço é único por action ID e cycle ID. Uma transação SQLite compara ambiente, sessão, revisão, elapsed anterior e duração, e confirma resultado/ciclo/eventos aplicáveis e relógio juntos. O runtime atualiza o clock em memória somente após commit. Reexecução idêntica de ciclo finalizado é idempotente; resultado, parâmetros, eventos, estado, transição biológica e avanço temporal divergentes são rejeitados.

Relógios são associados à sessão e environment ID. Sessões novas recebem relógio; sessões antigas sem relógio continuam históricas/sem contrato temporal e não são migradas. Reabrir sessão com registro recupera o clock sem avanço offline. Nenhum replay E-003 ou memória espacial foi convertido.

## Comunicação e snapshots

WebSocket permanece v1. Snapshots do live demo e controller normal incluem o estado temporal; o snapshot do controller lê estado, clock e sequência sob lock de execução. Campo ausente em sessão histórica é omitido, sem `null` ou inferência. Eventos carregam o estado correspondente quando o relógio existe. Payload inclui versão/IDs, elapsed, duração do dia, configuração inicial, valores derivados, limites solares, revisão, última ação/ciclo/duração e `origin=backend_action_commit`.

## Godot e atmosfera

`godot/scripts/SimulationTimeVisualAdapter3D.gd` valida versão, sessão, ambiente, tipos, intervalos, coerência de dia/horário/fração, limites e período solar derivado. Rejeita payload contraditório, origem não autorizada e versão desconhecida; ignora duplicatas/antigos e aguarda snapshot após lacuna. `SimulationLiveAdapter3D.gd` encaminha snapshot/eventos pelo cliente existente. Snapshot reconcilia imediatamente; evento pode interpolar visualmente em transição curta, sem criar relógio ou consequências locais. A revisão mais recente prevalece.

No modo integrado, o estado recebido dirige `day_fraction`; controles de preview são bloqueados. No modo de demonstração, o ciclo visual existente permanece local e identificado como visual. Se não há contrato temporal (ex. sessão histórica), a interface indica não sincronizado/desconectado e não extrapola.

## Preservação cognitiva e biológica

Tempo não foi adicionado à percepção, prompt ou memória espacial. Ciclos cognitivos permanecem independentes. Taxas metabólicas, fome, sede, energia, ticks, regras de `eat`/`drink`/`rest` e efeitos existentes não foram alterados. Não são aplicados efeitos biológicos adicionais por segundos simulados.

## Arquivos

- Novos: `brain/app/simulation/clock.py`, testes de relógio/integração, `godot/scripts/SimulationTimeVisualAdapter3D.gd` e `.uid`, validadores e captura mock 009D.1, este relatório.
- Alterados: configuração, modelos/ciclo/controller cognitivo, persistência SQLite, LiveDemo/API/snapshots, testes de memória/WebSocket, scripts/cena Godot de ambiente vivo e atmosfera, índice, estado e roadmap.
- Backup: `backups/RAP-WORLD-009D1-pre-change/`.

## Validação

Baseline: 301 passed / 1.819 warnings. Testes focados de relógio/WebSocket: **25 passed**. Suíte completa final: **340 passed, 1.927 warnings em 28,62 s**. `compileall`, `pip check` e `git diff --check` passaram. Testes usam a proteção de rede do projeto e provider mock.

Godot headless: adaptador temporal 009D.1, estado visual 009D, regressões 009C, 009B, 008 e 007E passaram. Os validadores confirmaram 8 câmeras, 1 raposa, 112 lotes e 10.009 instâncias. Capturas não headless foram geradas no Godot 4.4 Compatibility com AMD RX 580, usando payloads temporais mock:

| Captura | Arquivo |
|---|---|
| Amanhecer | [PNG](../godot/screenshots/rap-world-009d1-amanhecer.png) |
| Manhã | [PNG](../godot/screenshots/rap-world-009d1-manha.png) |
| Meio-dia | [PNG](../godot/screenshots/rap-world-009d1-meio-dia.png) |
| Entardecer | [PNG](../godot/screenshots/rap-world-009d1-entardecer.png) |
| Noite | [PNG](../godot/screenshots/rap-world-009d1-noite.png) |
| Dia 2 | [PNG](../godot/screenshots/rap-world-009d1-transicao-dia-2.png) |

As capturas demonstram mudança técnica da atmosfera a partir do estado temporal recebido; não representam aprovação artística humana. Ao encerrar o processo gráfico foram observados dois avisos de textura GL (IDs 107/108, 21.844 bytes cada, `drivers/gles3/storage/utilities.cpp:77`); origem não determinada e não corrigida.

## Revisão e ressalvas

O testador independente realizou revisão estática em três rodadas. Apontou snapshot temporal do controller regular, replay idempotente divergente, descobertas não comparadas, validação do período solar e, por fim, revisou o tratamento de falha em sessão histórica sem relógio. Os itens foram corrigidos; a revisão final aprovou e não encontrou blockers. Revisão **estática aprovada**, não runtime; os testes foram executados separadamente neste workspace.

Ressalvas: contrato ainda não representa falha parcial com eventos/efeitos biológicos; durações de referência são política configurável a calibrar; warnings GL seguem sem causa identificada; capturas não foram aprovadas artisticamente. Nenhuma chamada real à NVIDIA/provider ocorreu. **RAP-WORLD-009E não iniciada.**
