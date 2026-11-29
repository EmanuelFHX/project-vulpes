# RAP-WORLD-004D — Otimização de vegetação e desempenho gráfico

## Resultado

A vegetação decorativa foi convertida para uma cena de execução separada com `MultiMeshInstance3D`. A cena de autoria e seus 10.008 elementos pintados continuam intactos e editáveis. A medição gráfica sustentada passou de 24,47 para 31,60 FPS no equipamento disponível, atingindo a referência mínima de 30 FPS nesta perspectiva e resolução.

O ganho veio do agrupamento e da redução de objetos ativos; nenhum elemento foi apagado, redimensionado ou redistribuído. O benchmark representa uma perspectiva panorâmica específica, não garante o mesmo resultado em todas as câmeras ou máquinas.

## Preservação e backup

Antes da alteração foi criada uma cópia byte a byte de `godot/scenes/WorldGeography3DDecorated.tscn` em `backups/rap-world-004d-before/WorldGeography3DDecorated.tscn`.

- SHA-256 da cena de autoria antes da geração: `e47850d0c2b1b57e7e5ea5cd433eb772fb5f751afe31e4e15bf0c74724ac31c4`.
- SHA-256 da cópia: o mesmo valor.
- A cena de autoria permaneceu com esse hash após a geração.
- A árvore manual `BirchTree_1`, a cena geográfica-base e os arquivos da biblioteca foram mantidos.

A nova saída é `godot/scenes/WorldGeography3DDecoratedOptimized.tscn`. Ela é regenerável e independente; não substitui a cena decorada usada pelo Painter.

## Diagnóstico e arquitetura

O custo principal era a renderização individual das instâncias: a cena carregava 30.072 nós e 10.013 `MeshInstance3D`, com aproximadamente 15 mil chamadas de desenho por quadro. O benchmark confirmou o gargalo de submissão de objetos. A geometria estática do terreno e da água permaneceu sem alterações.

O novo baker substitui somente roots com o metadado `vegetation_painter_managed` na cópia destinada à execução. A cena de autoria não é modificada pela conversão. Cada batch combina:

- Caminho do recurso e caminho da malha dentro da cena, incluindo todos os `MeshInstance3D` de modelos compostos.
- Assinatura de materiais e propriedades de renderização compatíveis.
- Célula espacial e configurações de sombras, camadas e GI.

Cobertura rasteira usa células de 25 × 25 m; demais categorias usam células de 50 × 50 m, alinhadas aos setores conceituais existentes. Transformações globais relativas à raiz da cena são copiadas para cada instância do MultiMesh. O `custom_aabb` de cada batch é calculado a partir das malhas e transforms que ele contém, para manter o descarte de objetos fora do campo de visão correto.

Quando um modelo não possui malha utilizável ou não permite aplicar um override de material sem perda, o baker o deixa como instância normal na cena otimizada e lista o motivo. A geração atual não encontrou modelos incompatíveis.

## Integridade da composição

Inventário antes e depois:

| Categoria | Roots gerenciados preservados |
|---|---:|
| Árvores | 1.345 |
| Arbustos | 371 |
| Grama e cobertura rasteira | 7.853 |
| Rochas | 381 |
| Troncos | 58 |
| **Total** | **10.008** |

A validação gráfica carregou as duas cenas e comparou cada transform de malha de origem com a lista de transforms dos MultiMeshes, incluindo bases, rotação, escala e posição. Resultado: 10.008 roots de autoria, 10.008 malhas representadas uma vez, 112 batches, zero roots incompatíveis. Também foi confirmada a presença da árvore manual nas duas cenas. A validação não executa nem altera o gerador RAP-WORLD-004B.

## Benchmark reproduzível

Condições idênticas: Godot 4.4, renderer OpenGL Compatibility, AMD Radeon RX 580 2048SP, janela 1280 × 720, câmera panorâmica fixa (`(6, 58, 92)` olhando para `(15, 2, -18)`), 120 quadros de aquecimento e amostragem por 20 segundos. Os FPS e tempos vêm da mesma rotina local em ambas as cenas.

