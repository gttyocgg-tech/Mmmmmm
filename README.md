# Kit de Instalação · Vila dos Canais no OpenBot

Estrutura completa da fazenda de canais dark rodando localmente no OpenBot + painel interativo **Vila ao Vivo** em pixel art para acompanhar pelo computador ou celular.

## Regra de ouro da arquitetura
- **IA cria e revisa:** Pauteiro, Roteirista, Designer, Montador, Carregador e Fiscal cuidam de criação e qualidade.
- **Script executa o mecânico:** `esteira/esteira.py` controla estado, voz clonada, conferência automática com Whisper, decupagem, render na GPU, prévias leves e pasta de entrega (`07-correio`).
- **1 JSON manda no estado:** cada vídeo tem um arquivo próprio em `esteira/videos/<key>.json` com trava de concorrência. A tabela do OpenBot (`videos_esteira`) é apenas cópia sincronizada via `SYNC`.

## Início rápido (3 comandos)

Depois de extrair `kit-vila-canais.zip` (por exemplo em `%USERPROFILE%\VilaCanais`):

```powershell
cd "$env:USERPROFILE\VilaCanais\kit-vila-canais"
python instalar.py
python esteira\vila_servidor.py
```

Abra no navegador:
- **Com dados de exemplo criados pelo instalador:** `http://127.0.0.1:8766`
- **Modo demonstração animado (4 casas ativas):** `http://127.0.0.1:8766/?demo=1`

## O que vem no kit

| Pasta / Arquivo | Para que serve |
| --- | --- |
| `instalar.py` | Verifica dependências, gera `config.json`, cria pastas dos canais e exemplos iniciais |
| `config.exemplo.json` | Modelo de configuração de canais, portas, voz e pasta do Remotion |
| `esteira/esteira.py` | Script central mecânico (`novo`, `set`, `voz`, `render`, `checar`, `marcar`, `painel`, `sync`, `vez`, `libera`) |
| `esteira/vila_estado.py` | Motor de telemetria ao vivo (lê esteira, fila, GPU e atividades dos agentes sem gastar tokens de IA) |
| `esteira/vila_servidor.py` | Servidor HTTP + SSE + streaming de áudio/vídeo (`Range 206`) na porta `8766` |
| `esteira/vila_ui.html` | Interface responsiva em pixel art (Desktop em 2 colunas + Mobile/PWA estilo app) |
| `esteira/vila_ordens.py` | Fila de ordens enviadas pelo site da Vila para o Vigia entregar ao Diretor |
| `esteira/vila_ao_vivo.py` | Resumo em texto para cartão no Dashboard do OpenBot |
| `esteira/ferramentas/` | Scripts de voz (`narrar_omnivoice.py`), Whisper (`whisper_melhor.py`) e referências (`puxar_referencia.py`) |
| `pixel/` | 13 sprites pixel art dos agentes + ícones PWA (`180x180`, `192x192`, `512x512`, `favicon.ico`) |
| `prompts/` | Prompts prontos dos 13 agentes + 4 rotinas agendadas para colar no OpenBot |
| `manuais/` | Manuais por etapa (`01` a `10`) e ficha-modelo de canal |
| `banco/schema.sql` | Criação das 7 tabelas SQLite no banco compartilhado do OpenBot |
| `exemplos/dados_exemplo.py` | Gera e remove vídeos fictícios de demonstração com segurança |

## Próxima leitura
- Guia passo a passo completo: [`INSTALACAO.md`](INSTALACAO.md)
- Criar os 13 agentes no OpenBot: [`prompts/00-COMO-CRIAR-A-EQUIPE.md`](prompts/00-COMO-CRIAR-A-EQUIPE.md)
