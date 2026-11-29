# RAP-WORLD-001C — Correção artística do terreno

## Escopo

Esta revisão corrige a apresentação da cena `godot/scenes/WorldGeography3D.tscn` sem reconstruir o gerador e sem alterar o contrato do manifesto. Permanecem 250 × 250 m simuláveis, 25 setores conceituais, seed configurável, malha/colisão coincidentes, rio e lago existentes e pano de fundo externo opcional. O backend Python não foi modificado.

## Diagnóstico visual

As capturas fornecidas mostravam grama amarelo-neon e superfícies superexpostas. As causas identificadas foram:

1. As cores hexadecimais de `Color` são valores sRGB e estavam sendo gravadas diretamente no atributo de cor dos vértices. O material usa essa cor como albedo e o shader a interpreta no espaço linear; a ausência da conversão sRGB → linear elevava os valores exibidos. A amostra `#73964B` passa agora de `(0.451, 0.588, 0.294)` sRGB para aproximadamente `(0.171, 0.305, 0.070)` linear, uma única vez após a composição da paleta.
2. A cor de albedo do material permanece branca, portanto não havia multiplicação adicional colorida. A contribuição da luz direcional e do ambiente foi revisada para não compensar artificialmente cores incorretas.
3. A prévia de dia/noite convertia o progresso do dia em uma rotação que apontava os raios para cima durante o dia. Isso deixava a superfície sombreada mesmo com energia elevada. A curva solar agora tem nascer em 0,25, meio-dia em 0,50 e pôr do sol em 0,75; a direção diurna aponta para o terreno.
4. A mancha circular vinha da mistura de uma cor de clareira relativamente clara com uma contribuição de terra acionada por baixa altitude, criando uma fronteira visível. A mistura cromática foi reduzida e suavizada, e a contribuição de solo baixo foi diminuída e suprimida dentro da clareira.
5. O pano de fundo usa material sem iluminação e cores de vértice convertidas para linear. Foi alinhado à borda de 125 m do mapa e sua paleta interpola a cor da borda para `#627D59`; ele permanece decorativo e sem colisão.

## Alterações

- `godot/scripts/GeographyTerrain3D.gd`: conversão de cor sRGB, paleta contida e redução da mancha de terra; relevo norte com amplitudes variadas e altura configurável padrão de 35 m.
- `godot/scripts/ScenicBackdrop3D.gd`: continuidade na borda do mapa, paleta de borda/distância e conversão linear das cores.
- `godot/scripts/DayNightPreview3D.gd`: curva solar e orientação dos raios corrigidas; prévia visual permanece não autoritativa.
- `godot/scripts/InspectionCameraSet3D.gd`: câmera ao nível dos olhos posicionada pela altura amostrada do terreno e atalhos para as três vistas.
- `godot/scenes/WorldGeography3D.tscn`: tonemapping linear para evitar a compressão escura dos tons médios e câmeras de inspeção.
- `godot/tests/validate_world_geography_001b.gd`: verifica conversão de cor, clareira, iluminação diurna descendente, câmeras, dimensões, colisão, caminhabilidade, seed, hidrografia existente, pano de fundo e exportação.

Não foram alterados o backend, o manifesto, a geometria da água, os registros históricos, as dependências ou os bancos de dados.

## Paleta e parâmetros

| Uso | Cor / valor |
|---|---|
| Grama principal | `#73964B` |
| Clareira (sutil, misturada à grama) | `#92A963` |
| Grama escura | `#527344` |
| Terra | `#705440` |
| Solo seco | `#A58B69` |
| Rocha | `#777E80` |
| Terreno distante | `#627D59` |
| Dimensão | 250 × 250 m; resolução padrão 2 m |
| Seed | 13001 |
| Altura da cadeia norte | `mountain_height_m = 35 m`; resultado amostrado depende da seed e do relevo |
| Tonemapping | Linear (`tonemap_mode = 0`); ambiente 0,60 |
| Prévia solar | `day_fraction = 0,40`; nascer 0,25, meio-dia 0,50, pôr do sol 0,75 |
| Altura dos olhos na câmera | 1,65 m acima do relevo amostrado |
| Variação de cor por face | amplitude 0,06; frequência 0,045 m⁻¹ |

