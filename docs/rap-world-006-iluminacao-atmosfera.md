# RAP-WORLD-006 — Iluminação, atmosfera e ciclo visual diário

**Estado técnico:** implementação integrada e validação automatizada concluída.  
**Estado artístico:** capturas preparadas para revisão; aprovação do responsável pelo projeto ainda pendente.  
**Escopo:** apresentação visual local no Godot 4.4, renderer OpenGL Compatibility. O backend continua sendo a futura autoridade do tempo da simulação.

## Diagnóstico antes da alteração

O ambiente original usava um fundo de cor sólida, sem céu, disco solar/lunar, estrelas ou névoa de perspectiva. O `WorldEnvironment` aplicava uma cor ambiente verde (`0.48, 0.56, 0.45`) com energia `1.06`; o material de água era `unshaded`, portanto não respondia à iluminação da cena. A iluminação principal era um `DirectionalLight3D`; não havia interpolação visual de ambiente ao longo do dia.

| Sintoma | Causa observada | Tratamento |
|---|---|---|
| Fundo sem profundidade | `BG_COLOR` sólido | Céu procedural por shader de céu, com gradiente e discos celestes |
| Verde dominante em superfícies | Cor ambiente verde e energia alta | Ambiente neutro, com paleta temporal controlada |
| Água sem resposta ao horário | Shader `unshaded` sem parâmetros de atmosfera | Cor e brilho recebidos do controlador atmosférico, sem alterar malha ou níveis |
| Contraste de sombra forte | Sol baixo projeta sombras longas; lotes de vegetação têm sombras habilitadas | Direção e energia solares variáveis; opacidade de sombra suavizada |
| Profundidade distante limitada | Névoa ausente | Névoa de distância leve, ajustável e desativável |
| Faixas aparentes em coníferas | As sombras das instâncias variam com a direção e o ângulo solar; os lotes de cobertura do solo e de vegetação alta já lançavam sombras | Faixas mantidas como efeito de iluminação/sombra; não houve edição indiscriminada de normais ou materiais |

Não encontrei evidência suficiente para atribuir as faixas a um defeito geral de normais. Nesta etapa os materiais importados da vegetação, das estruturas e da caverna foram preservados. O diagnóstico não justifica alteração da geometria, das UVs ou dos materiais de origem.

## Arquitetura e autoridade temporal

- `DayNightPreview3D.gd` é o controlador visual anexado à luz direcional principal. Interpola iluminação solar, iluminação ambiente, paleta do céu/horizonte, contribuição lunar, visibilidade das estrelas e névoa.
- `stylized_atmosphere.gdshader` desenha gradiente, sol, lua, estrelas procedurais e nuvens opcionais. É um `Sky` leve, sem efeitos volumétricos, compatível com o renderer Compatibility.
- O controlador aceita `day_fraction` no intervalo `[0,1]`; `set_day_fraction(value)` é a interface para uma autoridade externa. A configuração atual é visual e não lê nem altera o backend Python. A fração `0` e `1` representa a mesma fronteira temporal e produz o mesmo estado do céu.
- A reprodução automática fica parada por padrão. O botão de demonstração muda apenas a prévia visual e exibe a identificação **PRÉVIA VISUAL**.
- `AtmosphereInspectionPanel.gd` cria o painel de inspeção em uma `CanvasLayer`. O painel começa recolhido e também pode ser aberto/fechado por `F6`.
- `GeographyWaterPreview3D.gd` expõe `set_atmosphere_look(tint, brightness)`; o shader da água recebe essa paleta sem modificar geometria, níveis, perfil, junção rio-lago ou caminhabilidade.

Pontos temporais usados como referência: 00:00, 03:00, 05:00, 06:00, 09:00, 12:00, 15:00, 18:00, 21:00 e o fechamento em 24:00. A interpolação inclui alças noturnas anteriores e posteriores ao amanhecer, evitando salto na passagem de 23:59 para 00:00.

## Correções e parâmetros

