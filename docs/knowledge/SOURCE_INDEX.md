# Índice de fontes e cobertura

Última consulta da RAP-MIG-001: 2026-11-29. Os IDs abaixo são identificadores recuperados pelo Codex; links não implicam que o histórico foi exportado ou copiado para outro ambiente.

## Conversas Codex

| ID | Título | Cobertura e nota |
|---|---|---|
| `01a2284b-2554-7193-b388-a4b463f1cc55` | Inventariar conversas do Project Vulpes | Conversa desta investigação, em andamento; não é fonte de implementação. |
| `01a2232b-f7c5-71b2-8f43-9b59a9ed5d76` | Corrigir regressão gráfica da vegetação | Seis turnos acessíveis; cursores internos não totalmente percorridos. Contém RAP-WORLD-006A/006A.1, 007A e mensagem final sobre uso de outros chats. |
| `01a22829-bf6e-7330-8b14-2481f0ed11eb` | Corrigir regressão gráfica da vegetação | Cinco IDs de turnos coincidem com a anterior; subconjunto sobreposto. Sem campo `history_base` no retorno disponível; sem conteúdo exclusivo identificado no trecho lido. |
| `01a222ba-afb3-7322-bba8-28bb018ffeff` | Integrar caverna TRELLIS.2 | Oito turnos, seis cursores internos. Correções e validações não concluídas visualmente em algumas últimas alterações. |
| `01a21dc8-7755-77c2-ada9-90478b03568b` | Refinar estruturas naturais Low Poly | Nove turnos, oito cursores; cursores dos três turnos mais recentes percorridos. Inclui pedido do GLB de caverna pelo operador e falha nativa que impediu validação final do mapa/bake/FPS. |
| `01a21d8f-2889-7181-8deb-0afda56f9572` | Construir cavernas e abrigos naturais | Dois turnos; cursor interno restante não foi completamente percorrido. RAP-WORLD-005 concluída; 005B começou nessa conversa. |
| `01a21341-65c5-70d1-8944-d339f9b34d05` | Concluir RAP-007B.2A | 32 turnos; páginas de turnos percorridas até `nextCursor: null`; vários cursores internos não exauridos. Histórico abrange E-004/005/006, RAP-008–013 e etapas visuais. |
| `01a21305-aefb-7212-8a3a-b3027c39a04e` | Auditar RAP-007B.2A | Três turnos; cursores internos percorridos até o fim. Outputs extensos de comandos não foram incluídos. Preserva auditoria inicial e FIX.1/FIX.2. |
| `01a20698-04a0-7960-a89b-3fb3a19cfadc` | Criar fundação do backend Python | 20 turnos em duas páginas; páginas anteriores esgotadas. Cursores internos permanecem em muitos turnos; recuperação focou finais/evidências. |

Datas de atividade por sessão e cronologia resumida estão em [TIMELINE](TIMELINE.md) e no relatório RAP-MIG-001 desta conversa.

## Conversas ChatGPT

| ID | Título | Cobertura e nota |
|---|---|---|
| `6b086274-77d8-83e9-a523-24bb3d44388c` | World Design 3D | Turnos textuais acessíveis; anexos visuais não vieram no retorno. Fonte para preferência 3D e plano de animações. |
| `6b03a454-70d0-83e9-b34e-7adb0f7d792f` | Para posts | Turnos textuais acessíveis; anexos não incluídos. Complementar/editorial, não especificação. |
| `6b059d4c-a4d0-83e8-b295-97210a077bfc` | Engenharia e Cognição | Conteúdo textual recuperado após corrigir o ID. Fonte para separação de responsabilidades e intenção do operador. |

Histórico arquivado relacionado não apareceu nas listagens acessíveis. Históricos de conversas e seus anexos não foram exportados nesta RAP.

## Documentos técnicos e código

- Arquitetura/cognição: [RAP-003](../rap-003-perception-actions.md), [RAP-004](../rap-004-persistent-memory.md), [RAP-005](../rap-005-cognitive-cycle.md), [RAP-006](../rap-006-lab.md), [RAP-006.2](../rap-006.2-available-actions.md), [RAP-008–013](../rap-008-biological-needs.md).
- Segurança: [RAP-007B.2A supervisionada](../rap-007b2a-supervised-execution.md), [FIX.2](../rap-007b2a-fix2-security.md), [consolidado](../rap-007b2a-final.md).
- Experimentos: [E-001](../experiments/E-001.md), [E-002](../experiments/E-002.md), [E-003 A](../experiments/E-003-phase-A.md), [E-003 B](../experiments/E-003-phase-B.md), [E-004](../rap-007b2c-e004-real-experiment.md), [E-005](../e005-motivated-behavior-experiment.md), [E-006](../e006-learning-and-spatial-memory-experiment.md).
- Mundo visual: relatórios RAP-WORLD-001 a 007A relacionados em [WORLD_3D](WORLD_3D.md#relatórios-de-referência), código `godot/` e importador [world3d.py](../../brain/app/simulation/world3d.py).
- Código de contratos: [contracts.py](../../brain/app/schemas/contracts.py); verificar também `brain/app/cognition`, `memory`, `providers` e `simulation`.

## Lacunas e rastreabilidade

- Itens internos/outputs de várias sessões Codex não foram recuperados; mensagens, cursor e resumo não equivalem a transcript completo.
- Imagens/anexos do ChatGPT não foram disponibilizados pelo leitor. Asset fornecido pelo operador tem relatório de integração, mas a conversa não substitui verificação da licença no arquivo correspondente.
- A API não expôs `history_base` para os dois registros de vegetação; a relação é inferida somente pela coincidência dos turnos/itens visíveis.
- Métricas de relatórios são evidência histórica reportada; não foram comparadas a bancos nem reproduzidas nesta tarefa.
- Estado do working tree é mutável. O status observado em 2026-11-29 não deve ser tomado como status futuro.