Os valores cromáticos são referências de direção artística, não uma calibração colorimétrica entre monitores. A geometria Low Poly e a precisão da malha/colisão continuam na resolução já configurada; não houve redução de resolução.

## Câmeras de inspeção

Ao executar a cena pelo Godot, clique dentro da janela do jogo e use:

- `1`: visão aérea.
- `2`: panorama.
- `3`: visão à altura dos olhos da raposa.

A câmera da raposa ajusta sua altura a `TerrainMesh.height_at`; assim não fica enterrada quando o relevo local muda. Essas câmeras servem à inspeção artística e não mudam a autoridade do backend.

## Validação reproduzível

No PowerShell, a partir da raiz do repositório, com Godot 4.4 instalado no caminho usado nesta máquina:

```powershell
$env:APPDATA = "$env:LOCALAPPDATA\Temp\GodotRaposaData"
& '%USERPROFILE%\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64_console.exe' --headless --path godot --script res://tests/validate_world_geography_001b.gd
```

Para validar também a importação do JSON pelo backend, preserve-o apenas durante o teste:

```powershell
$env:RAP_WORLD_KEEP_MANIFEST = '1'
& '%USERPROFILE%\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64_console.exe' --headless --path godot --script res://tests/validate_world_geography_001b.gd
Push-Location brain
.venv\Scripts\python.exe -X utf8 -m app.experiments.world3d_demo --manifest ..\godot\.rap-world-001b-validation.json
Pop-Location
Remove-Item godot\.rap-world-001b-validation.json
Remove-Item Env:\RAP_WORLD_KEEP_MANIFEST
```

### Evidências desta revisão

- Godot 4.4 carregou e executou a cena graficamente. A cor fluorescente foi eliminada; após suavizar a mistura da clareira, ela deixou de apresentar o disco amarelo/marrom nítido. A orientação diurna agora ilumina o terreno a partir de cima.
- Foram inspecionadas as vistas aérea, panorâmica e à altura da raposa. A câmera ao nível do solo foi corrigida para usar a elevação local. As imagens foram exibidas durante a sessão, mas não foram salvas como arquivos de captura no repositório.
- O teste headless da RAP-WORLD-001B passou: extensão 250 × 250 m, colisão alinhada à malha, clareira 100% caminhável nos pontos amostrados, determinismo para seed igual, diferença com seed alterada, rio com largura variável, lago irregular e exportação do manifesto.
- Elevações amostradas ao norte: `-0,92..42,98 m`; pico dentro da faixa-alvo de 25–45 m.
- O importador `app.experiments.world3d_demo` retornou `status: valid`, schema 1 e coordenadas `godot_xz_to_python_xy_v1`. O manifesto foi removido após a validação.
- A primeira tentativa headless falhou porque o Godot não podia criar seu diretório de dados em `AppData\Roaming`. Reexecutar com `APPDATA` temporário permitiu a validação completa; não foram instaladas dependências.

## Limitações

- O pano de fundo é uma malha distante aproximada. A paleta foi alinhada com a borda, mas não constitui continuidade de navegação, colisão ou geografia simulável.
- Na câmera muito baixa, a malha de 2 m produz aliasing/moire visível perto do horizonte. A malha e a colisão permanecem em resolução 2 m para preservar o custo atual; aumentar a densidade exigiria avaliação própria de custo e não foi feito sem evidência de benefício.
- A visualização mostrou contornos finos escuros em alguns trechos da superfície do lago. A água foi mantida intacta por restrição desta tarefa; esse detalhe deve ser revisto numa etapa que permita tocar na malha de água.
- A silhueta das montanhas está mais variável e chega a 42,98 m, mas a cena ainda é uma base geográfica sem vegetação; a composição final e a escala visual dependem da autoria manual posterior.
- A aparência final depende do monitor, do renderer e da composição manual que será adicionada. Esta etapa não inclui vegetação, fauna nem água física.
- As capturas visuais foram inspecionadas ao vivo, mas não ficaram arquivadas como imagens locais.

## Veredito

**APTO COM RESSALVAS NÃO IMPEDITIVAS.** Geometria, integração e validação do manifesto passaram; a inspeção gráfica confirmou as três câmeras e a correção da fluorescência/mancha da clareira. Capturas não foram persistidas como arquivos e a arte final continuará dependendo da composição manual do cenário.