O ambiente agora usa iluminação ambiente neutra; a energia e a cor solar mudam ao longo do ciclo. A lua contribui discretamente à noite. O céu troca gradualmente entre azul diurno, tons quentes de alvorada/entardecer e azul-escuro noturno. A névoa é de distância, sem volumetria. Nuvens são uma opção de baixo custo no shader.

Parâmetros de referência no controlador:

| Parâmetro | Valor / comportamento |
|---|---|
| Fração do dia | `day_fraction`, entre 0 e 1 |
| Sombras | bias `0.10`, normal bias `2.0`, distância `100 m`, angular distance `1.2°`, opacidade `0.45` |
| Névoa | início aproximado `45 m`, fim `320 m`; alternável no painel |
| Céu | radiance size `64`; nuvens desligadas inicialmente e alternáveis |
| Painel | escondido por padrão; FPS opcional |
| Reprodução da prévia | pausa/reprodução e velocidade configurável |

O painel contém controle de 00:00–23:59, botões Amanhecer/Meio-dia/Entardecer/Noite, reprodução/pausa, velocidade, névoa, nuvens, FPS e restauração dos padrões. “Restaurar” restaura parâmetros visuais da prévia, não grava estado da simulação.

## Preservação e backup

Backup anterior às edições em `backups/RAP-WORLD-006-pre-change/`, acompanhado por manifesto SHA-256. Inclui a cena base, o controlador, o script da água e o shader de água.

A cena geográfica foi alterada somente para registrar o painel. Comparei o corpo da cena base antes/depois, removendo apenas essas referências do painel: sub-recursos, malhas, transformações e dados geográficos em cache permaneceram idênticos (`BASE_GEOMETRY_IDENTICAL=True`). As cenas de autoria e execução otimizada reutilizam essa cena base. Não alterei as cenas decoradas, o terreno, colisões, Vegetation Painter, transforms vegetais, estruturas naturais, caverna TRELLIS.2, rio, lago, manifestos, caminhabilidade ou backend Python.

As verificações encontraram 112 lotes MultiMesh; 39 lotes de cobertura do solo e 73 lotes restantes continuam com lançamento de sombras habilitado. O terreno continua com `cast_shadow` desligado, preservando a correção RAP-WORLD-004C. O total de 10.009 raízes representadas na cena é composto pelos **10.008 elementos vegetais do Painter mais uma árvore manual preexistente**; portanto os 10.008 elementos solicitados foram preservados sem regeneração. A caverna TRELLIS.2 continua carregada, sem alteração de geometria ou interior.

## Capturas reais

Capturas feitas pelo Godot 4.4 em OpenGL Compatibility, 1280 × 720. As imagens “antes” usam o ambiente sólido e a iluminação de referência anteriores à alteração, no mesmo projeto e com enquadramentos correspondentes.

### Comparação panorâmica — meio-dia

| Antes | Depois |
|---|---|
| ![Panorama antes](assets/rap-world-006/before-panorama.png) | ![Panorama de meio-dia](assets/rap-world-006/meio-dia-panorama.png) |

### Comparação na altura da raposa

| Antes | Depois |
|---|---|
| ![Altura da raposa antes](assets/rap-world-006/before-fox-spawn.png) | ![Altura da raposa ao meio-dia](assets/rap-world-006/meio-dia-altura-raposa.png) |

### Ciclo atmosférico — panoramas

| Amanhecer | Meio-dia | Entardecer | Noite |
|---|---|---|---|
| ![Amanhecer](assets/rap-world-006/amanhecer-panorama.png) | ![Meio-dia](assets/rap-world-006/meio-dia-panorama.png) | ![Entardecer](assets/rap-world-006/entardecer-panorama.png) | ![Noite](assets/rap-world-006/noite-panorama.png) |

### Altura da raposa, floresta e água

