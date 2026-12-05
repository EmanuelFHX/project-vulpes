# RAP-WORLD-009A.1 — Compatibilização e exportação geográfica

**Estado:** exportado e validado tecnicamente; integração WebSocket não iniciada.
**Data:** 2026-11-30

## Resultado

Foi gerado `godot/data/world3d_vulpes.json` a partir da fonte geográfica da cena `WorldGeography3D.tscn`, usando o exportador de autoria existente e o contrato Python `World3DManifest` (schema 1). O manifesto passa pelo schema e instancia `SimulationWorld` temporário em memória. A resolução integral da máscara caminhável coincide com o sampler do Godot. Contudo, a convenção cardinal norte/sul do mundo atual não coincide semanticamente com o conversor do contrato: **não considerar a posição geográfica pronta para sincronização espacial até que o responsável aprove uma solução de orientação**. Nenhum backend, schema, cena, terreno, manifesto histórico ou banco foi alterado.

## Preparação e preservação

O working tree inicial já continha alterações documentais da auditoria 009A (`docs/knowledge/{INDEX,PROJECT_STATE,ROADMAP}.md` modificados e `docs/rap-world-009a-auditoria-integracao.md` não rastreado); foram preservadas. Backup específico criado em `backups/RAP-WORLD-009A1-pre-change/` para `godot/scripts/World3DAuthoring.gd`. SHA-256 do original e cópia (`backups/RAP-WORLD-009A1-pre-change/godot/scripts/World3DAuthoring.gd`): `96BB20D3BC64AED78AD8B893DA3D05D13F1912A340616C787D32F5890CEAD2DE`. O script original terminou idêntico ao backup. Não houve operações destrutivas do Git.

## Manifesto anterior e causa da ausência

- `godot/scenes/WorldGeography3D.tscn` configura o exportador para `res://data/world_geography_001.json`, com `environment_id=rap-world-001-geography-v1`.
- `World3DAuthoring.gd` mantém como default histórico `res://data/world3d_demo.json`; o demo Python resolve seu default para `godot/data/world3d_demo.json`.
- A documentação RAP-013 registra o fluxo e esse default histórico; RAP-WORLD-001 registra a cena geográfica e seu próprio caminho.
- O teste `godot/tests/validate_world_geography_001b.gd` usa `.rap-world-001b-validation.json` temporário e o remove por padrão.
- A busca no workspace, backups e histórico local (`git log --all -- <caminhos>`) não encontrou nenhum dos dois manifestos históricos. A regra `.gitignore` não os ignora. Não foi possível provar a causa operacional original além da divergência de nomes/caminhos documentada; os artefatos não estavam no workspace nem no histórico consultado.

O caminho novo e inequívoco é `godot/data/world3d_vulpes.json`; ele não sobrescreve os caminhos históricos. A rotina backend aceita `--manifest` (`brain/app/experiments/world3d_demo.py`).

## Fonte geográfica e contrato

A hierarquia executada é `SimulationWorld3D.tscn` → `FoxWorldMovementPreview3D.tscn` → `WorldGeography3DDecoratedOptimized.tscn` → `WorldGeography3D.tscn`. A fonte de relevo e caminhabilidade é `GeographyTerrain3D.gd`, não a posição da câmera nem a vegetação. A cena define relevo de 250 m, grade de geração de 2 m, seed 13001, altura de montanha 30 m e raiz sem deslocamento; seus limites são X/Z −125…125 m. `GeographyWorldAuthoring.gd` sobrescreve a amostragem base para consultar `height_at()` e `is_walkable_at()` no mesmo sampler usado pela geografia. Portanto, o `World3DAuthoring.gd` base é **compatível com adaptação** e sua extensão geográfica concreta é **compatível** com o terreno atual. A ferramenta nova apenas configura essa cena existente e executa o exportador; o arquivo base foi preservado.

