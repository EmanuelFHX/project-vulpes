# RAP-WORLD-009B — Integração espacial v2

**Estado:** implementação e validações técnicas concluídas em modo mock. A integração não inicia ciclos nem confere autoridade ao Godot. Não avançar para RAP-WORLD-009C sem autorização.

## Arquitetura

`SimulationSpatialConvention3D.gd` centraliza a borda entre coordenadas Python e o plano horizontal Godot. `SimulationLiveAdapter3D.gd` reutiliza `LiveSocketClient.gd` e consome o protocolo WebSocket v1 em modo somente leitura. O adaptador foi adicionado como filho de `SimulationWorld3D.tscn`; ele não envia comandos ao backend.

| Dados | Responsabilidade e transformação |
|---|---|
| Coordenadas espaciais nativas do Godot | X/Z horizontal, Y elevação; exportador grava grade, polígonos, limites, obstáculos, spawn e objetos na ordem nativa. |
| Coordenadas autoritativas Python | XY em metros; backend continua dono da posição e heading. |
| Convenção v1 | `python.x=godot.x`, `python.y=godot.z`; comportamento legado preservado no importador. |
| Convenção v2 | `python.x=godot.x`, `python.y=-godot.z`; `SimulationSpatialConvention3D` aplica a conversão uma única vez. |
| Consultas da grade Python | O importador converte `(x,y)` para `(x,z)` antes de bounds, altura, máscara e geometria; nenhuma linha é reordenada. |
| Eventos e snapshots | XY Python e heading cognitivo seguem sem alteração no envelope/protocolo v1. O adaptador associa o `environment_id` à convenção configurada. |
| Heading/yaw v2 | Heading Python em graus, zero leste e positivo anti-horário; yaw Godot em radianos para frente local +Z, via `atan2(cos(θ), -sin(θ))`, equivalente a `θ+90°` normalizado. A leitura de yaw visual usa a projeção do eixo frontal do modelo, não o Euler global afetado pela inclinação; o painel converte radianos para graus. |
| Replay E-003 | Continua lendo os registros históricos `godot_3d` sem reinterpretar ou migrar seus sinais. O viewer live usa a conversão central v2. |

No backend, `World3DManifest` aceita explicitamente v1 e v2 com `schema_version=1`, rejeita convenções desconhecidas e combinações incompatíveis dos IDs geográficos oficiais. `world.py` converte também os limites Python. Consultas de declividade, segmentos, linha de visão, regiões e obstáculos permanecem no mesmo referencial, sem refletir a grade.

O novo manifesto `godot/data/world3d_vulpes_v2.json` foi exportado da cena geográfica oficial com `rap-world-001-geography-v2`. O exportador confirma os 63.001 pontos de altura e caminhabilidade contra o sampler. O manifesto v1 original permaneceu intacto; os grids têm a mesma máscara e alturas equivalentes dentro de `1e-12` (diferenças de ponto flutuante abaixo dessa tolerância). A resolução é 1 m em uma grade de 251 × 251; schema estrutural permanece 1.

## Integração live

O painel pesquisador apresenta entrada local para Session ID e porta. O adaptador aceita IDs hexadecimais de 32 caracteres e porta TCP válida; a configuração padrão exige `rap-world-001-geography-v2`. A associação entre Environment ID e convenção é explícita e fechada: snapshot, percepção, resultado e `spatial.updated` precisam identificar o ambiente esperado. Metadados espaciais ausentes ou divergentes bloqueiam a sincronização e ficam visíveis no diagnóstico.

O painel tem largura delimitada e rolagem vertical no modo Pesquisador para manter a raposa visível na região central da câmera; a captura gráfica final confirma essa composição.

O cliente mantém envelope `schema_version=1`, Session ID, sequência, deduplicação e detecção de lacunas. Em cada conexão/reconexão, aguarda um novo `session.snapshot` como nova base, inclusive quando a sequência do servidor reinicia em número menor. Eventos incrementais anteriores a esse snapshot são recusados. Não há credenciais no painel, protocolo novo, comandos enviados pelo viewer ou ciclo iniciado pelo Godot.

