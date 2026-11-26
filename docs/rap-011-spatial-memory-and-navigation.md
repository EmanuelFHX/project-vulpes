# RAP-011 — Memória espacial e navegação

## Estado

Implementação local validada com bancos descartáveis e providers offline. Nenhuma inferência real foi iniciada.

## Arquitetura espacial

O `SimulationWorld` continua sendo a única autoridade sobre posições, disponibilidade, alcance e movimento. A percepção contém apenas objetos dentro do campo de visão. A memória espacial é atualizada somente com a posição da raposa e objetos presentes nessa percepção; não consulta o snapshot interno do mundo para preencher lacunas.

As coordenadas são 2D em metros, com os eixos e limites usados pelo mundo existente. Cada cenário tem identidade estável (`clearing-v1` e `biological-clearing-v1`); cenários customizados podem fornecer seu próprio `environment_id`. Conhecimentos são isolados por identidade do agente e ambiente. Continuidade entre sessões depende da configuração explícita de `learning_continuity_id` e não mistura ambientes.

## Representação e atualização

SQLite v11 introduziu `spatial_places` e `spatial_observations`. A RAP-011 usa a trilha append-only e, na v12, a nova projeção `spatial_places_scoped`, cuja chave inclui agente, ambiente, sessão e objeto. Assim uma sessão independente não herda mapa antigo; sessões explicitamente vinculadas ao mesmo `learning_continuity_id` podem recuperar as observações dos membros desse vínculo. As sessões guardam esse identificador em seus metadados, e a configuração não pode ser alterada ao reabrir uma sessão existente. A chave idempotente evita duplicar a mesma observação ao repetir a gravação de um ciclo.

Uma observação posterior na mesma sessão atualiza a projeção e preserva a proveniência. Tick atual menos último tick observado acima de `COGNITION_SPATIAL_STALE_AFTER_TICKS` (padrão 20) marca o registro como antigo. Tick regressivo ao recuperar continuidade entre sessões também o marca antigo. A disponibilidade antiga permanece rotulada como última disponibilidade observada e não é apresentada como disponibilidade atual. Ausência de uma observação nova nunca é interpretada como remoção.

Migrações v10→v11 e v11→v12 são aditivas e transacionais. A v12 mantém as tabelas v11 como registros históricos e adiciona a projeção com escopo de sessão; não infere continuidade dos registros v11 antigos. Bancos persistentes não foram abertos para escrita nem migrados nesta tarefa. Registros legados de localização sem identidade de ambiente não são convertidos automaticamente para evitar atribuir coordenadas ao mundo errado.

## Contexto parcial e navegação

O contexto cognitivo separa `visible_objects`/percepção atual de `remembered_places_outside_current_perception`. Recupera no máximo `COGNITION_SPATIAL_MEMORY_LIMIT` locais (padrão 5), deduplicando por objeto e retendo a observação mais recente entre sessões vinculadas, e priorizando motivação, atualidade e distância aproximada na própria consulta SQLite, antes do limite. Isso mantém fontes relevantes recuperáveis mesmo quando existem mais de 200 outros locais. Métricas locais registram candidatos únicos, seleção, omissões e caracteres do bloco espacial. O JSON é serializado inteiro e o ajuste de contexto não corta bytes nem produz JSON inválido.

`approach` aceita o identificador e a posição lembrada encaminhada pelo contexto. O mundo valida que o destino corresponde à memória fornecida e move a raposa por no máximo `navigation_step_m` (até 3 m, limitado também ao alcance sensorial configurado), a cada ação. Coordenadas inventadas ou destinos lembrados não fornecidos são rejeitados. O movimento continua submetido a limites, colisões e custo energético existentes. Depois de se deslocar, o mundo atualiza a percepção. O backend não persegue a posição real de um objeto fora da visão.

Para exploração, o mundo oferece um conjunto finito de waypoints curtos, sem revelar o que existe neles. A cognição decide se usa uma dessas opções; não há planner, teletransporte nem movimento autônomo contínuo.

## Aprendizado, motivação e eventos

