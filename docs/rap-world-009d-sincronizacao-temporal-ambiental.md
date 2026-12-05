# RAP-WORLD-009D — Sincronização temporal e ambiental

**Resultado: AGUARDANDO DECISÃO ARQUITETURAL.** A auditoria não encontrou no backend um relógio de dia ou uma relação entre ticks simulados e tempo civil. A integração temporal autoritativa não foi implementada. O horário atmosférico do Godot continua exclusivamente visual, e o modo integrado agora o identifica como não sincronizado.

## Escopo e preservação

O working tree já continha alterações e arquivos não rastreados das RAP-WORLD-009A até 009C. Eles foram preservados. Antes das edições desta etapa, foi criado `backups/RAP-WORLD-009D-pre-change/` com cópias dos cinco arquivos preexistentes que esta etapa altera. SHA-256 dos originais copiados:

| Arquivo | SHA-256 antes desta etapa |
|---|---|
| `godot/scripts/SimulationWorld3D.gd` | `BE1C9234A709498C9A83C3C5E15C4BDC45C09D3AA0F57A5BC25E885516C20D68` |
| `docs/knowledge/INDEX.md` | `A6F1A2420350E30DE13384A59AABD577AFD8206778D31C72E6AF35D03FA12390` |
| `docs/knowledge/PROJECT_STATE.md` | `5D76EF8EA8DE792787C1F9C45AA4A9A3F8CBF5CBBB4F86B99F9C8C874DEF6810` |
| `docs/knowledge/ROADMAP.md` | `B945475F372D75B0E114167560AB3BA654F33111454286C76E84ED18DB0C982B` |
| `godot/scripts/AtmosphereInspectionPanel.gd` | `8926B554F2E0222AEC634CE9CD5B59AC863B4A67463CD3A386FCC2B76968C3B0` |

Nenhum arquivo do backend, banco, manifesto, protocolo, composição do mundo, animação, câmera ou memória foi alterado. Não houve chamada de provider, serviço live ou experimento.

## 1. Auditoria temporal do backend

### Tempo simulado

`PerceptibleWorldState.tick` em `brain/app/schemas/contracts.py` é inteiro e não declara unidade física. `SimulationWorld` mantém o contador em `brain/app/simulation/world.py`; ações discretas o avançam. `wait(ticks)` e `rest(ticks)` avançam o número solicitado; outras ações avançam conforme sua semântica. `ActionExecutionResult` e transições biológicas expõem ticks avançados, não segundos.

O relatório `docs/rap-008-biological-needs.md` e `brain/app/simulation/biology.py` definem fome, sede, metabolismo e recuperação de descanso por tick. Isso é tempo discreto autoritativo para as regras existentes, mas não determina duração civil de um tick ou hora do dia.

### Tempo de parede e processamento

`issued_at`, `completed_at`, timestamps dos ciclos e `LiveEvent.timestamp` são `datetime` UTC. No hub `brain/app/live/events.py`, o timestamp do envelope é gerado ao publicar; `sequence` ordena eventos da sessão. Esses campos não avançam o mundo nem especificam horário solar. A duração/latência de inferência mede processamento e não tem contrato de conversão para ticks ou tempo biológico. `asyncio.sleep(0)` entre ciclos é cooperação do scheduler, não relógio da simulação.

### Resultado da auditoria

Não foi encontrado estado autoritativo para segundos transcorridos no mundo, dia atual, `day_fraction`, duração de um dia virtual, velocidade de relógio, pausa temporal, ou avanço de tempo durante processamento/desconexão. Também não existe vínculo definido entre timestamps UTC e `tick`.

## 2. Auditoria temporal do Godot

`godot/scripts/DayNightPreview3D.gd` mantém `day_fraction` em `[0,1]`, interpola iluminação, céu, estrelas, névoa e aparência da água. A reprodução local usa `preview_hours_per_second`; ela é desligada por `set_day_fraction()` e pode ser pausada. O painel `AtmosphereInspectionPanel.gd` oferece ajuste manual, presets e velocidade e declara que não avança o tempo da simulação. Não foi encontrada persistência do horário visual.

`SimulationWorld3D.gd` apresenta o horário derivado de `day_fraction`. O `SimulationLiveAdapter3D.gd` recebe snapshot, posição, heading e eventos de ação; não consome campo temporal nem chama a API atmosférica. Entrar no modo integrado desativa a demonstração da raposa, mas não transforma nem sincroniza o relógio atmosférico. A prévia atmosférica pode ser alterada localmente ou reproduzida sem autoridade do backend.