O contrato em `brain/app/simulation/world3d.py` usa `schema_version=1`, `coordinate_system=godot_xz_to_python_xy_v1`, metros, bounds com exatamente `min_x,max_x,min_z,max_z`, grade de alturas com origem e espaçamento, máscara caminhável opcional (exportada aqui), `environment_id`, limite de declividade e altura de degrau. Regiões caminháveis, obstáculos circulares, objetos funcionais e marcadores de spawn são arrays opcionais existentes. A grade aceita até 4 milhões de amostras. Não foi criado campo nem alterado o contrato.

| Propriedade exportada | Resultado |
|---|---:|
| `environment_id` | `rap-world-001-geography-v1` |
| Limites X/Z | −125 a +125 m |
| Origem da grade | (−125, −125) m |
| Espaçamento | 1 m |
| Grade | 251 × 251; 63.001 amostras |
| Tamanho JSON | 2.035.319 bytes (≈1,94 MiB) |
| Passo máximo / declividade | 0,45 m / 38° |
| Spawn | Godot (0, 1,244684, 0) m; Python XY (0,0) m |
| Objetos / obstáculos / regiões | 0 / 0 / 0 |

A cena marca spawn no plano xz em `(0,0)`; o y do marcador é 1,2 m, mas o exportador grava a altura amostrada do solo (1,244684 m). Não foram inferidos objetos funcionais a partir de água, estruturas, vegetação, tocas, abrigos ou caverna. O contrato e o sampler não tornam esses elementos entidades interativas. Em particular, a água visual não satisfaz por si só a ação de beber. As 10.009 instâncias decorativas não foram convertidas.

## Coordenadas: correspondência e divergência

O conversor efetivo (`World3DManifest.python_position`, `brain/app/simulation/world3d.py:140`) transforma `Godot (x,z)` em `Python (x,y)=(x,z)` sem inverter o sinal e descarta a elevação na posição horizontal. A elevação permanece na grade e no marcador de spawn. Origem, escala métrica e round-trip numérico foram confirmados em pontos distribuídos no mapa. O teste de sinais mostrou `z=-80 → python y=-80` e `z=+80 → python y=+80`.

Isso conflita com a semântica cardinal declarada no backend (Python +Y norte) e com a geografia Godot: `GeographyTerrain3D.gd` nomeia como norte as feições de z negativo, coloca a reserva da caverna em `(-83,-78)` e o lago em `(78,88)`. O conversor atual interpreta a região Godot ao norte como Python ao sul. **A grade é numericamente consistente e a caminhabilidade casa célula a célula, mas a orientação cardinal do ambiente é refletida.** Não alteramos o sinal no manifesto nem o conversor, pois isso seria inventar uma interpretação/alterar o contrato sem autorização. Esta é a divergência impeditiva para correspondência geográfica semanticamente aprovada.

## Caminhabilidade

O exportador verificou as 63.001 alturas e células da máscara contra `height_at()` e `is_walkable_at()` da cena-fonte. O validador Python comparou `contains_walkable()` em cada centro de célula: **63.001/63.001 correspondentes**. Também carregou a grade, validou os bounds e testou segmentos livres, rio, lago e limites. Pontos fora dos limites, bordas e água interna foram recusados conforme esperado. Amostras principais:

| Região (rótulo Godot) | Godot XZ m | Python XY m atual | Altura m | Godot/Python |
|---|---:|---:|---:|---|
| Clareira | (0, 0) | (0, 0) | 1,245 | sim / sim |
| Floresta oeste/sul | (−45, 35) | (−45, 35) | 3,168 | sim / sim |
| Sopé | (12, −55) | (12, −55) | 3,459 | sim / sim |
| Montanha norte (z negativo) | (−22, −95) | (−22, −95) | 22,167 | não / não |
| Margem oeste do rio | (71, 0) | (71, 0) | −0,383 | sim / sim |
| Interior do rio | (79, 0) | (79, 0) | −0,884 | não / não |
| Margem leste do rio | (87, 0) | (87, 0) | −1,199 | sim / sim |
| Lago | (78, 88) | (78, 88) | −4,805 | não / não |
| Entorno interno do lago | (105, 88) | (105, 88) | −2,077 | não / não |
| Entorno externo do lago | (107, 88) | (107, 88) | −0,705 | sim / sim |
| Reserva superficial da entrada da caverna | (−83, −78) | (−83, −78) | 8,137 | sim / sim |
| Borda z norte/sul | (0, −125)/(0,125) | igual | 5,429/2,427 | não / não |
| Fora do limite | (0, −126) | igual | — | não / não |