O adaptador distingue posição XY autoritativa, posição Godot correspondente, alvo visual, posição interpolada, heading e yaw. A pose externa é aplicada exclusivamente à representação corporal; o sampler não veta destino nem altera a posição lógica. O amostrador de terreno fornece a altura de renderização e registra divergência fora da área caminhável ou dos limites.

Ao armar o modo integrado, o mundo desativa demonstração, percursos, botões e APIs locais de comando/reposicionamento, inclusive no `FoxMovementController3D`. Câmeras e modos de interface permanecem independentes. Sair do modo integrado requer desconexão; a demonstração continua desativada até comando explícito.

O viewer live histórico `ReplayController`/`WorldView` usa o conversor central v2 para projeções live. O consumidor offline `godot_3d` do E-003 não foi alterado. A memória espacial existente permanece escopada por Environment ID; não há migração nem consulta cruzada v1/v2.

## Verificações

- Baseline antes da alteração: suíte Python completa **295 passed, 1.819 warnings**; validadores Godot 007E e 008 passaram com uma raposa, 112 lotes e 10.009 instâncias.
- Testes focados novos: **6 passed**; incluem grade assimétrica, pontos cardeais/diagonais, ida e volta, bounds não simétricos, altura, máscara, polígonos/obstáculos/segmentos, rejeição de versões e comparação integral das 63.001 células.
- Suíte Python completa após a integração: **301 passed, 1.819 warnings**. `compileall` passou; `pip check`: “No broken requirements found”. A suíte usa a proteção de rede do projeto e fixtures temporárias.
- Godot 4.4 headless: validações 007E e 008 mantidas; validação 009B passou para v1/v2, oito headings, pose visual nas quatro direções, comandos locais bloqueados, câmera independente, snapshot live v1 mock, rejeição de ambiente incompatível/ausente, sequência duplicada/lacuna e reconexão com sequência reiniciada.
- Main scene Godot carregada headless para compilar os scripts de replay/viewer alterados.
- Validação gráfica executada com Godot 4.4, Compatibility/OpenGL, RX 580 2048SP. Captura mock: [rap-world-009b-integracao-mock.png](../godot/screenshots/rap-world-009b-integracao-mock.png). A captura mostra o mundo, raposa, painel em modo integrado e coordenadas reconciliadas.
- A captura gerou dois avisos ao encerrar: texturas GL IDs 107 e 108, 21.844 bytes cada, pendentes no encerramento. Não impedem a captura, mas não foi estabelecido nesta tarefa se são regressão ou comportamento pré-existente.
- `git diff --check` passou. A revisão independente final ficou **APROVADA COM RESSALVAS** em leitura estática; o revisor confirmou as proteções de ambiente ausente, reconexão, pose autoritativa, modo demo e preservação E-003, e apontou que não executou testes. Os testes listados acima foram executados nesta tarefa.

## Preservação, limites e uso

As validações anteriores continuam confirmando 10.009 instâncias, 112 lotes, uma raposa, terreno, água, estruturas e integração atmosférica. Não foi executado gerador florestal; o arquivo original v1, replay E-003, cenas de autoria, bancos históricos e backend cognitivo foram preservados. Os testes de memória existentes continuam verificando isolamento por ambiente.

Para testar manualmente, execute `SimulationWorld3D.tscn`, use o Session ID de uma sessão local já existente e a porta do WebSocket. O backend deve ter sido iniciado separadamente com o manifesto v2 configurado; esta etapa não altera configuração de serviço nem inicia sessões. O campo padrão do painel é apenas local e não contém segredo. Mantenha “Pesquisador” para diagnóstico de sequência e reconciliação; ao desconectar, escolha “Sair do integrado” para liberar comandos visuais locais.

Somente a infraestrutura espacial e a recepção de posição/heading foram incluídas. O mapeamento visual completo de ações, sincronização temporal, entidades naturais e provider real permanecem fora de escopo. Nenhuma chamada real à NVIDIA foi feita; nenhum crédito foi consumido; nenhum banco histórico foi usado ou modificado. A validação WebSocket foi contra servidor loopback mock. O render gráfico apresentou os dois avisos de texturas pendentes descritos acima; a origem não foi investigada além da correlação com o encerramento dessa captura.
