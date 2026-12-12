# Bear Pixel — Studio Integrations API & MCP Gateway (`integrations-api`)

Serviço FastAPI + **MCP Streamable HTTP (`/mcp`)** que expõe todas as integrações **não-Meta** do monorepo `ai-video-studio` para o **Meta Muse** (Android / Web / WhatsApp) com autenticação via `Authorization: Bearer <API_KEY>` (ou `X-API-Key`):

- **YouTube** (`Data API v3`, `Analytics API v2`, `Reporting API v1`): status do canal, listagem e leitura de vídeos, atualização segura de título/descrição/tags/agendamento/playlist, thumbnail por URL HTTPS, analytics completo (Shorts vs VOD, demografia, retenção, fontes de tráfego), impressões/CTR e leitura/criação/resposta de comentários *(exclusão de vídeo desabilitada por segurança)*.
- **Buffer** (`api.buffer.com` GraphQL): canais conectados (TikTok `@bear.pixel`, etc.), fila de posts, agendamento/rascunho de vídeo, imagem ou carrossel (`image_urls`) e edição de horário/mídia/legenda.
- **Cloudinary**: status, upload de vídeo/imagem por URL HTTPS pública e busca/listagem de assets (`/api/cloudinary/assets`).
- **Publica Dashboard v2.2** (`https://publica.example.com`): status multi-rede (`threads`, `instagram`, `facebook` e `tiktok` via ponte Buffer `shareNow`), consulta filtrável, agendamento individual/multi-rede/lote (`/api/publica/posts/batch`, `/bulk-status`, `/shift-schedule`) com suporte a carrossel `CAROUSEL`, `cover_url` e `share_to_feed`, métricas/overview social e leitura/resposta de comentários.
- **Orquestração Muse (`studio`)**: calendário editorial unificado (`/api/editorial/calendar`), crosspost das 4 redes em 1 chamada (`/api/schedule/crosspost`), inbox unificada de comentários sem resposta (`/api/social/inbox`) e diretrizes editoriais da marca (`/api/brand/guidelines`).
- **Pipeline (`yt-dlp` + OpenRouter)**: busca e leitura de metadados/legendas/comentários públicos no YouTube (funciona mesmo sem OAuth) e consultas opcionais via OpenRouter.

---

## 1. URL Pública em Produção & Deploy Rápido

- **URL HTTPS ativa:** `https://integrations.example.com` (VPS `127.0.0.1:5017` com Cloudflare + Nginx + Let's Encrypt).
- **OpenAPI Spec:** `https://integrations.example.com/openapi.json`
- **MCP Streamable HTTP:** `https://integrations.example.com/mcp`

Para sincronizar segredos locais e redeployar na VPS:

```bash
cd integrations-api
python3 sync_secrets.py
./deploy.sh
```

---

## 2. Conectar no App do Meta Muse (Android)

### Opção A — Custom Connector via OpenAPI (recomendado no app Android)
1. Confirme que `https://integrations.example.com/openapi.json` está acessível.
2. Copie a sua `API_KEY` de `integrations-api/.env` (não cole a chave no chat até o Muse pedir pelo Cofre Seguro).
3. No app **Meta Muse (Android)**, envie no chat:

> *"Crie um conector personalizado chamado Studio Integrations usando a especificação OpenAPI em `https://integrations.example.com/openapi.json`. Use autenticação Bearer no cabeçalho `Authorization`."*

4. Quando o Muse solicitar a credencial para o **Secure Credentials Store**, informe a sua `API_KEY`.

### Opção B — MCP Remoto (Streamable HTTP)
Se estiver usando MCP remoto / Muse Connector Platform:
- **Endpoint MCP:** `https://integrations.example.com/mcp`
- **Transport:** `streamable_http`
- **Header:** `Authorization: Bearer <API_KEY>`

---

## 3. Manutenção do Token OAuth do YouTube

- O servidor persiste automaticamente novos access tokens em `/data/youtube_token.json`.
- **Importante:** Se o app OAuth no Google Cloud ainda estiver com status **Testing**, o `refresh_token` expira a cada **7 dias**. Para evitar expiração semanal, publique a Tela de Consentimento OAuth para **Production** no Google Cloud Console.
- Caso precise renovar manualmente após expirar, rode localmente:
  ```bash
  cd faceless-toolkit && ./.venv/bin/python youtube_cli.py auth
  ```
  e envie o novo `youtube_token.json` para `POST https://integrations.example.com/api/youtube/token` (ou rode `python3 sync_secrets.py && ./deploy.sh --with-secrets`).
