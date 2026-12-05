# RAP-WORLD-009A.2 — Especificação da convenção espacial versionada

**Estado:** especificação concluída; nenhuma correção de produção implementada.
**Data:** 2026-11-30

## Síntese

A convenção aceita atualmente pelo backend, `godot_xz_to_python_xy_v1`, copia Godot Z para Python Y. Isso é compatível com o texto histórico do RAP-013, mas contradiz a geografia atual, que usa Z negativo ao norte, e o contrato Python, que define Y positivo ao norte. O replay ao vivo já aplica sinal negativo ao projetar Python Y em Godot Z; o exportador histórico E-003 ainda grava o sinal positivo. O zero do spawn não revela nenhuma dessas diferenças.

Recomenda-se adicionar **uma segunda convenção explícita**, `godot_xz_to_python_xy_v2`, com `python.x=godot.x` e `python.y=−godot.z`, preservando v1 sem mudança. Manter o schema estrutural em versão 1 se os campos não mudarem; `schema_version` e `coordinate_system` são eixos de compatibilidade diferentes. O importador deve normalizar as consultas de posição na fronteira, mantendo alturas e máscaras armazenadas em ordem nativa Godot. A futura versão deve receber um `environment_id` novo para isolar memórias espaciais. Isso é uma recomendação arquitetural, não autorização para implementar 009B ou alterar contratos.

## Estado do trabalho e escopo

O working tree já tinha alterações de documentação da 009A e 009A.1 (`docs/knowledge/INDEX.md`, `PROJECT_STATE.md`, `ROADMAP.md`, seus relatórios e ferramentas/manifesto 009A.1). Foram preservadas. Esta 009A.2 modifica apenas este relatório e os índices documentais para registrar a especificação. Não houve leitura ou escrita de bancos, inicialização de serviços, chamada de provider, execução de experimento ou edição de código de produção.

## 1. Inventário dos componentes afetados