Memória espacial é distinta de conhecimento semântico e procedural da RAP-010. O consolidador de aprendizado continua único. Posições lembradas não provam disponibilidade atual nem ensinam localização de recursos ocultos. A hidratação pode priorizar fontes de água conhecidas, mas objetivo e ação continuam sujeitos à seleção cognitiva e às validações do mundo.

Eventos `spatial.observed` e `spatial.updated` refletem mudanças confirmadas. Snapshot inclui ambiente, posição atual, visitas e locais lembrados. Reconnect apenas recupera o snapshot; não grava observações nem repete ações. O replay/vizualizador apresenta uma camada separada do conhecimento parcial da raposa, trilha, objetos conhecidos e atualidade, preservando payloads históricos sem `spatial`.

## Demonstrações mock

Os testes determinísticos cobrem: (A) observação e registro de fonte; (B) desaparecimento da percepção sem perda da lembrança dentro da sessão; (C) seleção contextual e navegação em passos validados; (D) mudança oculta de disponibilidade que só é incorporada após nova percepção; (E) aquisição apenas de conteúdo percebido durante exploração; (F) continuidade explícita por agente/ambiente com isolamento cruzado; e (G) seleção limitada com dados espaciais sintéticos, incluindo candidato motivacional além dos primeiros 200. Os casos também validam idempotência, eventos, migração, snapshot e reconexão. Não são evidência de autonomia emergente.

## Visualização e RAP-010

O modo ao vivo possui controles para as camadas de mapa completo do operador e mapa conhecido pela raposa. A camada da raposa desenha visitas e locais lembrados a partir dos payloads backend. O painel de aprendizado mostra experiências recentes, conhecimentos adquiridos/recuperados e métricas de contexto. Esses controles ficam ocultos no replay E-003, cujo registro histórico não contém esses payloads. A visualização é somente leitura.

Validação em 2026-11-26: Godot 4.4 executou em modo headless (`--headless --path . --quit-after 5`) sem erros. Na janela gráfica, um backend temporário ligado somente a `127.0.0.1` criou uma sessão mock descartável. O snapshot inicial apareceu em sequência 0. A demonstração mock terminou com três ciclos; o viewer exibiu `operation.completed`, cinco locais lembrados, quatro posições visitadas e eventos de aprendizado. O painel apresentou o conhecimento semântico “drinking water reduces thirst” e o procedural sobre aproximar-se de água visível fora de alcance para possibilitar consumo posterior. Não houve inferência externa. Os testes automatizados cobrem reconexão e restauração sem repetição; esta validação gráfica confirmou snapshot e atualização ao vivo, mas não observou uma reconexão gráfica completa.

A revisão independente encontrou e a correção final isolou linhas de aprendizado entre sessões, inclusive ao conectar uma nova sessão ou receber snapshot inativo. O revisor também confirmou que os controles de mapa/aprendizado não aparecem no replay E-003 sem dados correspondentes.

## Decisões e limitações

- A projeção guarda a posição observada/estimada; ela não segue objetos móveis sem nova percepção.
- Uma memória espacial antiga ainda pode ser usada como waypoint, identificada como antiga e seguida de reobservação local; não autoriza interação com o recurso.
- Distâncias e posição de objetos percebidos derivam dos sensores atuais e podem refletir erro de medição do sensor.
- Mapas esparsos e waypoints substituem grade ou roteamento avançado; não há A*.
- Registros espaciais v11 sem continuidade comprovável não são herdados automaticamente por sessão nova.
- A compactação do contexto pode retirar eventos metabólicos redundantes, preservando percepção fisiológica atual, resultado recente e conhecimento relevante; os limites efetivos são relatados por ciclo.
- Nenhuma chamada real à NVIDIA ou consumo de créditos foi realizado, e os bancos/relatórios históricos permaneceram sem alteração.

## Validação

Usar o ambiente existente, sem instalar dependências:

```powershell
cd E:\Diversos\Projetos\Raposa-Simulação\brain
.\.venv\Scripts\python.exe -X utf8 -m pytest
.\.venv\Scripts\python.exe -X utf8 -m compileall -q app tests
.\.venv\Scripts\python.exe -X utf8 -m pip check
```

Os testes de integração usam a proteção de rede externa do projeto e precisam de loopback local temporário para o event loop/WebSocket. Os cenários usam providers offline e SQLite em diretórios temporários.