| Período | Altura da raposa | Interior da floresta | Rio/lago |
|---|---|---|---|
| Amanhecer | ![](assets/rap-world-006/amanhecer-altura-raposa.png) | ![](assets/rap-world-006/amanhecer-interior-floresta.png) | ![](assets/rap-world-006/amanhecer-rio-lago.png) |
| Meio-dia | ![](assets/rap-world-006/meio-dia-altura-raposa.png) | ![](assets/rap-world-006/meio-dia-interior-floresta.png) | ![](assets/rap-world-006/meio-dia-rio-lago.png) |
| Entardecer | ![](assets/rap-world-006/entardecer-altura-raposa.png) | ![](assets/rap-world-006/entardecer-interior-floresta.png) | ![](assets/rap-world-006/entardecer-rio-lago.png) |
| Noite | ![](assets/rap-world-006/noite-altura-raposa.png) | ![](assets/rap-world-006/noite-interior-floresta.png) | ![](assets/rap-world-006/noite-rio-lago.png) |

### Caverna, lago e painel

![Caverna TRELLIS.2 sob luz diurna](assets/rap-world-006/caverna-diurna.png)

![Lago sob luz diurna](assets/rap-world-006/lago-diurno.png)

![Painel atmosférico](assets/rap-world-006/painel-atmosferico.png)

O detalhe da caverna foi verificado sob luz diurna: o modelo permanece reconhecível, as texturas e o musgo continuam legíveis, e a abertura permanece escura em relação ao exterior. Não inferi uma passagem transitável a partir dessa imagem. A investigação da profundidade da cavidade e qualquer abertura do terreno/interior ficam fora desta etapa.

## Validação técnica

O script `godot/tests/validate_rap_world_006.gd` valida carregamento, continuidade em 0/1, fração visual externa, céu/noite, água, painel, névoa, caverna, terreno e estrutura MultiMesh. Uma execução concluída registrou **19 verificações aprovadas, 0 falhas**. A repetição após o ajuste final de otimização das estrelas excedeu 22 segundos e não encerrou; assim, o resultado 19/0 não é atribuído à repetição final. As capturas gráficas completas, incluindo os quatro horários, foram geradas com a versão final do shader e não registraram erros de parse ou shader.

O script de captura gerou as vistas acima e registrou:

- 112 lotes e 10.009 instâncias representadas;
- 39 lotes de cobertura do solo e 73 lotes restantes com sombras;
- terreno ainda sem lançamento de sombras;
- caverna TRELLIS.2 carregada;
- cenas e shaders sem erros de parse/shader durante a execução das capturas.

As câmeras panorâmica e na altura da raposa foram executadas nas configurações comparáveis do projeto. Não alterei o renderizador global nem a composição de vegetação. Os arquivos de manifesto e caminhabilidade não foram escritos.

## Desempenho

Medição no Godot 4.4, OpenGL Compatibility, 1280 × 720, Radeon RX 580 2048SP, câmera panorâmica idêntica, 120 quadros de aquecimento e 20 segundos de amostragem. O benchmark esconde o painel de inspeção para comparar o custo visual do mundo com a referência de 31,23 FPS.

| Câmera | Referência | RAP-WORLD-006 | Diferença |
|---|---:|---:|---:|
| Panorâmica | 31,23 FPS | 30,20 FPS (p95 34,32 ms) | −1,03 FPS (−3,3%) |
| Altura da raposa | não havia referência equivalente | 30,12 FPS (p95 34,52 ms) | — |

O benchmark panorâmico atende por margem pequena à meta desejada de 30 FPS; a diferença para a referência é mensurável. A amostragem do painel aberto não foi separada do benchmark. O resultado não é garantia de desempenho em todas as máquinas ou situações.

## Avisos e limitações conhecidas