| Componente/arquivo | Contrato ou comportamento observado | Impacto da v2 / ação futura |
|---|---|---|
| `brain/app/simulation/world3d.py` — `World3DManifest`, `Point3`, `HeightGrid` | `schema_version` está fixado em 1; `coordinate_system` aceita somente v1. `python_position()` copia `(x,z)`; bounds, altura, máscara, regiões e obstáculos operam em coordenadas do plano Godot. | Aceitar v1/v2; manter conversão explícita; garantir consultas Python XY em bounds/grade/polígonos/obstáculos/objetos/spawn. Compatibilidade v1 de regressão. |
| `brain/app/simulation/world.py` — `create_world_from_3d_manifest()` | Converte spawn/objetos, consulta altura/caminhabilidade e cria `WorldBounds` Python copiando os limites min/max Z. | Converter bounds v2 para `min_y=−max_z`, `max_y=−min_z`; spawn continua com y horizontal Python derivado de `−z`; altura visual do spawn permanece em `Point3.y`. |
| `brain/app/simulation/models.py`, `brain/app/schemas/contracts.py` | `WorldPosition` declara metros, +X leste e +Y norte; `WorldBounds` é XY; heading em graus −180…180. | Sem mudança semântica se adaptação ocorrer na borda do importador. Apenas testes de integração do mapeamento. |
| `brain/app/perception/sensor.py` | `bearing_from=degrees(atan2(dy,dx))`; zero leste, positivo anti-horário; bearing relativo normalizado para [−180,180). | A cognição permanece no referencial Python; não negar heading interno. Converter yaw só ao apresentar no Godot. |
| `brain/app/simulation/world.py` — waypoints, aproximação e caminhos | Calcula deslocamentos, distâncias, limites e segmentos em Python XY; usa o manifesto espacial quando existe. | Sem mudança de coordenadas da cognição; adaptador v2 do manifesto converte pontos e consultas geográficas uma única vez. |
| `brain/app/memory/sqlite_store.py`, `brain/app/memory/models.py` | Observações e lugares espaciais são persistidos em x/y e consultados por `environment_id`, agente e sessão/continuidade. O ambiente é parte da chave/escopo. | Nova identidade do ambiente para coordenadas refletidas; nunca misturar silenciosamente linhas v1 com v2. Sem migração nesta etapa. |
| `brain/app/experiments/live_demo.py`, `brain/app/api/routes.py`, `brain/app/live/events.py` | Snapshots carregam `fox_position`, `fox_heading_degrees`, `spatial.environment_id` e outros campos. Envelope live tem `schema_version=1`, payload genérico e sequência; não declara `coordinate_system`. | Adaptador futuro deve validar ambiente/convenção contra configuração local. Mudança de payload/protocolo exige aprovação; não inferir convenção apenas do heading ou da posição. |
| `godot/scripts/World3DAuthoring.gd` | Exporta schema 1, marcador v1 literal; serializa pontos, regiões, objetos, bounds e grade na ordem da cena Godot. | Exportar dados nativos X/Z sem reflexão e marcar v2 após decisão; não refletir aqui se o importador v2 também converte. |
| `godot/scripts/ReplayController.gd`, `WorldView.gd` | O modo live converte posição para `z=−Python y`; marcadores percebidos usam `x+distance·cos(heading+bearing)`, `z−distance·sin(...)`. Mapa 2D exibe Python XY. | Essa projeção já corresponde à v2 para posição/percepção. Testar heading para corpo da raposa; não duplicar negação em viewer e importador. |
| `brain/app/experiments/godot_replay_export.py` / `brain/tests/test_godot_replay_export.py` / `godot/scripts/WorldView.gd` | Replay E-003 gera `godot_3d.z=python.y`, declara `python_y: godot_z`; viewer offline consome `godot_3d`. O teste de coordenadas afirma apenas a origem `(0,0,0)`. | Preservar artefatos/leitores históricos como v1. Se houver formato novo, versionar o mapeamento e cobrir pontos não nulos; não reescrever replay histórico. |
| `godot/scripts/FoxMovementController3D.gd`, `FoxController.gd` | O controlador integrado usa `yaw=atan2(direction.x,direction.z)` e modelo com frente local +Z; o controlador histórico usa outra fórmula/fluxo. O RAP-007C registra a correção da raposa andando de ré. | Converter heading Python para yaw apenas no adaptador v2; calibrar o controlador usado em cada cena. Não trocar fórmula globalmente nem reaproveitar a convenção do controlador histórico sem teste. |
| `godot/data/world3d_vulpes.json`, `godot/tools/export_world3d_vulpes_manifest.gd`, `godot/tools/validate_world3d_vulpes_manifest.py` | Manifesto 009A.1 é v1, `rap-world-001-geography-v1`, grade nativa de 251×251, spawn em `(0,0)`. Validador espera v1. | Manter como fixture v1 imutável; criar novo manifesto/fixture v2 em tarefa futura aprovada. Não alterar nesta especificação. |
| Testes `brain/tests/test_spatial_memory.py`, `test_live_websocket.py`, `test_godot_replay_export.py`; `godot/tests/validate_world_geography_001b.gd` | Cobrem memória, snapshot/eventos, replay e exportação, mas não todos os sinais não nulos nem headings cardeais entre referencial Python e modelo. | Adicionar testes v1/v2, assimetria espacial, 63.001 células e yaw sem substituir asserts históricos. |

Busca literal de `godot_xz_to_python_xy_v1` no checkout encontrou o parser Python, exportador Godot, manifesto/validador 009A.1 e documentação/testes históricos citados. A semântica também aparece sem o literal em `ReplayController`, `WorldView`, replay E-003, geometria Python, memória e heading visual.

## 2. Convenções e transformação

| Direção | Atual v1 | Proposta v2 |
|---|---|---|
| Eixo horizontal leste/oeste | `python.x = godot.x` | `python.x = godot.x` |
| Eixo norte/sul | `python.y = godot.z` | `python.y = −godot.z` |
| Inversa | `godot.z = python.y` | `godot.z = −python.y` |
| Elevação | `godot.y` preservado em `Point3`; excluído de `WorldPosition` | Igual |

V2 é uma reflexão no eixo horizontal norte/sul, não rotação nem mudança de unidade. Distâncias euclidianas e comprimentos de segmentos permanecem iguais. A transformação é involutiva: aplicá-la duas vezes retorna ao ponto original. Coordenadas cognitivas, bearings e waypoints permanecem em XY Python; só pontos na borda Python/Godot recebem conversão.

## 3. Grades, regiões, spawn e objetos

**Estratégia recomendada: converter consultas no importador; não reordenar a exportação.** O arquivo Godot continua representando suas linhas na ordem nativa de Z crescente, com `origin_z` e bounds Godot. Para uma consulta Python `(x,y)`, o importador v2 converte uma vez para `z=−y` antes de procurar altura, máscara, bounds, polígonos e obstáculos. Mantêm-se a ordem e os valores de `heights`/`walkable_mask`; a altura `Point3.y` não muda.

