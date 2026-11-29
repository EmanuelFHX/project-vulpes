# RAP-013 — Infraestrutura de autoria do mundo 3D

## Resultado desta etapa

Foi preparada a cena editável [WorldAuthoring3D.tscn](../godot/scenes/WorldAuthoring3D.tscn). Ela é um pequeno espaço de demonstração e ferramenta de autoria; não define o cenário final. A cena inicial `Main.tscn`, o replay 2D e o visualizador histórico continuam preservados.

O projeto recebeu Terrain3D **1.0.2**, instalado de seu pacote oficial para Godot 4.4. O plugin foi habilitado em `project.godot`. A página da [Godot Asset Library para Terrain3D 1.0.2](https://godotengine.org/asset-library/asset/3892) declara compatibilidade com Godot 4.4–4.6; a [release oficial v1.0.2-stable](https://github.com/TokisanGames/Terrain3D/releases/tag/v1.0.2-stable) fornece o pacote binário. A versão 1.1.x requer Godot 4.5 ou posterior e não foi usada.

O Terrain3D fornece ferramentas de edição e representação do relevo. O Python continua sendo a autoridade para percepção, recursos, colisões lógicas, navegação, fisiologia e ações. As colisões do Godot servem para visualização e para amostrar o terreno durante a exportação; elas não autorizam movimentação por conta própria.

Na primeira abertura da cena, o Godot apontou um tipo de variável sem anotação explícita em `World3DAuthoring.gd`, uma forma de colisão inexistente (`PlaneShape3D`) e uma serialização inválida de `PackedVector2Array`. Os dois primeiros foram corrigidos com tipo `Vector3` explícito e colisão fina `BoxShape3D`; o polígono foi serializado no formato plano aceito pelo Godot 4.4. A cena então abriu no viewport 3D do editor. A pasta vazia `worlds/rap013_demo/terrain_data` também foi criada para o Terrain3D.

## Arquitetura e coordenadas

- O eixo horizontal do Godot `X/Z` corresponde ao plano histórico do Python `X/Y`: `python.x = godot.x` e `python.y = godot.z`.
- `godot.y` é a elevação. O contrato atual de `WorldPosition` é 2D; por isso a altura não é passada como percepção do agente. A simulação Python usa a grade de alturas exportada para validar degraus e inclinações. O visualizador 3D recoloca o fox no relevo usando o mesmo terreno/camada de colisão.
- O identificador `coordinate_system` é `godot_xz_to_python_xy_v1`. O importador rejeita outro contrato de coordenadas.
- `SimulationWorld` continua controlando o tick, as ações e a percepção. Ao criar um mundo pelo manifesto, o backend consulta a grade de elevação, a máscara caminhável e obstáculos circulares para cada trecho de movimento.
- O manifesto inclui somente `SimulationObject3D` com `simulation_enabled=true`. Objetos decorativos são omitidos. Para os elementos funcionais, as regras do sensor ainda decidem o que a raposa percebe em cada posição.
- O conteúdo do terreno e o manifesto precisam pertencer ao mesmo `environment_id`. Para um ambiente definitivo, crie uma identidade nova; não reutilize `rap-013-demo-v1`.

O manifesto limita a grade a 4 milhões de amostras, exige IDs únicos, posições de início dentro dos limites, recursos com tipo/quantidade coerentes e ações conhecidas. A máscara de navegação pintada no Terrain3D e as regiões poligonais são combinadas. Um ponto fora da máscara ou dos polígonos é considerado não caminhável. O backend amostra o caminho em intervalos de até 0,25 m e aplica os limites configurados de inclinação e altura por passo, além do raio do fox e dos obstáculos.

Use resolução de exportação de 0,5 a 1 m perto de rios, margens e obstáculos estreitos. O padrão de 2 m é adequado ao pequeno cenário de demonstração. A grade é uma aproximação discreta; objetos estreitos ainda devem ser exportados como obstáculos explícitos.

## Cenas e scripts

- `scenes/WorldAuthoring3D.tscn`: terreno, vegetação, água, objetos, recursos, abrigos, regiões caminháveis, obstáculos, pontos iniciais, iluminação e câmera.
- `scenes/SimulationObject3D.tscn` e `scripts/SimulationObject3D.gd`: objeto reutilizável com Inspector para ID, categoria semântica, ativação na simulação, aparência, ações permitidas, colisão, bloqueio, tipo/quantidade de recurso e forma/cor do preview.
- `scripts/SimulationObstacle3D.gd`: obstáculo circular para a navegação autoritativa.
- `scripts/WalkableRegion3D.gd`: polígono caminhável em coordenadas locais X/Z.
- `scripts/World3DAuthoring.gd`: limites do ambiente, resolução, parâmetros de movimentação e exportação do manifesto.
- `scripts/FlyCamera3D.gd`: câmera livre e acompanhamento visual do fox.
- `scripts/World3DLiveViewer.gd`: cliente somente leitura do WebSocket existente; conectar não cria sessão nem inicia ciclos.
- `scripts/DayNightPreview3D.gd`: preview de luz ajustável pelo Inspector. É visual; não representa ainda um relógio ambiental autoritativo.
- `brain/app/simulation/world3d.py`: esquema, validação, conversão de coordenadas, amostragem e construção dos objetos funcionais.
- `brain/app/experiments/world3d_demo.py`: validação do manifesto, demonstração determinística local e inicialização do servidor de demonstração mock.

O Terrain3D guarda dados por ambiente em `godot/worlds/rap013_demo/terrain_data`. Os modelos importados ficam em `godot/assets/models/`.

## Abrir e editar no Godot 4.4

1. Abra o projeto `godot/project.godot`. Como o editor já estava aberto antes da instalação, salve qualquer trabalho aberto e reabra o projeto para carregar a extensão C++ e o plugin habilitado.
2. No painel FileSystem, abra `scenes/WorldAuthoring3D.tscn`. Não altere `Main.tscn` para trabalhar no cenário novo; a cena 2D continua sendo a abertura histórica.
3. Na árvore, o root `WorldAuthoring3D` contém as categorias `Terrain`, `Vegetation`, `Water`, `Objects`, `Resources`, `Shelters`, `WalkableRegions`, `NavigationObstacles`, `FoxSpawnMarkers`, `Lighting` e `Cameras`.
4. Selecione `Terrain/Terrain3D`. Com o plugin carregado, use o dock/ferramentas Terrain3D para criar uma região de 64 m, esculpir e pintar. O terreno de preview plano pode permanecer ligado enquanto a região está vazia; depois de criar o relevo, desligue `Terrain/TerrainPreview` para evitar sobreposição visual e colisão plana sob o terreno esculpido.
5. Salve a cena e os dados do Terrain3D. Mantenha a pasta de dados sob uma pasta própria do ambiente. Não salve dados do cenário final sobre o diretório de demonstração.

### Esculpir o terreno e pintar texturas

Use as ferramentas de escultura do Terrain3D no viewport: escolha o brush e raio, esculpa alturas, suavize transições e crie depressões e elevações. Na ferramenta de pintura, configure os assets de textura no dock e pinte os materiais de solo. Lagos e rios podem ser depressões esculpidas mais uma superfície de água visual; a forma visual da água não define a região caminhável por si só.

Configure `Terrain3D.collision_mode` para gerar colisão no jogo/editor e `collision_layer` para **camada 3** (valor de máscara `4`). A exportação procura colisões nessa camada. Para Terrain3D, também lê a altura, os buracos e o mapa de navegação do recurso de dados. Marque como navegáveis somente as áreas em que o backend deve permitir passagem; áreas sem a marca de navegação e buracos são bloqueados. No cenário simples sem região Terrain3D, o plano de preview produz amostras planas caminháveis.

### Importar GLB e glTF

Copie seus `.glb` ou `.gltf` para `godot/assets/models/` e aguarde a importação nativa do Godot. Arraste o modelo para a cena, ajuste escala/origem e crie uma colisão simples quando necessária. Modelos decorativos ficam em nós visuais comuns. Para um objeto que deve existir no mundo cognitivo, instancie `SimulationObject3D.tscn`, configure um ID estável e único e posicione o modelo visual como filho. A origem do nó funcional deve ficar no chão; o backend mantém apenas X/Z horizontal e valida a posição de início com a altura exportada.

### Vegetação, água, recursos e abrigos

Árvores e plantas decorativas podem ser instanciadas pelo Terrain3D ou adicionadas como nós visuais. Só adicione uma representação `SimulationObject3D` se a planta for perceptível/funcional para a simulação. O demo contém uma lagoa (`water`), um recurso de alimento, uma árvore, uma pedra e um abrigo. Para consumo, configure `resource_type` como `water` ou `food`, `resource_quantity` maior que zero e inclua `drink` ou `eat` em `usable_actions`. A disponibilidade real e a redução da quantidade pertencem ao `SimulationWorld`.

Ao posicionar objetos, use IDs estáveis e únicos em `object_id`. Configure `simulation_enabled=false` para marcadores puramente visuais. `collision_radius_m`, `blocks_movement` e `blocks_vision` controlam regras Python; uma colisão visual do modelo sem esses dados não se torna regra física.

### Regiões caminháveis, obstáculos e início

Edite `WalkableRegions/ClearingWalkable.vertices_xz` pelo Inspector ou adicione nós com `WalkableRegion3D` e defina seus vértices em coordenadas locais. Polígonos múltiplos representam áreas permitidas separadas. Para um bloqueio circular, adicione `SimulationObstacle3D`, configure raio e ID. Para objetos que também são sólidos, configure no objeto funcional seu raio e `blocks_movement`.

Coloque pelo menos um `Marker3D` no grupo `raposa_fox_spawn` dentro de `FoxSpawnMarkers`. A exportação registra a elevação amostrada do terreno para as coordenadas X/Z do marcador. A validação backend rejeita o início se estiver fora dos limites, fora da área caminhável ou sem amostra de terreno.

## Exportar e validar no Python

Com a cena aberta, selecione o root `WorldAuthoring3D` e ajuste `environment_id`, limites X/Z, espaçamento da amostra, altura máxima do degrau, inclinação máxima e `manifest_path`. Clique no botão do Inspector **Exportar cenário funcional para Python**. O exportador amostra o terreno pela API de dados Terrain3D ou pelas colisões da camada 3 e grava JSON em `godot/data/world3d_demo.json`. Ele falha se faltar amostra de altura; não produz um manifesto parcial.

No PowerShell:

```powershell
cd %PROJECT_ROOT%\brain
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
.\.venv\Scripts\python.exe -X utf8 -m app.experiments.world3d_demo --manifest ..\godot\data\world3d_demo.json
```

Para executar uma simulação local, determinística e sem provider:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m app.experiments.world3d_demo --manifest ..\godot\data\world3d_demo.json --mock
```

Essa variante faz uma aproximação e uma tentativa de consumo se a água estiver inicialmente percebida. A sequência é demonstração roteirizada, não evidência de autonomia.

## Demonstração mock supervisionada com Godot/WebSocket

O servidor abaixo usa o app de demonstração local, banco SQLite temporário e `ScriptedMockProvider`. Não carrega `.env` nem credenciais NVIDIA, e limita a API ao loopback. Não há rota que habilite inferência real.

Em um terminal PowerShell, execute:

```powershell
cd %PROJECT_ROOT%\brain
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
.\.venv\Scripts\python.exe -X utf8 -m app.experiments.world3d_demo --serve --manifest ..\godot\data\world3d_demo.json
```

Em outro terminal, crie uma sessão sem iniciar ciclos:

```powershell
$session = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/live-demo/sessions?scenario=world3d'
$session.session_id
```

Abra `WorldAuthoring3D.tscn`, insira o ID na caixa da sobreposição `Mundo 3D` e clique **Conectar**. O snapshot coloca o fox na posição autoritativa do backend. A conexão é somente leitura e não inicia a operação.

Depois de confirmar o snapshot, inicie a sequência mock existente, limitada a três ciclos:

```powershell
$body = '{"cycles":3}'
$job = Invoke-RestMethod -Method Post -ContentType 'application/json' -Body $body -Uri "http://127.0.0.1:8000/live-demo/sessions/$($session.session_id)/run"
$job
```

O mock deste demo usa resultados roteirizados: aproximar-se da água funcional, tentar consumir água e observar. Pare via endpoint existente:

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/live-demo/sessions/$($session.session_id)/runs/$($job.job_id)/stop"
```

Ao encerrar o processo do servidor, o banco temporário é descartado. Essa demonstração não migra nem abre bancos históricos.

### Câmeras, dia/noite e visualizador 2D

Na câmera da cena 3D, `W/A/S/D` move, `Q/E` sobe e desce, `Shift` acelera, botão direito do mouse gira a visão e `F` alterna entre câmera livre e acompanhamento do fox. O campo `day_fraction` em `DayNightPreview` ajusta a luz visual. Ele não altera o tick, o clima, a percepção ou qualquer decisão Python.

O projeto continua iniciando em `Main.tscn` e mantém o replay/live viewer 2D existente. Abra a nova cena manualmente para autoria 3D; não é preciso converter nem alterar replays históricos.

## Limitações e próximo refinamento

- A posição vertical do backend continua sendo derivada da mesma grade de terreno, não um novo eixo no contrato cognitivo. A percepção e as memórias espaciais antigas continuam 2D.
- O mapa de navegação Terrain3D é exportado na resolução configurada. Aumente a resolução em áreas estreitas e use obstáculos/radios explícitos para objetos finos.
- O protótipo usa obstáculos circulares e polígonos caminháveis; ainda não existe planejador avançado de rotas nem collision mesh 3D arbitrário no Python.
- A câmera de seguimento, o ciclo de luz e o mapa 3D são visuais. Ciclo dia/noite autoritativo e iluminação sincronizada com tick exigem estado temporal no backend em uma etapa futura.
- Os assets de terceiros trazem licenças próprias; verifique-as ao incorporar modelos ao projeto.
- Nenhuma chamada NVIDIA foi realizada nesta implementação. Não foram alterados bancos nem registros históricos.
- A suíte automatizada não foi executada nesta verificação. Uma cópia temporária do projeto passou pela inicialização headless e carregou a cena com o nó nativo Terrain3D substituído por um `Node3D`; isso valida o parsing do restante da cena, não a extensão nativa. A validação do plugin foi feita no editor Godot 4.4 aberto, onde a aba Terrain3D ficou disponível. Mensagens `Cannot open directory` no Output foram emitidas antes da criação da pasta de dados; após recarregar a cena ela abriu sem novo alerta.
- No primeiro headless do projeto original, a cópia temporária da DLL Terrain3D foi bloqueada enquanto o editor gráfico já estava aberto. Evite iniciar outro editor Godot sobre o mesmo projeto enquanto a extensão nativa estiver carregada.
