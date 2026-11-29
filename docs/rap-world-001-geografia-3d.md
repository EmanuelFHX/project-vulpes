# RAP-WORLD-001 — Fundação geográfica 3D

## Resultado

Foi criada uma cena geográfica independente em `godot/scenes/WorldGeography3D.tscn`. Ela usa uma malha procedural nativa do Godot 4.4, com relevo Low Poly determinístico e colisão estática derivada da mesma triangulação. A cena de autoria `WorldAuthoring3D.tscn`, o plugin Terrain3D, seus arquivos de região, o backend Python e os visualizadores históricos não são alterados por esta implementação.

O cenário é uma base editável, não uma composição artística definitiva: não inclui árvores finais, fauna, interior de caverna nem objetos funcionais. As pastas de composição já estão na árvore para que o autor adicione conteúdo manualmente.

## Coordenadas e setores

- Uma unidade Godot equivale a um metro.
- X cresce para leste; Z negativo é norte; Y é altitude.
- O centro do mapa é `(0, 0)` em X/Z.
- A superfície cobre X/Z de `-125` a `+125`, totalizando `250 × 250 m`.
- As linhas conceituais separam colunas A–E e linhas 1–5 em passos de 50 m. Não são geometria ou barreiras do mundo.
- A grade opcional de inspeção fica em uma altitude de overlay configurável, inicialmente 45 m, para permanecer visível sobre o relevo. Ela é apenas uma ferramenta visual.

## Geografia gerada

`GeographyTerrain3D.gd` combina ruído determinístico com formas de relevo locais:

- Norte: cadeia irregular de cristas e picos com transição gradual para as terras baixas.
- Noroeste: patamar rebaixado e aro rochoso em torno de um marcador reservado para uma futura entrada de caverna. Nenhum interior de caverna foi criado.
- Centro: clareira suavizada com cerca de 62 m de diâmetro e relevo reduzido.
- Leste: vale fluvial contínuo, sinuoso, rebaixado e com perfil descendente de norte para sul.
- Sudeste: bacia irregular com fundo abaixo do nível da superfície visual do lago; o curso do rio atravessa a área da bacia.
- Oeste e sul: ondulações suaves para futura vegetação.

O rio e o lago são superfícies de visualização sem colisão ou simulação de água. O cenário mantém a API de exportação existente por meio de `GeographyWorldAuthoring.gd`, uma extensão fina do autor/exportador usado pelo viewer 3D anterior. A exportação amostra a colisão do mesmo terreno, aplica uma máscara caminhável por inclinação e exclui o leito do rio e a bacia do lago. O manifesto pode ser validado pelo importador Python existente. Isso não conecta WebSocket nem torna a água simulável; objetos funcionais ainda precisam ser adicionados pelo autor e as regras cognitivas permanecem fora deste escopo.

## Parâmetros e edição

1. No Godot, abra `godot/project.godot` se o projeto ainda não estiver aberto.
2. No FileSystem, abra `res://scenes/WorldGeography3D.tscn`. A cena existente `WorldAuthoring3D.tscn` continua disponível separadamente.
3. Selecione `Terrain/TerrainMesh`. No Inspector, ajuste:
   - `map_size_m`: dimensão quadrada do mapa; mantenha 250 para preservar esta fundação.
   - `grid_spacing_m`: espaçamento de amostragem. Menor valor aumenta detalhe, tempo de geração, memória e custo de colisão. O padrão de 2 m produz uma grade de 126 × 126 vértices para cobrir exatamente 250 m. A ferramenta recusa gerar mais de 250 mil células para evitar consumo excessivo de memória.
   - `seed`: semente reproduzível do ruído.
   - `relief_scale`: escala das elevações, sem modificar os parâmetros da clareira ou o desenho do vale.
   - As cinco cores no grupo “Materiais provisórios”.
4. Use **Regenerar somente a malha do terreno** após mudar parâmetros. A operação substitui apenas `Terrain/TerrainMesh.mesh` e a forma em `Terrain/TerrainCollision/CollisionShape3D`.
5. Salve a cena com `Ctrl+S`. Ao reabrir, a malha e a colisão são regeneradas dos parâmetros salvos. Nós adicionados manualmente em `Vegetation`, `NaturalStructures`, `InteractiveObjects`, `Resources`, `Shelters` ou `Animals` não são removidos nem regenerados.
6. Duplicar a cena antes de experimentar é recomendado. Não use a geração para substituir uma cena final já composta.

Para exportar uma amostra do terreno e validá-la no backend, execute a cena com F6 para disponibilizar o espaço físico. Feche a execução, selecione a raiz `World3D` e use no Inspector **Exportar cenário funcional para Python**. O manifesto padrão é `godot/data/world_geography_001.json`; o ID inicial é `rap-world-001-geography-v1`. Dê um ID próprio ao duplicar o mundo. A exportação não executa inferência.

As cores são vertex colors em um `StandardMaterial3D` simples, sem texturas. Pode-se substituir a superfície/material no Inspector ou alterar as cores expostas. Para texturas artísticas, a pessoa autora pode adicionar materiais e meshes sem depender do gerador.

## Composição manual

