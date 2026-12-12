# Manual: Render, master e prévias

**Execução padrão:** feita automaticamente pelo script `esteira.py render <video_key>`.
O script valida TypeScript, configura preferência pela GPU dedicada NVIDIA no Windows (quando disponível), renderiza o Remotion em `--gl=angle`, aplica masterização automática entre `-14` e `-13 LUFS` (pico < `-1 dBTP`), gera folha de quadros `8x5`, prévia leve iPhone (`<= 9 MB`), prévia celular (`<= 30 MB`) e transcrição final com Whisper.

## Regras
- Para refazer um vídeo reprovado: use `esteira.py render <key> --refazer` (o script guarda a versão anterior e o motivo por até 14 dias em `versao-anterior/`).
- Nunca rode dois renders no mesmo vídeo ao mesmo tempo; a trava de GPU já coordena vídeos paralelos.

## Pronto quando (medido)
- `esteira.py render <key>` termina com `RESULTADO ok`.
