# RAP-WORLD-002 — Recursos hídricos e materiais de água

## Escopo

O rio e o lago da cena `godot/scenes/WorldGeography3D.tscn` agora usam um material reutilizável com shader nativo do Godot 4.4. A água continua sendo somente visual: não recebeu colisão, não altera a caminhabilidade, o manifesto nem o backend Python. A cena geográfica, o terreno, a bacia e o perfil longitudinal existentes foram preservados.

## Diagnóstico e correções

O script anterior gerava uma faixa única para o rio, atravessando a área do lago. As duas malhas antigas também usavam a ordem de triângulos oposta à normal superior esperada. A geometria coplanar e o contorno da malha do lago deixavam pequenas linhas de terreno visíveis junto às margens. O script antigo era ainda uma representação estática, sem material reutilizável configurável.

`GeographyWaterPreview3D.gd` agora deriva a faixa do rio das funções autoritativas de centro, largura e nível de `GeographyTerrain3D.gd`. A margem do lago é calculada por amostragem da altura do terreno contra o nível configurado; a linha é suavizada ao redor do contorno e recuada localmente quando uma faceta de terreno ultrapassaria a água. Onde o relevo permanece abaixo do nível no limite da bacia, a borda geográfica existente é mantida como limite visual. A superfície visível fica 0,3 m acima da linha geográfica e se sobrepõe 0,2 m à margem; juntos, esses pequenos afastamentos evitam coplanaridade e cobrem fendas rasterizadas sem alterar o relevo. As seções do rio dentro da superfície do lago são removidas, as margens laterais são recortadas pelo mesmo polígono e uma faixa de transição aproxima o nível do curso ao nível do lago na entrada e na saída. A água não altera a altura do terreno.

As normais e winding das duas malhas apontam para cima. A malha do lago usa o mesmo perfil irregular da bacia. A cor dos vértices comunica profundidade aparente (centro mais profundo, margens mais rasas); nenhuma disponibilidade ou profundidade física é criada.

## Material e renderer

O recurso `godot/shaders/stylized_water.gdshader` usa `source_color` nos parâmetros de cor. Assim, valores hexadecimais do Inspector são tratados como sRGB pelo Godot e convertidos para o espaço de shader corretamente. Isso evita multiplicar cores sRGB como se já fossem lineares, a causa corrigida na etapa 001C.

O projeto permanece em `gl_compatibility`. O shader usa `unshaded` para manter a paleta previsível com a iluminação do preview; Fresnel e glints são calculados nele, sem screen-space reflection, refração de tela, dependências ou mudança global do renderer. As ondulações são leves. No rio, `UV.y` acompanha o comprimento acumulado do eixo sinuoso, permitindo que o fluxo visual siga as curvas; o lago usa movimento lento e sem correnteza. Seis anéis geométricos entre o centro e a margem reduzem grandes facetas de cor.

Paleta inicial:

- Rasa: `#70B6C3`
- Intermediária: `#508FA4`
- Profunda: `#366F86`
- Espuma estilizada: `#DBEEF0`

## Controles no Inspector

Selecione `Water/WaterPreview3D`:

- **Níveis e resolução:** `Lake Level M`, `Lake Surface Offset M`, `Lake Shore Overlap M`, `River Sample Spacing M`, `River Surface Offset M`.
- **Cores da água:** rasa, intermediária, profunda, espuma e opacidade (`Water Transparency`).
- **Ondulações:** intensidade, velocidade e velocidade visual da correnteza.
- **Reflexos e margens:** intensidade do reflexo estilizado, Fresnel e espuma.
- **Depth Transition:** largura da transição cromática entre água funda e rasa.
- **Regenerar superfícies de água:** refaz somente as superfícies aquáticas; não toca nos objetos colocados manualmente.

As propriedades têm limites no Inspector. Cores são recursos visuais, e o canal de profundidade usado pela malha é uma estimativa artística, não dado do manifesto.

## Validação

Executado com Godot 4.4 headless:

- `res://tests/validate_water_002.gd`: carregamento da cena, recurso do shader, material nas duas superfícies, malhas não vazias, normais ascendentes, underlap do rio sempre abaixo do lago, regeneração determinística, ausência de colisores de água e preservação de rio/lago não caminháveis.
- A malha do lago cobre os pontos amostrados do terreno: altura máxima medida de 0,34 m sob uma superfície visual a 0,45 m.
- `res://tests/validate_world_geography_001b.gd`: limites 250 × 250 m, colisão e amostragem, clareira caminhável, água não caminhável, relevo, seed, câmeras, iluminação e exportação do manifesto.
- `brain/.venv/Scripts/python.exe -X utf8 -m app.experiments.world3d_demo --manifest ..\godot\.rap-world-001b-validation.json`: manifesto exportado aceito pelo importador Python; resposta `status: valid`.

## Inspeção gráfica

O Godot 4.4 foi executado com OpenGL 3.3 Compatibility em uma Radeon RX 580. A cena foi capturada em câmeras aérea, panorâmica, altura da raposa e detalhe da ligação rio-lago:

![Vista aérea](assets/rap-world-002-aerea.png)

![Vista panorâmica](assets/rap-world-002-panorama.png)

![Vista na altura da raposa](assets/rap-world-002-raposa.png)

![Detalhe da ligação rio-lago](assets/rap-world-002-conexao-rio-lago.png)

As imagens confirmam as cores do shader no renderer real e a continuidade geral entre o curso e o lago. No enquadramento muito próximo ainda aparece aliasing/moire do relevo triangulado junto às margens; isso é originado pelo terreno e sua amostragem, não por um segundo plano de água. A malha do terreno foi preservada por estar fora do escopo. A avaliação artística fina das margens segue recomendada no viewport do editor.

## Comandos

No PowerShell, a partir da raiz do repositório:

```powershell
$env:APPDATA = "$env:LOCALAPPDATA\Temp\GodotRaposaData"
& "%USERPROFILE%\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64_console.exe" --headless --path .\godot --script res://tests/validate_water_002.gd
& "%USERPROFILE%\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64_console.exe" --headless --path .\godot --script res://tests/validate_world_geography_001b.gd
& "%USERPROFILE%\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64_console.exe" --path .\godot --script res://tests/capture_water_002.gd
```

Para inspecionar graficamente, abra `godot/scenes/WorldGeography3D.tscn` no Godot e execute a cena. Use as câmeras de inspeção existentes para conferir o panorama e a ligação do rio ao lago. Os parâmetros de água podem ser alterados no Inspector do nó `WaterPreview3D`; a cena pode ser executada novamente para comparar cores, transparência e movimento.

## Limitações

- A água não refrata a cena nem calcula reflexos físicos; o renderer Compatibility recebe somente o Fresnel/glint estilizado do shader.
- A transparência é controlada visualmente e pode variar na percepção conforme ângulo e iluminação.
- A profundidade aparente é uma gradação artística de cor, não uma medição da profundidade da bacia.
- A captura próxima evidencia aliasing do terreno junto à margem; uma correção correspondente exigiria revisar a amostragem/geometria geográfica fora desta tarefa.
- Nenhuma chamada externa de IA foi realizada. Nenhum banco ou registro histórico foi alterado.
