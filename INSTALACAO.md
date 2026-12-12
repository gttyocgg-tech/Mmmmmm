# Guia de Instalação Passo a Passo · Vila dos Canais

Siga estes passos em ordem para montar a sua Vila de Canais no OpenBot e abrir a Vila ao Vivo no computador e no celular.

---

## Pré-requisitos

### Obrigatórios para começar (esteira + Vila ao Vivo)
- **OpenBot** instalado no computador.
- **Python 3.10 ou superior** (no Windows, `python` ou `py -3.12` no terminal).

### Opcionais (necessários apenas quando ativar voz local, render em vídeo e acesso remoto)
- **FFmpeg + FFprobe** no PATH (para decupagem, normalização LUFS e prévias leves).
- **Node.js + projeto Remotion** (para montar cenas programadas em React/TypeScript e rodar `esteira.py render`).
- **VoiceStudio (OmniVoice)** + **GPU NVIDIA** (para geração de voz clonada local e aceleração).
- **Tailscale** (para abrir a Vila como aplicativo privado no celular sem abrir portas no roteador).

---

## Passo 1 · Instalar o OpenBot e extrair o kit

1. Baixe e instale o **OpenBot** e entre na sua conta ou provedor de modelos preferido.
2. Baixe o arquivo `kit-vila-canais.zip` e extraia em uma pasta simples (exemplo no Windows: `%USERPROFILE%\VilaCanais`):

```powershell
mkdir "$env:USERPROFILE\VilaCanais" -Force
Expand-Archive -Path "$env:USERPROFILE\Downloads\kit-vila-canais.zip" -DestinationPath "$env:USERPROFILE\VilaCanais" -Force
cd "$env:USERPROFILE\VilaCanais\kit-vila-canais"
```

*(No macOS/Linux, use `mkdir -p ~/VilaCanais && unzip ~/Downloads/kit-vila-canais.zip -d ~/VilaCanais && cd ~/VilaCanais/kit-vila-canais`.)*

---

## Passo 2 · Rodar o instalador automático

Execute o instalador na raiz do kit:

```powershell
python instalar.py
```

O que esse comando faz automaticamente:
1. Confere sua versão do Python e mostra quais ferramentas opcionais (`ffmpeg`, `node`, `yt-dlp`, `nvidia-smi`, `tailscale`, `VoiceStudio`) já estão instaladas.
2. Cria o arquivo `config.json` a partir de `config.exemplo.json`.
3. Cria as pastas dos 4 canais de exemplo com todas as subpastas (`01-roteiros` até `07-correio`).
4. Cria 4 vídeos fictícios de demonstração para você testar todas as telas da Vila imediatamente.

---

## Passo 3 · Abrir a Vila ao Vivo no navegador

Suba o servidor local da Vila:

```powershell
python esteira\vila_servidor.py
```

Você verá a mensagem:
```text
Vila ao vivo: http://127.0.0.1:8766
```

Abra **`http://127.0.0.1:8766`** no navegador.
- Para ver todas as 4 casas animadas com atividade simultânea logo no primeiro teste, abra **`http://127.0.0.1:8766/?demo=1`** (ou rode `python esteira\vila_servidor.py --demo`).
- Na aba **Pendências / Aprovar**, clique no vídeo de exemplo para testar a leitura de roteiro, o boletim do Fiscal, as miniaturas e os botões de aprovação e controle de portões.

---

## Passo 4 · Criar a equipe de 13 agentes no OpenBot

Com o site funcionando, configure a equipe seguindo o guia [`prompts/00-COMO-CRIAR-A-EQUIPE.md`](prompts/00-COMO-CRIAR-A-EQUIPE.md):

1. No OpenBot, crie uma seção na barra lateral chamada **`Vila dos Canais`**.
2. Crie cada um dos **13 agentes** usando os arquivos `prompts/01-diretor.md` até `prompts/13-construtor.md` (cole Nome, Título, Descrição e Instruções substituindo `<PASTA_DA_VILA>` pelo caminho real da sua pasta, ex.: `%USERPROFILE%\VilaCanais\kit-vila-canais`).
3. Nas configurações de pastas de cada agente, adicione acesso à pasta `<PASTA_DA_VILA>`.
4. **Crie as tabelas no banco compartilhado:** abra o chat do **Diretor** e peça:
   > Leia `<PASTA_DA_VILA>\banco\schema.sql` e execute todas as instruções com `openbot.execute_data`.
5. **Crie as 4 rotinas agendadas** usando os textos prontos de `prompts/rotinas/`:
   - No **Vigia**: `01-vigia-15min.md` (intervalo de 15 minutos, usando modelo barato/rápido).
   - No **Diretor**: `02-abrir-videos-fila.md` (pausada, acionada pelo Vigia ou pelo fim de cada vídeo), `03-treinador-noturno.md` (diária 23:30) e `04-temas-do-dia.md` (diária 09:00, opcional).

