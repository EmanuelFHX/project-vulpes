# RAP-012 — Personalidade e adaptação comportamental

## Escopo e interpretação

A RAP-012 acrescenta tendências comportamentais computacionais persistentes ao ciclo cognitivo. Elas não representam diagnóstico psicológico, personalidade humana validada, emoção, consciência ou vontade subjetiva. O modelo não é treinado nem tem seus pesos alterados.

O perfil é uma projeção pequena, derivada de experiências confirmadas pelo ambiente. Ele informa o contexto cognitivo, mas não escolhe ações, muda as regras físicas ou altera prioridades motivacionais. O `SimulationWorld` permanece autoritativo.

## Características e parâmetros

O componente em `app.behavior.profile` centraliza a escala e a adaptação:

| Característica | Evidência positiva atualmente aceita |
| --- | --- |
| `curiosity` | Descoberta presente no ciclo e confirmada nos registros de inspeção e descoberta do SQLite. |
| `caution` | Efeito direto de uma ação que reduziu saúde, confirmado por evento biológico persistido e associado ao mesmo `action_id`. |
| `persistence` | A mesma ação teve novo resultado válido enquanto o mesmo objetivo permaneceu ativo em experiências distintas. Isso registra repetição observável, não prova progresso do objetivo. |
| `familiarity` | Interação bem-sucedida com alvo que já possuía uma interação válida registrada. |
| `flexibility` | Uma ação diferente teve êxito após falha ambiental de pré-condição, sob o mesmo objetivo. Falhas de provider ou de contrato não contam. |

Valores iniciais são 50 em escala de 0 a 100. A configuração define dois sinais independentes concordantes por alteração, passo de um ponto e saturação a no máximo 15 pontos de distância do valor inicial (35–65 com a configuração atual). Não há aleatoriedade nem decaimento temporal. Um sinal contraditório sintético é capaz de revisar o valor gradualmente; as regras de produção não geram contraevidência quando a observação não distingue a causa com segurança.

A ausência de descoberta, uma ação inválida, uma pré-condição não atendida isoladamente, falha do provider, resposta inválida, cancelamento ou erro de persistência não alteram o perfil. Em particular, falha técnica não é atribuída ao comportamento da raposa.

## Evidência, proveniência e idempotência

O adaptador consulta o ciclo final persistido e verifica os eventos da mesma sessão, agente e experimento. Descobertas precisam coincidir com linhas duráveis vinculadas a uma inspeção; consequências fisiológicas precisam coincidir com `biological_events`, `action_id` e transição do ciclo. O rationale do provider não é usado.

O schema v13 adiciona `behavior_profiles`, `behavior_processed_experiences`, `behavior_processed_cycles` e `behavior_adjustments`. Cada ajuste registra agente, sessão de origem, experiência/ciclo, característica, valores anterior e posterior, tick, justificativa determinística e evidência. Chaves únicas por perfil/experiência/característica e por ciclo processado impedem duplicação.

O perfil é isolado por `agent_id` e `experiment_id`. Entre sessões, só é recuperado quando o `learning_continuity_id` explícito é o mesmo; sem ele, o escopo é a sessão. A memória comportamental não é compartilhada automaticamente entre agentes ou experimentos. Ciclos finalizados sem marcador podem ser reconciliados na próxima execução iniciada pelo operador. A reconciliação considera somente ciclos iniciados depois da criação do perfil, evitando reaprender retroativamente registros anteriores à RAP-012. Perfil, evidências, marcador e payload do ciclo são atualizados em uma transação; uma falha permite reconciliar os registros duráveis depois, sem repetir ação ou inferência. Mudanças recuperadas emitem eventos na sessão ativa antes do próximo `cycle.started`. A migração v12→v13 é aditiva e testada em banco temporário. Nenhum banco experimental ou histórico foi aberto para migração nesta entrega.

## Integração cognitiva e orçamento de contexto

Antes de construir a decisão, o orquestrador carrega somente os cinco valores arredondados. O contexto marca o perfil como tendência e informa que ele não prescreve ações. A avaliação motivacional não recebe o perfil e suas prioridades não são alteradas.

O limite global continua em 12.000 caracteres. Se necessário, a compactação existente remove detalhes opcionais e mantém o perfil junto aos dados atuais essenciais; o JSON inteiro é serializado e não é truncado. As métricas locais incluem o tamanho do perfil, o tamanho total, a diferença de caracteres atribuível ao perfil no mesmo contexto já compactado e o tamanho serializado por seção. São caracteres, não estimativas de tokens. Nenhuma inferência foi usada para medir consumo.

Os ciclos persistem o perfil compacto e os ajustes recentes. A consolidação ocorre depois do resultado físico confirmado e não chama o modelo. Se a atualização do perfil falhar, o erro é registrado sem repetir ação ou inferência.

## Eventos e visualização

O evento `cycle.started` inclui o perfil da decisão. Alterações persistidas publicam `behavior.trait.changed`, com ciclo/experiência, característica, valor anterior/posterior, justificativa e perfil compacto. Snapshots incluem `behavior` com valores, contagens e até cinco mudanças recentes. Replay e reconexão apenas leem esses registros; não reaplicam experiências. Payloads históricos continuam aceitos porque os novos campos do `CycleRecord` têm valores padrão. O Godot atualiza o perfil exibido também ao receber uma alteração recuperada.