Com domínio Godot `z∈[min_z,max_z]`, o domínio Python é `y∈[−max_z,−min_z]`. Para uma grade uniforme, `row=round((−y−origin_z)/spacing)` e `col=round((x−origin_x)/spacing)`. A linha da grade não é invertida no exportador. Alternativamente, materializar um cache interno com linhas revertidas também poderia funcionar, mas não se deve combinar essa opção com a conversão de sinal das consultas.

Aplicação por tipo:

- Alturas/máscara: consultar a célula Godot de `(x,−y)`; nunca refletir linhas e query simultaneamente.
- Regiões: testar o ponto convertido contra vértices que permanecem Godot nativos; winding invertido é aceitável para point-in-polygon sem orientação, mas testar bordas.
- Obstáculos circulares: transformar o centro `(x,z)` em `(x,−z)` antes de compará-lo com segmentos Python XY, ou converter toda a consulta para Godot uma única vez. Raio permanece métrico.
- Objetos funcionais e spawn: converter posição horizontal com v2; preservar `Point3.y` como elevação e validar a altura no ponto horizontal convertido.
- Bounds Python: usar X sem alteração e Y invertido por intervalo; não copiar `min_z` em `min_y` para v2.
- Segmentos, linha de visão e caminhabilidade: concentrar a conversão em helpers comuns do `World3DManifest`, para cada amostra interpolada usar a mesma convenção.

O exportador v2 deve permanecer fiel à cena Godot e mudar somente o identificador de convenção (e identidade ambiental aprovada). Isso deixa explícito que os números do arquivo são Godot-native. Transformar também no exportador faria o importador aplicar a mesma reflexão outra vez.

## 4. Headings e yaw

Backend: `bearing_from()` retorna graus via `atan2(dy,dx)`: 0° leste, +90° norte, ±180° oeste, −90° sul; crescimento anti-horário. `relative_bearing()` normaliza para [−180°,180°). Heading de estado é graus em [−180°,180°]. O Godot recebe yaw em radianos. O `FoxMovementController3D` olha pelo eixo local +Z e usa `atan2(direction.x,direction.z)`; o modelo frontal +Z e a correção anterior estão documentados em RAP-WORLD-007C.

Na v2, direção unitária Python `(cos θ, sin θ)` vira direção Godot `(cos θ, −sin θ)`. Para frente +Z, `yaw=atan2(cos θ,−sin θ)=θ+90°`, normalizado para o intervalo angular escolhido pelo controller. Assim não se nega simplesmente o heading. Tabela sob identidade de eixos e yaw zero voltado para +Z:

| Direção | Heading Python | Direção Godot (X,Z) | Yaw Godot |
|---|---:|---:|---:|
| Norte | +90° | (0, −1) | ±180° |
| Nordeste | +45° | (+0,707, −0,707) | +135° |
| Leste | 0° | (+1, 0) | +90° |
| Sudeste | −45° | (+0,707, +0,707) | +45° |
| Sul | −90° | (0, +1) | 0° |
| Sudoeste | −135° | (−0,707, +0,707) | −45° |
| Oeste | ±180° | (−1, 0) | −90° |
| Noroeste | +135° | (−0,707, −0,707) | −135° |

Essa tabela pressupõe `FoxMovementController3D`, root sem rotação extra e o eixo frontal +Z confirmado para o modelo; transform do nó pai, `SurfaceTilt` e qualquer offset do asset devem ser incluídos no teste integrado. `FoxController.gd` é caminho legado e usa outra fórmula; não inferir equivalência pelo nome.

## 5. Versões e identidade

- `schema_version` descreve formato/campos. Como esta proposta não exige novos campos, manter `schema_version=1` é compatível; subir schema apenas se a estrutura mudar.
- `coordinate_system` descreve interpretação dos valores. O parser deverá aceitar explicitamente `godot_xz_to_python_xy_v1` e `godot_xz_to_python_xy_v2`; rejeitar ausência ou valores desconhecidos como hoje rejeita v1 inválida. Nunca reinterpretar v1 como v2.
- V1 conserva exatamente a função antiga e as fixtures/replays correspondentes. V2 ativa conversão cardinal negativa em helpers do importador.
- O protocolo live tem `schema_version=1` próprio e payload genérico, mas nenhum `coordinate_system`. Não confundir a versão do envelope, do manifesto e da geometria.
- O adaptador futuro deve associar manifesto/`environment_id` a uma convenção esperada, validar que a sessão e a cena correspondem e falhar fechado em divergência. Não deduzir mapeamento por coordenadas ou por ID arbitrário.

