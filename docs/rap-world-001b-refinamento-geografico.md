# RAP-WORLD-001B — Refinamento artístico e geográfico

## Resultado

O relevo de [WorldGeography3D.tscn](../godot/scenes/WorldGeography3D.tscn) foi refinado mantendo a cena autoral original, a malha nativa do Godot 4.4, os limites simuláveis de 250 × 250 m, o contrato de manifesto e a composição manual separada. A geometria se regenera pelo Inspector e nunca recria os nós artísticos posicionados manualmente.

O foco desta revisão foi substituir a fileira de picos cônicos e as manchas bruscas de material por formas conectadas e distribuição ligada à geografia. Nenhuma árvore, fauna ou regra de água física foi adicionada.

## Forma do terreno

- Uma crista norte contínua percorre o mapa de oeste a leste. A linha, altura, largura e inclinação dos ombros variam com ruído determinístico; uma crista secundária e relevo rochoso quebram a silhueta sem repetir cones equidistantes.
- Oeste e sul combinam ondulações largas, elevações secundárias e um vale raso. A depressão central continua protegida por uma máscara de suavização.
- A reserva da futura caverna no noroeste usa um ombro rochoso irregular em ferradura, aberto para uma aproximação. Não há interior de caverna.
- O rio mantém o eixo leste e a descida norte–sul; sua linha central e meia largura variam suavemente. O leito continua sendo parte do terreno e a água é uma superfície visual sem colisão.
- O lago mantém a bacia sudeste, mas usa um perfil compartilhado de margem irregular, com reentrâncias. O mesmo perfil controla a depressão, a superfície visual e a exclusão de caminhabilidade.
- O pano de fundo opcional, `ScenicBackdrop`, cria morros distantes do lado de fora da área simulável. Não tem colisão, recursos, objetos funcionais nem participação na exportação. Pode ser desligado pelo Inspector.

### Parâmetros do Inspector

| Grupo | Propriedade | Padrão | Efeito |
|---|---|---:|---|
| Terreno | `map_size_m` | 250 m | Extensão quadrada do terreno |
| Terreno | `grid_spacing_m` | 2 m | Espaçamento da malha; menor valor aumenta custo e detalhe |
| Terreno | `seed` | 13001 | Determinismo das formas e cores |
| Terreno | `relief_scale` | 1.0 | Escala geral das variações de relevo |
| Relevo | `mountain_height_m` | 22 m | Amplitude da crista norte, entre 8 e 35 m |
| Relevo | `color_variation` | 0.10 | Variação cromática moderada por face |
| Paleta | `grass_color` | `#73964B` | Grama de encostas e floresta futura |
| Paleta | `clearing_color` | `#A3B96B` | Clareira central |
| Paleta | `earth_color` | `#705440` | Terra úmida, baixa ou perturbada |
| Paleta | `dry_soil_color` | `#A58B69` | Faixa seca próxima às margens |
| Paleta | `rock_color` | `#777E80` | Rocha por altitude e inclinação |

Mudanças nas propriedades regeneram apenas o `TerrainMesh` e a colisão correspondente. As superfícies visuais de água são atualizadas pela ferramenta `Reconstruir superfícies visuais de água` no nó `WaterPreview3D`. Use `Regenerar somente a malha do terreno` se o Godot não executar a atualização adiada após uma edição no Inspector.

## Materiais

A cor por face usa inclinação e altitude para expor rocha, proximidade do rio e do lago para compor solo de margem, e distância ao centro para favorecer o verde mais claro da clareira. A cor base sofre apenas uma variação determinística de baixa amplitude. Não há texturas procedurais nem dependências novas. As cores são valores de partida para o trabalho artístico posterior, não uma classificação ecológica calibrada.

## Limite entre área simulável e cenário

O chão autoritativo continua limitado a X/Z de -125 a +125 m, em coordenadas Godot com X leste/oeste, Z norte/sul e Y altitude. `ScenicBackdrop3D.gd` gera uma moldura visual externa opcional até `outer_extent_m` (420 m por padrão); ela não entra em amostragem, colisão nem manifesto. O campo `world_bounds_xz` continua `(-125, -125, 125, 125)`.

## Como inspecionar e editar

