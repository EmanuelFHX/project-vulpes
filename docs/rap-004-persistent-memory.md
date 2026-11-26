# RAP-004 — Memória persistente

## Uso e continuidade

`SQLiteMemoryStore.open()` cria/migra o banco e inicia uma sessão. O agente padrão tem
ID estável `fox-01`; cada abertura gera uma sessão nova, mantendo as consultas de memória
no escopo do agente entre sessões. O caminho padrão é `data/raposa-memory.sqlite3`,
ignorado pelo Git. Pode ser alterado por `MEMORY_DB_PATH`.

```python
store = await SQLiteMemoryStore.open()
try:
    simulation = PersistentSimulation(create_experimental_clearing(), store)
    result = await simulation.execute({"kind": "observe"})
    experiences = await store.recent_experiences(limit=20)
finally:
    await store.close()
```

`PersistentSimulation` grava somente resultados bem-sucedidos. Um erro de commit não
repete a ação física: `MemoryCommitError.action_result` mantém o resultado para uma nova
tentativa idempotente de persistência. Resultados rejeitados não escrevem memória.

## Esquema e migrações

O esquema é versionado por `PRAGMA user_version` e auditado em `schema_migrations`.
A versão atual é 4. As migrações iniciais criam:

- `agents`: identidade persistente por `agent_id`.
- `simulation_sessions`: sessões relacionadas a agentes e timestamps de início/fim.
- `action_events`: eventos bem-sucedidos, identificados por `(session_id,event_id)`.
- `discoveries`: propriedade revelada, referência ao objeto e evento de inspeção de origem.
- `memories`: episódios, fatos semânticos, estimativas espaciais e hipóteses.
- `beliefs`: confiança e status separado para hipóteses.
- `known_locations`: última estimativa espacial por agente e referência.

A migração 2 adiciona `cognitive_cycles` (decisões, ações e resultados auditáveis) e
`cognitive_goals` (objetivo curto atual por agente), utilizados pelo orquestrador RAP-005.
Migração 3 relaciona `action_events.cycle_id` ao registro durável do ciclo, para auditoria
transacional RAP-006. Migração 4 adiciona orçamento persistente e tentativas por experimento
e a referência `cognitive_cycles.experiment_id`.

Chaves estrangeiras são ativadas. Escritas de eventos, descobertas, memórias e locais
conhecidos ocorrem numa transação `BEGIN IMMEDIATE`; falhas revertem o conjunto inteiro.
Eventos repetidos com o mesmo ID na mesma sessão são ignorados sem duplicar dependências.

## Tipos e evidências

- **Episódica:** uma memória breve para cada evento de ação bem-sucedido.
- **Semântica:** criada apenas para uma `Discovery` presente no estado perceptível e
  ligada ao evento de inspeção que a originou. Essas descobertas ambientais são fatos
  confirmados; não vêm de inferência do LLM.
- **Espacial:** deriva posição estimada da pose da raposa, distância e direção relativa
  perceptíveis. O registro contém incerteza e referência de evidência; nunca copia a
  posição real do objeto interno.
- **Hipótese:** criada por `add_hypothesis()` com confiança e status `pending`, em `beliefs`
  e `memories`. A consulta de conhecimento confirmado seleciona somente memórias semânticas
  confirmadas; hipóteses não entram nela nem são confirmadas automaticamente.

O adaptador aceita resultados Pydantic da RAP-003, não snapshots `RealWorldObject`.
Payloads de evento são filtrados por tipo e campos permitidos. O estado perceptível completo
não é serializado no banco; fatos e localizações são extraídos explicitamente.

## Consultas

`recent_experiences`, `discoveries_for_object`, `confirmed_knowledge`,
`pending_hypotheses` e `known_locations` aceitam limite. Valores devem ser positivos e
são limitados a 500 registros por consulta. Consultas sempre filtram pelo `agent_id` do
store. Valores SQL são parametrizados.

## Falhas e limites

Falhas de leitura/escrita viram `MemoryStoreError` com logs sem conteúdo de memória ou
segredos. Corrupção e versões futuras são reportadas sem remover ou recriar o arquivo.
Uma nova sessão recupera memórias do agente; ela **não** restaura posição, tick, objetos ou
estado físico da clareira. O mundo experimental começa de novo quando recriado.

As hipóteses ficam pendentes nesta entrega; não há resolução automática nem embeddings,
busca vetorial, expiração ou compactação de memórias.