**Environment ID:** recomendar novo `environment_id`, por exemplo `rap-world-001-geography-v2`, para a interpretação geográfica corrigida; manter `rap-world-001-geography-v1` nos manifestos e sessões v1. Embora a malha física não mude, o mesmo ponto norte/sul passa a ter outro valor Y. O banco usa environment ID para escopo de memória espacial, então reutilizar ID permitiria consultar estimativas antigas no referencial refletido. Não migrar os registros. A nova identidade deve significar “mesmo conteúdo físico, novo referencial de coordenadas”, documentada no manifesto e na configuração.

## 6. Cognição, memória, snapshots e histórico

Com normalização correta na fronteira, distâncias, bearing, campo de visão, movimento, waypoints, memória e planejamento de aproximação continuam usando o referencial Python canônico; não precisam inverter eixos em seus algoritmos internos. A memória espacial guarda posições observadas/estimadas x/y e filtra por environment ID, agente e sessão/continuidade; logo não é seguro reutilizar lugares espaciais antigos sob o ID v2 sem migração aprovada. Sessões, eventos episódicos e replays históricos devem continuar reproduzíveis segundo o seu mapeamento de origem.

O snapshot WebSocket leva XY Python, heading e `environment_id` dentro dos dados espaciais, mas não carrega o ID `coordinate_system`. A futura camada Godot precisa de configuração explícita que valide `environment_id → coordinate_system`, ou mudança de payload aprovada conjuntamente pela frente backend. A política segura é não aplicar pose quando a correspondência for desconhecida.

Há duas projeções distintas no checkout:

1. Live em `ReplayController.gd`/`WorldView.gd`: posição e raio percebido convertem Python Y em Godot Z negativo, coerente com a geografia física v2. O mapa 2D mantém Python XY e coloca Y norte no alto.
2. Replay offline E-003: `godot_replay_export.py::_position_record()` publica `godot_3d.z=python.y`, enquanto `ReplayController.gd` offline lê `godot_3d`. O teste existente usa apenas a origem, onde os sinais são indistinguíveis. Esse artefato é histórico e deve preservar leitura v1; uma futura exportação v2 precisa de mapeamento próprio e fixture assimétrica, sem reescrever replays antigos.

RAP-013 documenta v1 e demonstrações antigas; E-003/E-004/E-005/E-006 e suas bases não devem ser reinterpretados ou migrados por esta especificação. Especialmente, um `environment_id` de experimento existente não deve ser reutilizado para atribuir retroativamente v2.

## 7. Implementação futura por responsabilidade

**Backend Python** — após decisão e autorização:

- `brain/app/simulation/world3d.py`: enumeração literal v1/v2, funções de transformação, validação e amostragem de grade/região/obstáculo conforme convenção; manter v1 byte/comportamento compatível.
- `brain/app/simulation/world.py`: construir bounds Python convertidos para v2; spawn e objetos pelo conversor; nenhuma alteração aos contratos cognitivos XY.
- `brain/tests/` (novo arquivo de contrato 3D ou extensão da suíte de manifesto): fixtures v1 e v2, grid assimétrica, regressão de v1, spawn/obstáculo/região.

**Godot**:

- `godot/scripts/World3DAuthoring.gd` e `godot/tools/export_world3d_vulpes_manifest.gd`: preservar pontos nativos; exportar a etiqueta v2 e novo environment ID somente quando aprovados.
- `godot/tools/validate_world3d_vulpes_manifest.py` e testes Godot de exportação: validar resultados transformados e não só valores do centro.
- `godot/scripts/ReplayController.gd`/`WorldView.gd`: concentrar a conversão de snapshot/posição/heading no adaptador da cena integrada; manter o viewer antigo v1 por formato.
- `brain/app/experiments/godot_replay_export.py` e `brain/tests/test_godot_replay_export.py`: não reescrever output histórico; se surgir export novo, versionar seu mapping e testar dados assimétricos.

**Integração**:

- Configurar um mapa estrito entre `environment_id`, convenção e manifesto esperado.
- Validar bounds, origem, resolução, spawn e identidade antes de aceitar snapshot/pose; não misturar convenção se um lado estiver desconhecido.
- Aplicar posição e yaw somente na representação visual; backend mantém autoridade e não recebe confirmação de sucesso visual.
- Mudança do envelope WebSocket ou semântica de snapshot requer aprovação conjunta da frente cognitiva/backend. A transformação interna do manifesto, se suficiente, não exige protocolo novo.

## 8. Plano de testes recomendado

