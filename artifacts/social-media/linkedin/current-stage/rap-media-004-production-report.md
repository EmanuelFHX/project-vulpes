# RAP-MEDIA-004 — Relatório de produção

## Resultado

**APTO COM RESSALVAS.** O MP4 foi produzido a partir da gravação real, validado por probe e decodificação integral, e as afirmações da montagem foram conferidas contra os relatórios RAP-MEDIA-003. A aprovação humana final para publicação continua pendente.

## Origem e integridade

- Fonte audiovisual exclusiva: `rap-media-002-real-cognition-20261207.avi`.
- SHA-256 da fonte antes e depois da produção: `cc37dfc0fbf9cce3c6556c98fc9d121289905ea428849280110df7aaa519da5b` (inalterado).
- A decodificação integral do AVI com FFmpeg e `-xerror` terminou com código 0. O validador RAP-MEDIA-001 também encontrou 8.890/8.890 frames MJPEG válidos.
- O AVI mantém a ressalva RAP-MEDIA-003: o tamanho RIFF declarado termina 70 bytes antes do EOF. Para edição, foi criado `rap-media-004-source-remux.mkv` por remultiplexação (`-c copy`), sem recodificar os streams.
- AVI e MKV produziram 8.890 hashes de frames decodificados idênticos, na mesma ordem. O MKV tem SHA-256 `4d2f0a79ba000b4cfb4214865359cd444d34c4b88b0bf2e1862fc5544be74d48`.
- O stream de áudio original foi medido em −91 dB e foi omitido do MP4; não foi adicionada trilha sonora nem narração.

## Ferramentas

Foi usado o FFmpeg já instalado junto ao Stremio: versão `4.4.1-Jellyfin`, com `libx264`, `drawtext` e filtros necessários. O FFprobe correspondente identificou os streams. Não houve download, instalação de dependências, uso de OBS ou publicação externa. A fonte, o banco experimental e a arquitetura do projeto não foram alterados.

## Montagem

O corte final tem 71 segundos e mantém a ordem cronológica dos acontecimentos. Usa trechos da gravação em 00:29–01:03, 01:15–01:24, 02:00–02:09, 03:00–03:09 e 03:51–03:55. Os saltos entre os trechos do repouso são cortes editoriais, e as legendas informam que intervalos foram omitidos.

Foram aplicados títulos, legendas em português, cartões factuais e transições discretas. Todo o fundo visual, inclusive a thumbnail, vem de frames da gravação. Não foram criados comportamentos, animações, valores fisiológicos ou eventos. As legendas dizem explicitamente que a resposta incompatível foi rejeitada e que não houve investigação. O repouso é descrito como atividade autoritativa; a raposa permanece visualmente em pé.

As métricas mostradas correspondem à operação: quatro chamadas reais, três decisões aceitas, uma rejeitada, seis aproximações concluídas ao longo de 18 m, 15 registros de memória e 30 min virtuais. O término foi pelo teto de tempo simulado; energia final 66,493 não alcançou a meta 80. Esses dados não significam 15 conhecimentos consolidados ou descobertas.

## Validação do resultado

`ffprobe` reportou MP4/H.264 High, 1920×1080, 30/1 FPS, `yuv420p`, 2.130 frames e 71,000 s. O arquivo tem 31.149.927 bytes. A decodificação integral com `-xerror` terminou com código 0 e sem erros. A thumbnail PNG mede 1920×1080. As legendas foram queimadas no vídeo e também estão disponíveis em SRT separado; os 10 blocos SRT e as 10 linhas da timeline correspondem ao corte final.

SHA-256 dos entregáveis principais: MP4 `267ed8ffb3729989a4b92df4a8b315d480daf53eec40213ab31808c1be6f79a7`; thumbnail `f7795554768c18cf93a8cdb6737ba10877b0e0d16afd9dc69e5ed1bc32ec510d`; SRT `84a9bd85aec44016624123cf54e97832d9af5fadb56ef2c7254831aa22691bbf`.

Frames da abertura, percepção/rejeição, repouso, resultados e encerramento foram inspecionados em resolução integral. O título e as legendas são legíveis e não cobrem o painel cognitivo. O enquadramento herdado deixa a raposa relativamente pequena e o painel do Observatório ocupa a direita; isso limita a força cinematográfica, mas foi preservado para manter evidência contextual real. O MP4 foi decodificado integralmente pelo FFmpeg, mas não foi aberto em um player externo nem em um editor de publicação.

## Entregáveis

- `project-vulpes-linkedin-final.mp4` — montagem final H.264, 71 s, sem áudio.
- `project-vulpes-linkedin-thumbnail.png` — thumbnail 1920×1080, baseada em frame real.
- `project-vulpes-linkedin-subtitles.srt` — legendas em português, 10 blocos.
- `rap-media-004-editing-timeline.csv` — timecodes de saída, trechos de origem e notas de evidência.
- `rap-media-004-source-remux.mkv` — intermediário sem recodificação, com frames idênticos à fonte.
- `rap-media-004-render.py` — script local reprodutível da edição; não altera fonte ou banco.
- `rap-media-004-review-contact-sheet.png` e `rap-media-004-detail-frames/` — amostras usadas na revisão visual.

O vídeo mostra uma execução real supervisionada com NVIDIA NIM, não uma política offline. Nenhuma nova simulação ou chamada NVIDIA foi realizada para esta produção. A publicação aguarda aprovação humana final.