| Métrica | Cena de autoria | MultiMesh otimizada | Variação |
|---|---:|---:|---:|
| FPS médio observado | 24,47 | 31,60 | +29,1% |
| Tempo médio por quadro | 40,87 ms | 31,65 ms | −22,6% |
| P95 por quadro | 45,32 ms | 32,59 ms | −28,1% |
| Chamadas de desenho médias | 15.349 | 697 | −95,5% |
| Primitivas reportadas pelo monitor Godot | 1.525.714 | 202.744 | −86,7%* |
| Nós da cena | 30.072 | 161 | −99,5% |
| `MeshInstance3D` / `MultiMeshInstance3D` | 10.013 / 0 | 5 / 112 | — |
| Objetos no monitor Godot | 31.564 | 1.724 | −94,5% |
| Memória estática reportada | 171,3 MiB | 52,4 MiB | −69,4% |
| Casters de sombra | 10.011 | 115 | −98,9%** |
| Sombras direcionais | Ligadas | Ligadas | Preservadas |

\* `RENDER_TOTAL_PRIMITIVES_IN_FRAME` é o contador do renderer durante o quadro e pode contar MultiMesh de modo diferente de instâncias individuais; os transforms e a quantidade de instâncias são verificados separadamente. Não interprete essa métrica isolada como redução equivalente do número total de triângulos armazenados.

\** As instâncias continuam com a configuração de sombra herdada por batch; o monitor conta o caster MultiMesh como um objeto, não como cada instância. O projeto não desativou sombras para obter o resultado.

A referência de 30 FPS foi alcançada nesta configuração, mas 60 FPS não foi alcançado. O inventário preliminar anterior indicava 2 FPS e 24.358 chamadas; esse valor não era uma amostragem sustentada. Nesta comparação controlada, a referência da cena de autoria foi 24,47 FPS e 15.349 chamadas de desenho.

## Arquivos

### Criados

- `godot/addons/vegetation_painter/vegetation_multimesh_baker.gd` — geração reversível da cena agrupada.
- `godot/scenes/WorldGeography3DDecoratedOptimized.tscn` — saída otimizada regenerável.
- `godot/tests/bake_world_004d.gd` — geração de teste pelo renderer gráfico.
- `godot/tests/validate_world_004d.gd` — comparação de contagem e transforms.
- `godot/tests/validate_world_004d_headless_guard.gd` — confirma que bake headless é recusado sem tocar na saída.
- `godot/tests/benchmark_world_004d.gd` — benchmark e capturas comparáveis.
- `backups/rap-world-004d-before/WorldGeography3DDecorated.tscn` — cópia de segurança da autoria.
- `docs/assets/rap-world-004d-before.png` e `docs/assets/rap-world-004d-after.png` — capturas do benchmark.

### Modificados

- `godot/addons/vegetation_painter/vegetation_painter_plugin.gd` — ação explícita de geração e aviso após alterações feitas pelo Painter.
- `godot/addons/vegetation_painter/vegetation_painter_dock.gd` — botão “Gerar/atualizar cena MultiMesh otimizada”.
- `godot/tests/validate_world_004b.gd` — valida também a composição atual do Painter. Os testes estritos de clareira, reserva da caverna, inclinação e corredor do rio continuam sendo aplicados aos elementos gerados originalmente por 004B; para a composição manual são preservadas as verificações de limite, alinhamento, categorias e árvore manual. Isso evita tratar escolhas posteriores do operador como saída imutável do gerador.
- `docs/rap-world-004d-otimizacao-vegetacao.md` — este relatório.

## Uso no editor