1. **Cardeais/diagonais e ida-volta:** testar Python `(0,+a),(+a,0),(0,−a),(−a,0)` e oito direções com `a≠0`; conferir que v2 produz Godot N em `z<0`, E em `x>0`, e `to_python(to_godot(p))=p`. V1 deve continuar identidade nos sinais.
2. **Origem, elevação e bounds assimétricos:** origem preservada e altitude invariável; fixture com X `[−10,30]` e Z `[−25,15]` deve produzir Python Y `[−15,25]`. O mundo atual, quadrado e simétrico, mascara erros de limites.
3. **Grade assimétrica pequena:** usar linhas/colunas com valores únicos e máscara distinta para provar que Python Y negativo consulta a linha Godot Z positivo, sem flip do exportador mais flip do importador.
4. **Grade real:** após conversão v2, comparar os 63.001 pontos contra o sampler Godot com ordem de linha correspondente; manter todas as alturas e bits, comparar por coordenada transformada, não por mesmo índice de linha.
5. **Referências não simétricas:** clareira, reserva da caverna `(-83,-78)`, lago `(78,88)`, rio em z distintos e seus pontos refletidos. Confirmar localização de água/bloqueio no lado Python correto e que o lado espelhado não herda a classificação por erro de duplo flip.
6. **Geometria lógica:** spawn/objeto funcional assimétrico, obstáculo circular, polígono em ambos windings, limites e segmento; testar `contains_walkable`, `height_at`, declive, degrau, linha de visão e segmento.
7. **Heading-yaw:** para oito headings, gerar vetor Godot e aplicar yaw; o vetor frontal mundo +Z rotacionado deve apontar para o vetor convertido. Confirmar unidades (grau/rad), fronteira ±180, interpolação curta por `lerp_angle` e offsets reais da hierarquia do asset.
8. **Compatibilidade:** validar v1 conhecido sem alteração nos outputs; v2 com schema estrutural 1; rejeitar identificador desconhecido; provar que os mesmos bytes v1 não mudam de significado após adicionar v2.
9. **Memória/sessão/replay:** usar IDs de ambiente diferentes e provar que consultas v2 não recuperam waypoints v1; manter eventos/replays antigos iguais; testar v2 snapshot com correspondência configurada e rejeição de ambiente desconhecido.
10. **Proteção contra dupla inversão:** round-trip de posição, grid e heading; teste com valores assimétricos não nulos em ambas as direções, que falha se exportador e importador inverterem simultaneamente.

## 9. Riscos e decisões conjuntas

- **Risco alto:** assumir que schema v1 basta sem validar cada método de terreno; pode alinhar spawn na origem e ainda deslocar rio, lago, obstáculos ou memória para o lado oposto.
- **Risco alto:** preservar o Environment ID; permite mistura silenciosa de coordenadas espaciais no SQLite.
- **Risco médio:** mudar só `python_position()`; bounds, altura/máscara, regiões, obstáculos e segmentos ainda teriam convenção antiga.
- **Risco médio:** mudar heading/yaw com negação simples; eixo frontal +Z, ângulo zero leste e yaw zero sul implicam offset de 90° sob v2.
- **Risco médio:** exportar grade já invertida e também converter query; cria inversão dupla. Estratégia recomendada mantém grade Godot-native e converte queries uma única vez.
- **Histórico:** replay E-003 usa mapeamento diferente do replay live; não corrigir silenciosamente artefatos/cenas antigos.
- **Protocolo:** snapshot atual não identifica a convenção. Aprovação conjunta é necessária se a solução alterar payload/envelope ou sua semântica pública.
- **Dados persistidos:** decisão de novo environment ID e eventual política futura para memória precisam de aprovação do responsável pelo projeto e da frente backend. Esta especificação recomenda isolamento e nenhuma migração.

## 10. Decisões pendentes e limite

Antes da implementação, aprovar: (a) v2 com `python.y=−godot.z`; (b) schema estrutural continua 1 salvo expansão de campos; (c) importador converte consultas e mantém grade nativa; (d) novo environment ID para separar memória; (e) heading→yaw `θ+90°` no controlador integrado +Z; (f) replay histórico E-003 mantém v1; (g) contrato live será configurado localmente por ambiente ou receberá metadado com revisão do backend.

Esta tarefa é auditoria/especificação: não alterou código de produção, schema, manifesto, terreno, vegetação, protocolo, replay, banco ou memória; não executou testes nem experimentos. A proposta precisa ser aprovada antes de qualquer implementação. RAP-WORLD-009B não foi iniciada.
