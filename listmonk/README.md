# Listmonk + Brevo SMTP — Infraestrutura de E-mails do AstroCabala

Este diretório contém o stack Docker independente do **Listmonk** (gestor de listas, newsletters, calendário cabalístico e API transacional), projetado para rodar junto ao servidor do `portaldeautoconhecimento` (na AWS hoje e na futura VPS, consumindo ~50–100 MB de RAM).

---

## 1. Remetentes Oficiais e Subdomínios

Separar os envios por subdomínio protege a entrega dos links de mapas pagos contra qualquer descadastro de campanha:

| Finalidade | Remetente (`From`) | `Reply-To` |
| :--- | :--- | :--- |
| **Transacionais / Entrega de Mapas (White-Label)** | `<Marca do Astrólogo> <entrega@mail.astrocabala.com.br>` | E-mail do astrólogo (`brand.contact_email`) |
| **Carta Mensal da Lua Nova, Lua Cheia e Calendário** | `AstroCabala · O Mapa da Alma <lua@news.astrocabala.com.br>` | `contato@astrocabala.com.br` |
| **Campanhas, Agenda e Estudos** | `AstroCabala <agenda@news.astrocabala.com.br>` | `contato@astrocabala.com.br` |
| **Canal B2B · Para Astrólogos** | `AstroCabala para Astrólogos <parceiros@news.astrocabala.com.br>` | `contato@astrocabala.com.br` |
| **Recebimento de respostas humanas** | `contato@astrocabala.com.br` (Cloudflare Email Routing → Gmail) | — |

---

## 2. Subir o Listmonk via Docker

```bash
cd listmonk
cp .env.example .env
# Edite .env com senhas fortes
docker compose up -d
```

O Listmonk ficará escutando em `http://127.0.0.1:9000` (apenas loopback, para ser exposto com segurança via **Cloudflare Tunnel**).

---

## 3. Expor via Cloudflare Tunnel + Proteger o Painel

No painel do **Cloudflare Zero Trust → Networks → Tunnels** (no mesmo túnel já usado pelo portal):
1. Adicione uma rota pública (Public Hostname):
   - **Subdomínio:** `newsletter` (domínio `astrocabala.com.br` → `https://newsletter.astrocabala.com.br`)
   - **Service:** `HTTP` → `http://127.0.0.1:9000` (ou `http://astrocabala-listmonk:9000` se na mesma rede Docker)
2. **Segurança recomendada na Cloudflare:**
   - Crie uma política de **Cloudflare Access** protegendo `newsletter.astrocabala.com.br/admin*` (apenas seu e-mail entra no painel administrativo).
   - Mantenha públicos `/api/public/*`, `/subscription/*` e `/link/*` (necessários para inscrição do site, confirmação Double Opt-in e descadastro LGPD).
   - Crie uma regra gratuita de **Rate Limiting** na Cloudflare para `POST /api/public/subscription` (ex.: máx. 10 req/min por IP) para evitar spam de bots.
3. **CORS na Cloudflare (se o site `astrocabala.com.br` chamar `newsletter.astrocabala.com.br`):**
   - No Listmonk, ative **Settings → General → Enable public subscription API**.
   - Se o navegador acusar CORS no `fetch`, adicione uma *Response Header Transform Rule* na Cloudflare para `/api/public/subscription` adicionando `Access-Control-Allow-Origin: https://astrocabala.com.br`.

---

## 4. Configurar DNS na Cloudflare + Brevo SMTP

### A. Recebimento de respostas (`contato@astrocabala.com.br`)
1. Na **Cloudflare → Email → Email Routing**, ative o roteamento gratuito.
2. Crie o endereço personalizado `contato@astrocabala.com.br` encaminhando para seu Gmail (`gustavoastrocabala@gmail.com`).

### B. Autenticação de Envio no Brevo (300 e-mails/dia grátis)
1. Crie/acesse sua conta no **Brevo** → **Senders, Domains & Dedicated IPs → Domains → Add a domain**.
2. Adicione os subdomínios `mail.astrocabala.com.br` e `news.astrocabala.com.br` (ou o domínio raiz `astrocabala.com.br` se preferir autenticar uma única vez no plano inicial).
3. Copie os registros **TXT (Brevo code + DMARC)** e **CNAME (DKIM)** gerados pelo Brevo e cole no **DNS da Cloudflare** (sempre com **Proxy OFF / DNS only — nuvem cinza**).
4. Clique em **Authenticate** no Brevo até ficar tudo verde.
5. Em **Brevo → SMTP & API → SMTP**, copie:
   - **Host:** `smtp-relay.brevo.com`
   - **Port:** `587` (TLS: `STARTTLS`)
   - **Username:** seu login SMTP do Brevo
   - **Password:** gere uma **SMTP Key** dedicada para o Listmonk.