1. A abertura do painel de autoria da cena com 10.008 nós vegetais excedeu o limite de 180 segundos usado na captura automatizada e foi encerrada. Não houve gravação nem modificação da cena por essa tentativa. A integração atmosférica pertence à cena base compartilhada e a cena otimizada foi capturada; não há captura equivalente da cena de autoria. Isso limita a comparação visual direta entre as duas cenas nesta entrega.
2. Ao encerrar o processo gráfico de captura, o Godot informou alocações RID de malhas, materiais, shaders, textura e instâncias de SceneCull, além de objetos ainda vivos no ObjectDB. As capturas terminaram com código 0 e não houve erro de shader durante a cena, mas os avisos de encerramento continuam sem causa isolada. A repetição headless da validação também não encerrou em 22 segundos. Isso requer uma investigação de ciclo de vida dos recursos, separada da avaliação artística.
3. A vista ao nível da raposa mostra as lâminas de capim altas já existentes no primeiro plano. Elas não foram redistribuídas nem remodeladas nesta etapa.
4. A luz rasa de alvorada/entardecer ainda produz sombras compridas; a direção solar é a causa identificada. A opacidade foi reduzida, sem reativar sombras do terreno.
5. A validação artística é do responsável pelo projeto. As capturas são reais e estão disponíveis para revisão; esta entrega não declara aprovação artística.

## Origem e licenciamento da caverna

Conforme a documentação RAP-WORLD-005D: modelo informado pelo responsável como gerado pelo Microsoft TRELLIS.2 a partir de referência artística personalizada e fornecido para uso neste projeto. Nenhum texto de licença pública ou autorização de redistribuição independente foi apresentado. A implementação atual não altera nem redistribui esse asset; as condições de origem devem acompanhar o arquivo conforme o registro anterior.

## Arquivos desta etapa

- Alterados: `godot/scripts/DayNightPreview3D.gd`, `godot/scripts/GeographyWaterPreview3D.gd`, `godot/shaders/stylized_water.gdshader`, `godot/scenes/WorldGeography3D.tscn`.
- Criados: `godot/shaders/stylized_atmosphere.gdshader`, `godot/scripts/AtmosphereInspectionPanel.gd`, `godot/tests/capture_rap_world_006.gd`, `godot/tests/benchmark_rap_world_006.gd`, `godot/tests/validate_rap_world_006.gd`.
- Capturas: `docs/assets/rap-world-006/`.
- Backup anterior às mudanças: `backups/RAP-WORLD-006-pre-change/`.

## Uso do painel

Execute o mundo, pressione **F6** ou clique em **Atmosfera**. Use o controle de horário ou os quatro horários rápidos para inspecionar a luz. O botão de reprodução executa a demonstração visual com a velocidade selecionada. Névoa, nuvens e FPS podem ser alternados no painel. **PRÉVIA VISUAL** identifica claramente que essa reprodução não é o relógio da simulação. Sistemas externos podem definir o valor de 0 a 1 por `set_day_fraction(value)`.

## Gate da etapa

RAP-WORLD-006 está implementada e documentada. As capturas aguardam revisão artística do responsável; os avisos de RID/SceneCull e a captura da cena de autoria permanecem registrados como limitações técnicas. Nenhuma tarefa RAP-WORLD-007 foi iniciada.

## Correção posterior — abertura das cenas no editor

Após a integração, a abertura do mundo no editor apresentou conflitos de nomes em descendentes de cenas de tocas e rochas. A causa identificada foi `NaturalStructureBuilder3D.gd`: no `_ready()` de uma instância `@tool`, ele removia e gerava novamente filhos que já estavam serializados como descendentes editáveis das instâncias `PackedScene`. O script agora preserva esses filhos e só gera geometria quando a estrutura chega sem geometria serializada. Cenas de estrutura independentes continuam podendo gerar seus filhos na primeira entrada.

Backup do script anterior: `backups/RAP-WORLD-006-scene-open-fix/NaturalStructureBuilder3D.gd`. Verificação do Godot 4.4 em modo editor/headless: **zero avisos de conflito de nome de nó**, processo encerrado com código 0. O teste ainda emitiu uma ocorrência genérica de diálogo/progresso durante a restauração headless de várias abas previamente abertas; essa mensagem não continha conflito de nome de nó. Nenhuma cena, transform, malha, estrutura, terreno ou lote de vegetação foi regravado por esta correção.