1. Abra `godot/scenes/WorldGeography3DDecorated.tscn` no Godot.
2. No painel inferior **Vegetation Painter**, use **Gerar/atualizar cena MultiMesh otimizada**. A ação salva a autoria e cria/atualiza a cena separada.
3. Para continuar compondo, edite sempre a cena decorada original com o Painter. Pintar, apagar ou realinhar pelo Painter marca a saída como desatualizada no painel.
4. Gere novamente depois de qualquer alteração de autoria antes de executar a versão otimizada. Alterações manuais feitas fora do Painter também exigem regeneração explícita.
5. Abra `WorldGeography3DDecoratedOptimized.tscn` e execute a cena atual com **F6** para avaliar a execução otimizada. A cena-base original continua disponível como fallback e comparação.

A geração requer o renderer gráfico normal. O baker recusa execução headless, pois o renderer dummy do Godot não conserva transforms de instância no recurso MultiMesh. A saída otimizada é somente uma representação visual de vegetação decorativa; não altera o manifesto, colisões, caminhabilidade, backend ou objetos funcionais.

Para repetir o benchmark fora do editor, execute no PowerShell (o primeiro comando mede autoria; o segundo mede a cena otimizada):

```powershell
$godot = '%USERPROFILE%\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64.exe'
$project = '%PROJECT_ROOT%\godot'
& $godot --path $project --resolution 1280x720 --script res://tests/benchmark_world_004d.gd
& $godot --path $project --resolution 1280x720 --script res://tests/benchmark_world_004d.gd -- optimized
```

As imagens são atualizadas em `docs/assets/rap-world-004d-before.png` e `docs/assets/rap-world-004d-after.png`. Para validar transforms e fidelidade, execute `res://tests/validate_world_004d.gd` em uma sessão gráfica; não use o renderer headless para gerar ou validar os buffers MultiMesh.

## Validações executadas

- Cena de autoria e cena otimizada carregadas graficamente no Godot 4.4.
- 10.008 transforms comparados, sem perdas ou duplicações; 112 MultiMeshes; zero incompatibilidades.
- Benchmark gráfico de 20 segundos antes e depois nas mesmas condições, com screenshots gravadas.
- Compatibilidade do Painter: presets, catálogo, pintura/apagamento e proteção da árvore manual.
- Botão de atualização MultiMesh, aviso de saída desatualizada e recusa segura da geração headless.
- Compatibilidade da composição 004B atual: 10.008 roots gerenciados; 1.345 árvores, 371 arbustos, 7.853 plantas rasteiras e 439 elementos de rocha/tronco.
- RAP-WORLD-001B: dimensões, malha determinística, colisão, caminhabilidade, água, cenário externo e exportação do manifesto — aprovada.
- RAP-WORLD-002: shader e geometria de água, canal, margens, não caminhabilidade e determinismo — aprovada.
- RAP-WORLD-003: biblioteca de 150 cenas, galeria, composição experimental, materiais e iluminação — aprovada.

Os testes da geometria exportaram apenas o artefato temporário de validação; nenhum manifesto histórico ou banco foi usado como destino.

## Capturas

Mesma câmera e enquadramento na comparação:

![Cena decorada antes do MultiMesh](assets/rap-world-004d-before.png)

![Cena decorada depois do MultiMesh](assets/rap-world-004d-after.png)

## Limitações e decisões

- Foi criada uma cena otimizada separada em vez de converter a autoria. Isso mantém reversibilidade e compatibilidade com o Painter.
- O resultado do benchmark depende de GPU, driver, resolução e câmera. A passagem da referência de 30 FPS não representa garantia para outros dispositivos.
- A medição foi feita com uma perspectiva panorâmica, não com uma rota de câmera ou perfil de jogo completo.
- O contador de primitivas do renderer não é uma contagem independente de triângulos de todas as instâncias MultiMesh.
- A composição manual permanece editável e a cena otimizada é uma saída derivada. Depois de qualquer alteração, deve ser regenerada.
- O renderer global, backend Python, manifesto, bancos, regras de caminhabilidade e cena-base não foram alterados.