### C. Conectar o SMTP e Idioma no Listmonk
No painel `https://newsletter.astrocabala.com.br/admin`:
1. **Settings → General:**
   - **Site name:** `AstroCabala · O Mapa da Alma`
   - **Root URL:** `https://newsletter.astrocabala.com.br`
   - **Default From Email:** `AstroCabala · O Mapa da Alma <lua@news.astrocabala.com.br>`
   - **Language:** `pt-BR` (*Português (Brasil)*)
   - **Enable public subscription API:** `ON`
2. **Templates personalizados (e-mail de opt-in e páginas públicas):**
   - Os arquivos customizados com a identidade visual da AstroCabala ficam versionados em `listmonk/static/` (`email-templates/base.html`, `email-templates/subscriber-optin.html`, `public/templates/*` e `public/static/*`) e são montados automaticamente via `--static-dir=/listmonk/static` no `docker-compose.yml`.
   - Ao atualizar esses arquivos no servidor, reinicie o container: `docker compose up -d --force-recreate listmonk`.
3. **Settings → SMTP:**
   - **Host:** `smtp-relay.brevo.com` | **Port:** `587` | **Auth protocol:** `LOGIN` | **TLS:** `STARTTLS`
   - **Username / Password:** credenciais SMTP do Brevo.
   - Clique em **Test connection** para validar.

---

## 5. Criar as 4 Listas, Template Transacional e Usuário de API

### A. Listas (Menu `Lists → New`)
1. **`Comunidade · Lua Nova & Calendário`** — Tipo: **Public**, Opt-in: **Double** *(copie o UUID desta lista para colocar no `assets/js/main.js` do `astrocabala-web`)*
2. **`Clientes · AstroCabala`** — Tipo: **Private**, Opt-in: **Single** *(anote o ID numérico para `LISTMONK_CLIENTS_LIST_ID` no `.env` do Portal Python)*
3. **`Para Astrólogos · Sistema White-Label`** — Tipo: **Public**, Opt-in: **Double**
4. **`Ofertas & Agenda`** — Tipo: **Public**, Opt-in: **Double**

### B. Template Transacional White-Label (Menu `Campaigns → Templates → New`)
Crie um template do tipo **Transactional** com nome `Portal · Transacional Passthrough` e o seguinte corpo (permite que o Flask envie o HTML completo renderizado com o `BrandProfile` do astrólogo):

```html
{{ .Tx.Data.html_body | Safe }}
```

Anote o **ID numérico** desse template (ex.: `2`) para configurar `LISTMONK_TX_TEMPLATE_ID` no `.env` do `portaldeautoconhecimento`.

### C. Usuário de API para o Portal Python (Menu `Admin → Users → New`)
1. Crie um usuário tipo **API** (ex.: `portal-api`) com permissão em `subscribers` e `tx` (transactional).
2. Copie o **API Token** gerado e adicione ao `.env` do `portaldeautoconhecimento`:

```env
EMAIL_PROVIDER=listmonk
LISTMONK_BASE_URL=http://127.0.0.1:9000
LISTMONK_API_USER=portal-api
LISTMONK_API_TOKEN=seu-token-aqui
LISTMONK_TX_TEMPLATE_ID=2
LISTMONK_CLIENTS_LIST_ID=2
EMAIL_SENDER_ADDRESS=entrega@mail.astrocabala.com.br
```

---

## 6. Como migrar para Amazon SES no futuro (2 minutos, zero retrabalho)
Quando sua lista crescer além dos 300 e-mails/dia do Brevo:
1. Autentique `mail.astrocabala.com.br` e `news.astrocabala.com.br` no **Amazon SES** (US\$ 0,10 / 1.000 e-mails).
2. No Listmonk (**Settings → SMTP**), substitua apenas Host, Porta, Usuário e Senha pelas credenciais SMTP do Amazon SES.
3. Ative **Settings → Bounces → SES** apontando um tópico SNS para `https://newsletter.astrocabala.com.br/webhooks/service/ses`.
Nenhuma linha de código, template ou contato precisa ser migrado.