**Correção visual desta etapa:** em modo integrado, o horário do painel mostra `HH:MM (visual; sem sincronização)`. Fora do integrado mantém o rótulo HH:MM. O painel atmosférico independente também informa que sua prévia local não avança nem sincroniza o tempo lógico. Os controles continuam sendo apresentação local e não produzem mudanças na simulação.

## 3. Separação dos relógios

| Conceito | Evidência atual | Autoridade e uso |
|---|---|---|
| Tempo real | Relógios UTC nos timestamps | Metadado de emissão/conclusão/publicação; não equivale a tempo do mundo |
| Tempo computacional | Latência do provider/ciclo e scheduler assíncrono | Métrica de processamento; não converte para tempo biológico |
| Tempo da simulação | `tick` e `ticks_advanced` | Autoritativo no backend; unidade discreta sem equivalência civil |
| Tempo de apresentação | `day_fraction`, velocidade de preview, animação e interpolação | Local ao Godot; sem efeito lógico e sem sincronização atual |

## 4. Matriz de compatibilidade

| Campo/mecanismo | Origem e unidade | Persistência/disponibilidade | Uso no Godot | Classificação |
|---|---|---|---|---|
| `tick` | Backend, inteiro discreto | Presente na percepção/ciclo; snapshot live expõe contexto espacial conforme contrato atual | Informativo; não inferir segundos nem dia | Compatível com adaptação apenas como contador |
| `ticks_advanced` | Backend, quantidade inteira por ação | Resultado/transição da ação; não é relógio civil | Diagnóstico, sem dirigir `day_fraction` | Compatível com adaptação apenas como contador |
| `wait.ticks` / `rest.ticks` | Backend, quantidade discreta | Parâmetros da ação | Não converter em duração visual ou biológica local | Compatível como semântica discreta; conversão civil não implementada |
| `issued_at` / `completed_at` | UTC | Modelos de ação/ciclo | Diagnóstico de parede; não calcular avanço lógico por diferença | Compatível com adaptação para exibição, não para sincronizar o sol |
| `LiveEvent.timestamp` | UTC do envelope de publicação | Eventos live, snapshots; sequência separada | Não usar como hora solar | Compatível com adaptação para diagnóstico |
| `sequence` | Inteiro de ordenação de sessão | Eventos/snapshot | Ordenação/reconexão já existente | Compatível; não temporal |
| `day_fraction` | Godot, fração visual de 0 a 1 | Cena/configuração e controles locais; sem persistência lógica | Atmosfera e painel | Compatível apenas como apresentação, explicitamente não sincronizada |
| Dia, elapsed simulation time, day length, clock rate | Não encontrado no contrato | Ausente de snapshots/eventos | Não pode ser sincronizado | **Não implementado** |

## 5. Snapshots, eventos e reconexão

O snapshot existente reconcilia estado espacial e a sequência live. Não traz relógio do mundo. Atualizações incrementais conhecidas transportam ação/pose e timestamp UTC do envelope, sem hora simulada. Logo, duplicação, lacuna, desconexão ou reconexão não podem ser usados para extrapolar tempo lógico. O estado visual atmosférico anterior permanece apenas estado de apresentação; não é reconciliado pelo snapshot.

Se uma futura especificação aprovar o relógio, o snapshot deverá ser a base de reconciliação após conexão/reconexão. Eventos duplicados/out-of-order devem respeitar as salvaguardas de sequência já existentes; lacunas devem levar à recuperação pelo snapshot, não à invenção de tempo. Sem dado temporal válido, o viewer deve permanecer marcado como não sincronizado e não extrapolar a hora lógica.

## 6. Decisão arquitetural e alternativas

Não alterar unilateralmente o contrato compartilhado. A decisão conjunta deve definir primeiro se o mundo terá um relógio civil e como ele se relaciona com o tempo discreto já usado por ações e biologia. Questões ainda sem resposta incluem: duração do dia virtual; se o relógio avança por tick ou por tempo de parede; se continua durante inferência, pausa ou desconexão; tratamento de ações rejeitadas; reset e persistência por sessão; e relação, se alguma, com ciclos sazonais.

Alternativas para aprovação conjunta:

1. **Manter apenas ticks discretos:** nenhuma hora do dia autoritativa; atmosfera permanece visual independente. Menor mudança e nenhuma equivalência artificial.
2. **Relógio determinístico por ticks:** o contrato define duração de tick/dia virtual e política de pausa; backend calcula o estado temporal e o fornece em snapshot/eventos. Impacta semântica temporal/biológica e exige revisão da frente cognitiva.
3. **Relógio contínuo de simulação:** backend mantém tempo decorrido/dia virtual independente do custo computacional, com política explícita de pausa, persistência e reconexão; snapshots são autoritativos e o Godot só interpola visualmente entre confirmações. Também exige revisão conjunta das regras biológicas e de sessão.

Recomendação: decidir primeiro se a pesquisa precisa de horário solar lógico. Se sim, especificar um contrato temporal versionado (separado da versão WebSocket) com unidades e semântica inequívocas, autoridade backend, comportamento de pausa/reset e snapshot. Só então adaptar o Godot. A inclusão de `day_fraction` isolada, sem regras de avanço e reconciliação, não é suficiente.

## 7. Arquivos criados e modificados

- Modificados `godot/scripts/SimulationWorld3D.gd` e `godot/scripts/AtmosphereInspectionPanel.gd`: status explícito de tempo visual não sincronizado no modo integrado e no painel atmosférico.
- Criado `godot/tests/validate_rap_world_009d_visual_time.gd`: verificação headless do rótulo visual e sua mudança ao entrar em modo integrado.
- Criado este relatório.
- Atualizados `docs/knowledge/INDEX.md`, `PROJECT_STATE.md` e `ROADMAP.md` para registrar a conclusão da auditoria e a decisão pendente.
- Criado backup específico com hashes acima.

## 8. Validação e baseline

Baseline antes da alteração, no working tree herdado: suíte Python **301 passed, 1.819 warnings**; validadores Godot RAP-WORLD-009C, 009B, 008 e 007E passaram. Os avisos Python são de depreciação do `pytest-asyncio`.

Validações após a alteração:

- Godot 4.4 headless específico 009D: passou; `integrated_clock=explicitly_unsynchronized | backend_contract=absent`. Confirmou o sufixo no diagnóstico, a nota não sincronizada do painel atmosférico e a faixa válida do relógio visual.
- Regressão 009C: passou (sete ações, rejeição/falha neutras, duplicados, interrupção e snapshot).
- Regressão 009B: passou (v1/v2, oito direções, reconexão por snapshot, demonstração bloqueada e ambiente incompatível rejeitado).
- Regressão 008: passou; oito câmeras, três interfaces, uma raposa, 112 lotes e 10.009 instâncias.
- Regressão 007E: passou; uma raposa, 112 lotes, ações/câmeras e toggle de demonstração.
- Suíte Python completa final: **301 passed, 1.819 warnings**, em 31,55 s; mesma contagem da baseline, sem falhas novas. Os warnings são os avisos conhecidos de depreciação do `pytest-asyncio`.
- `compileall -q app tests`: passou.
- `pip check`: `No broken requirements found`.
- `git diff --check`: passou; Git emitiu somente avisos de conversão LF→CRLF em arquivos preexistentes do working tree.

Uma tentativa inicial apontou para um caminho de executável Godot inexistente; a pasta real do binário foi localizada e todas as validações listadas acima foram executadas com sucesso. Não foi necessário alterar configuração nem instalar ferramenta.

## 9. Limitações e dependências

- Não existe sincronização temporal autoritativa; o céu não representa um estado lógico confirmado pelo backend.
- O tick não possui equivalência civil e a biologia é parametrizada por tick; mudar isso exige aprovação conjunta antes de tocar contratos/regras.
- O painel mantém ajuste e prévia locais; durante integração, o status agora torna explícita a falta de sincronização.
- Não foi feita captura gráfica nesta etapa; a mudança é um rótulo técnico já verificado headless.
- Não houve revisão independente runtime; a auditoria do backend e Godot foi realizada por subagentes em leitura estática, com conclusões incorporadas. O teste runtime foi executado localmente.
- Nenhuma chamada real à NVIDIA/provider; nenhum crédito consumido; nenhum banco ou registro histórico alterado.

**Próxima etapa:** nenhuma autorizada por este relatório. A decisão de contrato temporal requer aprovação conjunta; RAP-WORLD-009E não foi iniciada.