- Árvores, arbustos e rochas decorativos: adicione modelos sob `Vegetation` ou `NaturalStructures`. Importações `.glb`/`.gltf` são aceitas pelo fluxo padrão do Godot; copie os arquivos para `godot/assets/models/` e aguarde o importador.
- Elementos interativos: instancie `scenes/SimulationObject3D.tscn` sob `InteractiveObjects` ou `Resources` e configure o Inspector. O botão de exportação da raiz inclui somente esses objetos com `simulation_enabled=true`; a exportação não os conecta à cognição.
- Água artística: coloque meshes filhos de `Water`. A água incluída é apenas uma referência visual e pode ser substituída.
- Abrigos: adicione sua cena sob `Shelters`; caverna futura fica sob `NaturalStructures`, usando o marcador `CaveEntranceReserve` como referência aproximada.
- Ponto de início: mova `FoxSpawnMarkers/FoxSpawn`. É um `Marker3D` no centro da clareira.
- Colisão do terreno: `Terrain/TerrainCollision` usa a camada 3 do projeto e a malha gerada como shape côncavo. Colisões de objetos decorativos devem ser adicionadas separadamente se forem necessárias à inspeção no Godot.

O JSON exportado preserva alturas e zonas não caminháveis; ele ainda não vincula o mundo a uma sessão, percepção, WebSocket ou execução cognitiva.

## Inspeção

- Selecione `Debug/SectorGrid` e habilite `show_sector_grid` para exibir as linhas e rótulos A1–E5.
- `show_sector_labels` controla os rótulos e `overlay_height_m` ajusta a altura visual do overlay.
- O overlay não define setores físicos e permanece desativado por padrão.
- Execute a cena com **F6** para inspecioná-la. A câmera usa os controles de `FlyCamera3D`: W/A/S/D, Q/E, Shift, botão direito para olhar e F para alternar o acompanhamento do marcador inicial.
- A luz direcional usa `DayNightPreview3D`; seu ajuste é somente visual.

## Verificação

A malha é construída por triângulos com normais por face (flat shading). A colisão côncava usa os mesmos triângulos da superfície com a orientação de faces adequada à convenção de colisão do Godot; cinco raycasts de cima confirmaram alturas dentro de 5 cm das amostras da mesh. A geração usa `FastNoiseLite` com seed configurável e não utiliza APIs externas. A consulta `height_at()` interpola o mesmo par de triângulos usados na mesh; a exportação e a superfície visual não recorrem a duas fontes diferentes de altura. O exportador marca rio, lago e encostas acima de `max_slope_degrees` como não caminháveis.

Validação isolada no Godot 4.4: bounds X/Z `(250, 250)`, 93.750 vértices, 93.750 posições na forma de colisão, 126×126 amostras no grid exportado, centro da clareira caminhável e amostras do rio/lago não caminháveis. Alturas amostradas no cenário padrão: clareira `1,19 m`, norte `21,39 m`, leito de amostra do rio `-0,91 m`, margem `0,62 m`, bacia do lago `-1,31 m`; a área sul/oeste amostrada variou de `-1,41 m` a `4,85 m`. A grade de inspeção foi habilitada e produziu as 25 células e suas linhas. O manifesto foi importado e validado por `app.experiments.world3d_demo` em modo de inspeção; retorno `status: valid`, coordenadas `godot_xz_to_python_xy_v1`, spawn convertido para `(0,0)`. Nenhuma inferência ou escrita SQLite ocorreu. Uma captura do preview gráfico do Godot 4.4 foi revisada; a janela temporária utilizou cópia isolada do projeto.

Para importar/validar o manifesto no backend, use o modo de inspeção existente, sem `--mock` e sem `--serve`:

```powershell
cd %PROJECT_ROOT%\brain
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
.\.venv\Scripts\python.exe -X utf8 -m app.experiments.world3d_demo --manifest ..\godot\data\world_geography_001.json
```

Esse comando importa e valida o manifesto e imprime um resumo da percepção inicial, sem chamar providers. A simulação roteirizada `--mock` exige uma fonte de água funcional e só se aplica depois que o autor adicionar objetos `SimulationObject3D` adequados.

Validar com Godot 4.4: abrir a cena, confirmar que o Inspector apresenta os parâmetros no nó `TerrainMesh`, visualizar a cadeia norte, clareira, vale e lago, e testar a colisão executando a cena. A verificação headless será registrada no relatório de entrega após executar o projeto isolado.

## Limitações

- As superfícies de água são ilustrativas: sem fluxo, colisão, navegação ou recursos.
- Não há integração com SimulationWorld, exportação geográfica ou validação Python nesta tarefa.
- A cava reservada é somente uma formação de superfície e um marcador, não uma caverna acessível.
- A grade setorial está elevada para inspeção e não acompanha o solo.
- Não há vegetação final, texturas, navegação avançada ou cenário artístico acabado.
- Reavalie inclinação e limite de degrau depois da composição manual, especialmente perto dos cumes e margens.
- A semente mantém a forma base reproduzível; edições manuais no mesh gerado são substituídas quando a pessoa autora solicita regeneração. Faça composição artística em nós separados.

## Preservação

Esta entrega adiciona uma cena e scripts próprios. Não altera o backend, bancos SQLite, registros experimentais, `Main.tscn`, `WorldAuthoring3D.tscn`, recursos Terrain3D nem dependências instaladas. Nenhuma chamada a serviço de IA foi realizada.