O painel de aprendizado do Godot mostra o perfil e as alterações recentes; o log ao vivo mostra cada ajuste. O Observatório apresenta perfil e proveniência no detalhe do ciclo. Ambos são somente leitura.

## Demonstrações determinísticas

Os testes RAP-012 em `tests/test_behavior_profile.py`, `tests/test_behavior_persistence.py` e `tests/test_live_websocket.py` cobrem os dez cenários solicitados:

| Cenário | Evidência testada |
| --- | --- |
| A — Perfil inicial | Nova identidade começa neutra e permanece inalterada sem evidência. |
| B — Exploração | Duas descobertas persistidas elevam curiosidade em um ponto; a primeira sozinha não altera o perfil. |
| C — Familiaridade | Repetições de interação bem-sucedida com alvo conhecido sustentam a alteração gradual. |
| D — Flexibilidade | Ação alternativa válida após pré-condição ambiental falha gera evidência; a falha isolada não altera perfil. |
| E — Adversidade | Somente consequência de saúde confirmada em evento biológico pode sustentar cautela. |
| F — Identidades divergentes | Histórico de uma identidade não afeta outra identidade no mesmo banco. |
| G — Continuidade | Perfil é recuperado em sessão ligada explicitamente à mesma identidade/continuidade. |
| H — Estabilidade | Reforço repetido é limitado; evidência em sentido contrário revisa um ponto após o limiar. |
| I — Contexto limitado | Perfil compacto, JSON válido, métricas por seção e contexto abaixo de 12.000 caracteres. |
| J — Idempotência | Mesmo ciclo não conta evidência duas vezes; reconexões não criam experiência nem alteração. |

Essas demonstrações verificam o funcionamento da infraestrutura. Não comprovam comportamento emergente ou autonomia.

## Validação

Usar o ambiente virtual existente, sem instalar dependências:

```powershell
cd %PROJECT_ROOT%\brain
.\.venv\Scripts\python.exe -X utf8 -m pytest tests\test_behavior_profile.py tests\test_behavior_persistence.py tests\test_live_websocket.py -q
.\.venv\Scripts\python.exe -X utf8 -m pytest -q
.\.venv\Scripts\python.exe -X utf8 -m compileall -q app
.\.venv\Scripts\python.exe -m pip check
```

A proteção de rede dos testes remove `NVIDIA_API_KEY`, bloqueia DNS e conexões externas e permite somente loopback. Testes usam providers offline e SQLite descartável.

Validação Godot headless:

```powershell
$godotData = Join-Path $env:TEMP ('rap012-godot-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $godotData | Out-Null
$env:APPDATA = $godotData
& '%USERPROFILE%\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64.exe' --headless --path %PROJECT_ROOT%\godot --quit-after 5
```

## Limitações e decisões

- Os nomes das características são rótulos de software, não medidas psicométricas.
- Os parâmetros (limiar 2, passo 1, saturação ±15) são valores experimentais de engenharia, não parâmetros biologicamente validados.
- O atual perfil recebe somente sinais positivos quando a causalidade observável é defensável. Regras para reduzir características aguardam evidências objetivas melhores; a revisão negativa é testada com entrada sintética controlada.
- Nenhuma prioridade motivacional é alterada; apenas o contexto cognitivo recebe o perfil.
- Não há chamada real à NVIDIA, execução autônoma contínua ou alteração de bancos históricos.
- A migração v13 é validada em banco temporário; bancos históricos permanecem sem alteração.

## Resultado da entrega

Baseline antes da implementação: **275 testes aprovados**. Validação final: **295 aprovados**, zero falhas/skips/xfails, com **1.819 warnings** de depreciação do `pytest-asyncio`; `compileall` e `pip check` passaram. Ruff não está instalado e não foi instalado. A suíte foi executada com a proteção de rede externa existente e loopback temporário.

Revisão independente do testador: **APROVADO** após duas rodadas de correções. A primeira revisão encontrou riscos de transação dividida, continuidade e atualização visual; a segunda verificou correções na validação de descobertas da sessão de origem e publicação dos eventos de recuperação.

Godot 4.4 headless validou o projeto sem erros de script. A execução headless sem editor passou usando `APPDATA` temporário descartável. A execução headless do editor terminou com código 0 e sem erros de parsing, embora tenha impresso mensagens ambientais de safe-save e progress dialog. A janela já aberta estava em replay/debug E-003; após recarregar os arquivos do disco, permaneceu um replay antigo, sem sessão RAP-012 ao vivo. A sobreposição de rótulos espaciais observada nessa janela foi reduzida: os marcadores do mapa agora são curtos e os detalhes ficam em tooltip. A validação visual dinâmica do perfil/evento requer um viewer conectado a uma sessão atual e fica como ressalva, não como falha do backend.

Nenhuma chamada real à NVIDIA foi feita. Demonstrações e testes usaram mocks e bancos temporários. Bancos persistentes e registros históricos não foram alterados.