Os rótulos geográficos cardeais seguem a convenção local do código Godot; a coluna Python expõe a reflexão acima. A amostra da caverna é apenas a superfície da reserva, não uma alegação de interior transitável.

## Validação executada

Com `brain/.venv/Scripts/python.exe godot/tools/validate_world3d_vulpes_manifest.py`:

- `World3DManifest` validou o JSON e `create_world_from_3d_manifest()` criou um mundo temporário em memória.
- `environment_id`, limites, origem, unidades, grade e spawn foram confirmados.
- Máscara Python alinhou em 63.001 células; clareira caminhável; centro do lago, bordas e exterior recusados; segmentos cruzando rio/lago recusados.
- Validação do schema: 0,033 s; instanciação temporária: 0,0004 s; pico observado de tracemalloc: 4.599.413 bytes.
- O script de exportação Godot verificou dimensions, environment ID, coordenadas, spawn e todas as células de origem. A duração detalhada da exportação não foi preservada em log da sessão, portanto não é reportada como medição. Também não foi medido tempo de carregamento RSS de processo; tracemalloc cobre apenas alocações Python rastreadas.
- Não foram executados ciclos cognitivos, providers, servidor, WebSocket ou escrita persistente. Não foi realizada revisão gráfica; esta tarefa valida dados geográficos, não aparência.

## Reproduzir

No Godot 4.4, a partir da raiz do repositório, execute `Godot_v4.4-stable_win64.exe --headless --path godot --script res://tools/export_world3d_vulpes_manifest.gd`. A ferramenta carrega a cena fonte e chama o exportador nela. Ela se recusa a sobrescrever o caminho de saída. Se for necessário regenerar, arquive/remova o manifesto anterior manualmente após verificar sua finalidade; a rotina não o substitui. Depois valide, sem iniciar experimento:

```powershell
brain/.venv/Scripts/python.exe godot/tools/validate_world3d_vulpes_manifest.py
```

Para o modo de inspeção já existente, o demo backend aceita caminho explícito: `brain/.venv/Scripts/python.exe brain/app/experiments/world3d_demo.py --manifest godot/data/world3d_vulpes.json`. Não foi necessário executá-lo; o helper de validação carrega diretamente schema e mundo em memória sem rodar ciclo cognitivo.

## Arquivos e preservação

- Criados: `godot/data/world3d_vulpes.json`, `godot/tools/export_world3d_vulpes_manifest.gd`, `godot/tools/validate_world3d_vulpes_manifest.py`, este relatório.
- Atualizados: `docs/knowledge/INDEX.md`, `PROJECT_STATE.md`, `ROADMAP.md`.
- `godot/scripts/World3DAuthoring.gd`, cenas, sampler, backend, contratos, manifestos históricos, terreno, água, vegetação, estruturas, caverna, raposa, câmeras, manifesto lógico e caminhabilidade não foram modificados.
- Não foi necessária visualização diagnóstica separada: as comparações em grade e as sondagens reproduzíveis são suficientes para a correspondência de dados. Isso não substitui inspeção artística do jogo.

## Parecer sobre 009B

O caminho de exportação e o carregamento técnico estão demonstrados, mas o mapa está refletido na interpretação cardinal norte/sul. Recomenda-se **não iniciar sincronização espacial 009B** até o responsável aprovar qual convenção é autoritativa e qual camada deverá receber a correção. Corrigir no Godot ou backend pode afetar headings e posições históricas e exige teste conjunto; esta tarefa não escolhe nem aplica essa mudança. Após a decisão, reexportar/validar e então avaliar 009B. A integração continua não implementada.