---

## Passo 5 · Configurar seus canais reais e limpar os exemplos

1. Quando quiser limpar os 4 vídeos fictícios de demonstração (sem apagar nenhum trabalho real):

```powershell
python instalar.py --limpar-exemplos
```

2. Abra o arquivo `config.json` e personalize a lista `canais` com os seus canais (id, nome, nome da casa, cor em hex, nome da pasta e se o canal gera Short automático para cada longo publicado).
3. Rode `python instalar.py --sem-exemplos` novamente para criar as pastas dos seus novos canais.
4. Para registrar um vídeo manualmente pela linha de comando (ou deixe o Diretor fazer isso via rotina):

```powershell
python esteira\esteira.py novo canal_tech-2026-01-meu-video --canal canal_tech --pasta NN-meu-video
python esteira\esteira.py checar canal_tech-2026-01-meu-video
python esteira\esteira.py painel
```

---

## Passo 6 · (Opcional) Ativar voz local, Whisper e Remotion

1. Para rodar `esteira.py voz <key>` localmente:
   - Instale o **VoiceStudio** com o motor **OmniVoice** e o **FFmpeg** no PATH.
   - Instale as bibliotecas Python de áudio/transcrição:
     ```powershell
     python -m pip install -r requirements-midia.txt
     ```
   - Descubra o ID da sua voz clonada no VoiceStudio (`voicestudio.exe voices`) e preencha `"voice_id"` dentro de `"voz"` no arquivo `config.json`.
2. Para rodar `esteira.py render <key>`:
   - Crie ou aponte um projeto **Remotion** em `"pasta_remotion"` no `config.json` (por padrão `./remotion`), contendo `package.json`, `tsconfig.json` e `src/Root.tsx`.

---

## Passo 7 · (Opcional) Abrir a Vila como app no iPhone com Tailscale

1. Instale e faça login no **Tailscale** no computador e no iPhone com a mesma conta.
2. No computador, com `vila_servidor.py` rodando na porta `8766`, publique um endereço HTTPS privado apenas para os seus dispositivos:

```powershell
tailscale serve --bg 8766
```

3. O Tailscale vai exibir uma URL privada do tipo `https://seu-pc.tailXXXX.ts.net/`.
4. No Safari do iPhone, abra essa URL, toque no botão **Compartilhar** e escolha **Adicionar à Tela de Início** — a Vila já vem com ícone em pixel art e modo tela cheia (`manifest.webmanifest`).

---

## Se alguma etapa travar (Diagnóstico rápido)

| Sintoma | Onde olhar e como resolver |
| --- | --- |
| **`python` não é reconhecido no terminal** | No Windows, tente `py -3.12 instalar.py` ou reinstale o Python marcando *"Add Python to PATH"*. |
| **Porta `8766` já está em uso** | Rode em outra porta (`python esteira\vila_servidor.py --porta 8770`) ou mude `"porta_servidor"` no `config.json`. |
| **Site abre vazio ou com agentes sempre "Livre"** | Verifique se `pasta_openbot_agents` no `config.json` aponta para a pasta onde ficam `agent-*`, ou preencha os UUIDs reais em `agentes_ids`. Rode `python esteira\vila_estado.py` para ver o diagnóstico no terminal. |
| **`esteira.py voz` diz que falta `VoiceStudio` ou `voice_id`** | Confira se o VoiceStudio está instalado e aberto, e troque `"SEU_ID_DE_VOZ_NO_VOICESTUDIO"` em `config.json` pelo ID retornado por `voicestudio.exe voices`. |
| **`esteira.py render` falha por falta de Remotion ou `npx`** | Instale Node.js e configure `"pasta_remotion"` no `config.json` apontando para uma pasta com projeto Remotion válido (`npx remotion render`). |
| **Render lento na CPU / placa Intel em notebook com 2 GPUs** | O `esteira.py render` já grava `GpuPreference=2` no Registro do Windows para o `chrome-headless-shell.exe` e usa `h264_nvenc` quando detecta `nvidia-smi`. Reinicie qualquer render em aberto para pegar a placa dedicada. |
| **Vídeo preso em alguma etapa na esteira** | Rode `python esteira\esteira.py painel` para ver a coluna `ACAO` e `python esteira\esteira.py checar <video_key>` para ver o `PROXIMO` passo exato. |
| **iPhone não abre a URL do Tailscale** | Confirme que `vila_servidor.py` está rodando no computador, que o Tailscale está ligado nos dois aparelhos e rode `tailscale serve status`. |