1. Abra `godot/project.godot` no Godot 4.4 e selecione a cena `godot/scenes/WorldGeography3D.tscn`.
2. No Scene dock, selecione `Terrain/TerrainMesh`. Edite as propriedades dos grupos **Terreno**, **Relevo** e **Paleta geográfica** no Inspector.
3. Para comparar a mesma geografia, mantenha a `seed`. Trocar a seed gera outra paisagem de forma determinística.
4. Para inspecionar a cena em execução, use a câmera livre: `W/A/S/D` move no plano da câmera, `Q/E` desce/sobe, `Shift` acelera e botão direito do mouse + movimento gira a câmera. `F` alterna o acompanhamento do marcador inicial da raposa.
5. O pano de fundo distante pode ser desligado em `ScenicBackdrop/Enabled`. Ele é cenográfico; não use sua malha para posicionar recursos ou definir caminhabilidade.
6. Para adicionar composição manual, use `Vegetation`, `NaturalStructures`, `InteractiveObjects`, `Resources` e `Shelters`. A regeneração do terreno não remove filhos desses grupos.
7. A grade de setores A1–E5 é opcional em `Debug/SectorGrid`; sua altura de inspeção foi elevada para 72 m para ficar acima das cristas.

Os setores conceituais continuam sendo 25 quadrantes de 50 × 50 m, sem costuras nem divisões físicas. A clareira segue ao redor da origem. Os nós funcionais e marcadores do cenário não foram substituídos.

## Validação executada

O teste automatizado da cena está em [validate_world_geography_001b.gd](../godot/tests/validate_world_geography_001b.gd). No ambiente de desenvolvimento, a execução Godot 4.4 em modo headless verificou:

- Carregamento da cena e regeneração do terreno.
- AABB horizontal de 250 × 250 m.
- Transformação do mesh e da colisão alinhada à origem.
- Quantidade de posições de triângulos igual entre o mesh e a forma côncava de colisão.
- Raycast na camada de colisão 3 e concordância com `height_at`.
- Clareira central caminhável e leito do rio, bacia do lago e exterior do mapa não caminháveis.
- Malhas visuais do rio, lago e pano de fundo opcional.
- Repetição idêntica com a mesma seed e mudança de relevo ao trocar a seed.
- Exportação do manifesto e validação pelo importador Python `app.experiments.world3d_demo`.

Importador executado com o manifesto descartável exportado pelo teste: estado `valid`, schema 1, limites X/Z corretos, grade de altura lida e origem da raposa convertida para `(0,0)` em coordenadas Python. A cena da RAP-WORLD-001 e o backend Python não foram alterados nesta tarefa; o teste usa um manifesto temporário removível. Nenhuma API de IA ou banco foi acessado.

Para repetir apenas as verificações de cena:

```powershell
& '%USERPROFILE%\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64.exe' --headless --path godot --script res://tests/validate_world_geography_001b.gd
```

Para também manter temporariamente o JSON e validá-lo pelo importador Python, rode na raiz do projeto:

```powershell
$env:RAP_WORLD_KEEP_MANIFEST = '1'
& '%USERPROFILE%\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64.exe' --headless --path godot --script res://tests/validate_world_geography_001b.gd
Push-Location brain
.venv\Scripts\python.exe -X utf8 -m app.experiments.world3d_demo --manifest ..\godot\.rap-world-001b-validation.json
Pop-Location
Remove-Item godot\.rap-world-001b-validation.json
Remove-Item Env:\RAP_WORLD_KEEP_MANIFEST
```

O editor Godot que já estava aberto apresentava uma cópia da cena com alterações não salvas. Essa janela foi preservada, sem recarregar ou salvar por cima do estado do usuário. A prévia gráfica isolada também não conseguiu iniciar neste ambiente: o runtime falhou ao criar `user://logs` e terminou com uma falha de acesso do sandbox. Por isso, o resultado automatizado é validado; as capturas aéreas, em perspectiva e próximas ao solo não foram registradas como evidência confiável nesta execução. Abra a cena no Godot desktop depois de decidir o destino das alterações não salvas para fazer essa inspeção visual.

## Limitações

- A edição de elevações é feita pela seed e parâmetros do gerador; não há ferramenta de escultura manual destrutiva. A composição visual permanece editável como nós independentes.
- O terreno tem triangulação de 2 m por padrão. Reduzir o espaçamento aumenta memória, tempo de reconstrução e custo da colisão; existe um teto de 250 mil células.
- O pano de fundo é uma aproximação geométrica, sem colisão e sem continuidade de navegação. O mundo simulável e o manifesto permanecem em 250 × 250 m.
- Rio e lago são superfícies de inspeção, não simulam corrente, volume, física ou interação.
- Uma verificação headless confirmou o contrato geométrico; captura visual final deve ser feita no editor após o operador decidir o que fazer com a cena aberta que está marcada como não salva.
