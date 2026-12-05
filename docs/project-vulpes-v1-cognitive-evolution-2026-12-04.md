# Project Vulpes V1.0 — evolução cognitiva (2026-12-04)

## Resultado

Melhorias de eficiência e observabilidade cognitiva foram implementadas sem executar o provider real. A existência real e seus bancos/ledgers não foram abertos para escrita, migrados ou executados com provider offline.

## Mudanças verificadas

- A reserva conservadora do provider passou de `bytes UTF-8 do prompt + 1024 + max_output_tokens` para `bytes UTF-8 do prompt + 64 + max_output_tokens`. O prompt ainda é medido em bytes como limite superior e a reserva mantém o teto integral da saída. A reserva de saída não reportada continua sem reembolso.
- Quando a resposta informa uso confiável, o ledger reconcilia tokens reservados e reportados atomicamente. Excesso ou atingimento do limite encerra a operação e bloqueia a resposta antes de qualquer ação. Resposta/transportes sem uso confiável não liberam a reserva. O teste simulado de 120 tokens contra teto 100 confirma bloqueio e não reativação da mesma operação.
- Conteúdo final inválido é registrado apenas como trecho sanitizado e limitado a 256 caracteres: remove campos de raciocínio privado, credenciais e valores da chave configurada. `reasoning_content` não é persistido.
- O contexto não duplica episódios de deslocamento operacional em `recent_experiences` e resumos; mantém registros no SQLite e conserva resumos de hipóteses e descobertas pertinentes. Resultados de aproximação recentes mantêm apenas a posição final necessária à continuidade.
- Contrato de decisão distingue objetivo, intenção declarada, justificativa, plano, ação solicitada e resultado do backend. Intenção é opcional e não é fabricada pelo provider offline. Planos têm teto existente de oito etapas e cada etapa é revalidada pela percepção e admissões autoritativas. A interrupção por objetivo crítico, descoberta e indisponibilidade permanece ativa.
- A política offline usa objetivos compreensíveis em português e identifica que sua justificativa é determinística. Isso não é evidência de cognição real.
- A mudança de personalidade por persistência agora exige conclusão de plano limitado com múltiplas ações; ações elementares repetidas não são tratadas como evidências independentes. A consolidação existente continua exigindo evidências concordantes.
- Corrigido defeito fisiológico: o runtime persistente só aplicava transições biológicas no contrato 2, embora a existência configurada usasse physiology V3. Agora V2 e V3 passam pela transição autoritativa; teste confirma redução de energia durante movimento, evento biológico e checkpoint/retomada consistentes.
- Decisões e eventos novos carregam `simulation_time` autoritativo quando existente. Histórico sem tempo continua sem horário inventado.
- O Cognitive Observatory nativo prioriza o objetivo backend e separa intenção do modelo, justificativa declarada, decisão offline, ação solicitada e resultado confirmado.

## Métricas

- Reserva fixa por chamada: overhead reduzido em **960 tokens** (1024 → 64); a quantidade efetivamente cobrada continua dependente do usage reportado pelo provider.
- Plano de integração: **2 ações autorizadas com 1 chamada mock**, inclusive retomando o runtime entre etapas; redução demonstrada de 2 para 1 chamadas nesse caso específico. A validação é de infraestrutura e não mede qualidade de decisão real.
- Contexto: teste mantém 30 episódios operacionais no banco, exclui seu texto repetitivo do contexto enviado e mantém as chaves de motivação/objetivo; achados e hipóteses continuam representáveis.
- Personalidade: teste confirma nenhuma alteração por sequências de aproximações; dois planos multi-ação concluídos com evidência concordante continuam necessários para alteração conforme política atual.
- Fisiologia V3: teste confirma custo de movimento não nulo e persistência do resultado após retomada.

## Testes e revisão

- Testes direcionados finais: **145 passed** (ledger/provider, runtime persistente, comportamento, cognição, diagnósticos NIM e SQLite).
- Suíte integral após as correções de compatibilidade: **507 passed, 2.603 warnings**. A falha histórica E-003 revelou que o contexto havia omitido a posição resultante de `approach` e os resumos de descobertas. Ambos foram restaurados de modo compacto; episódios repetitivos continuam fora do contexto.
- `compileall`, `pip check`, Godot 4.4 headless e `git diff --check` passaram. Git emitiu apenas avisos existentes de normalização LF/CRLF.
- Revisão independente focada aprovou a correção de teto do ledger: 98 testes direcionados do revisor passaram e o excesso reportado fecha a operação antes da ação. Ressalva: revisão estática focada não cobre UI gráfica ou fisiologia V3.
- Não foi executada demonstração gráfica nesta tarefa nem campanha prolongada. Sem novas chamadas NVIDIA.

## Migração V2 → V3 da existência real

A origem histórica não foi modificada. O utilitário `brain/app/memory/physiology_migration.py` migra somente uma cópia para um destino novo e falha se destino existir. Para fazer uma validação ou futura migração autorizada, primeiro feche processos que estejam usando a origem e use caminho de destino distinto. A execução não é necessária para as melhorias acima; migração do banco original continua pendente de autorização expressa.

Exemplo para **cópia descartável**, executado na raiz do repositório em PowerShell:

```powershell
$source = (Resolve-Path '.\artifacts\project-vulpes\real-first-existence-proposed-20261202.sqlite3').Path
$destination = Join-Path (Resolve-Path '.\artifacts\project-vulpes').Path 'real-first-existence-physiology-v3-copy.sqlite3'
Push-Location '.\brain'
try {
    $env:PYTHONPATH = (Get-Location).Path
    rtk proxy .\.venv\Scripts\python.exe -m app.memory.physiology_migration `
        --source $source `
        --destination $destination `
        --session '2f288330db254ae1aef7b54b2a6e9e20'
}
finally {
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    Pop-Location
}
```

O comando acima é copy-only, mas **não foi executado nesta tarefa**. Ele atualiza checkpoint, relógio e referências espaciais da sessão na cópia; não apaga operações/ledger. Antes de migrar a origem real, revisar o resultado da cópia e obter autorização específica. A migração não autoriza provider real. A nova operação real ainda exige autorização TTY individual.

## Orçamento proposto para futura operação

Como piloto supervisionado após validar a cópia migrada: 6 chamadas, 80.000 tokens totais, 768 tokens máximos de saída por chamada (valor atual), 600 segundos reais, 3.600 segundos simulados e 8 ações, com concorrência 1 e sem retry. É uma proposta de escopo limitado, não uma autorização; o ledger e o runtime continuam aplicando os limites. A reserva de prompt observada historicamente foi maior que o usage efetivo, por isso o orçamento é deliberadamente restrito e poderá encerrar antes de seis chamadas se o teto de tokens for alcançado. Não usar a operação encerrada para retomar.

## Limitações e estado

- Não houve comparação com NVIDIA real e nenhuma inferência real foi autorizada.
- Não se afirma economia de tokens faturados; a métrica confirmada é apenas a reserva interna reduzida e reconciliação com usage confiável.
- Persistem ressalvas da V1.0: sem campanha longa nova, sem inspeção gráfica nesta tarefa e sem migração da existência real.
- A revisão independente foi limitada à segurança da reconciliação do ledger.

Estado geral V1.0 segue parcial. A conclusão depende da suíte integral final, validação operacional/gráfica prolongada e demais itens pendentes do checklist.
