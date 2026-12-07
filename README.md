# Portal de Autoconhecimento (Astrocabala)

Aplicação web *offline-first* em Python e Flask para cálculo, revisão editorial e exportação em PDF de **mapas natais cabalísticos** e **astrocartografia interativa**, com compartilhamento seguro de mapas para clientes via links com token.

---

## Funcionalidades

### Mapa Natal e Astrologia Cabalística
- **Cálculo astronômico de precisão**: motor tropical baseado em **Swiss Ephemeris** (`pysweph`), com validação estrita da origem e integridade dos arquivos de efemérides.
- **Horário exato, aproximado ou desconhecido**: suporte a faixas de incerteza de nascimento com amostragem temporal, sinalização de signos pendentes e conferência/correção histórica de fuso horário.
- **Leitura cabalística integrada**: pontuação de elementos, dicionários estruturados de signos, Sefirot, Shem Hamephorash e *Tikun* (Nodos Lunares).
- **Fluxo editorial e PDF**: mandala vetorial em SVG (`ephemvis`), edição de comentários com versionamento de revisões, pré-visualização e exportação em PDF via **WeasyPrint**.

### Astrocartografia Interativa
- **Dois métodos de cálculo**: **In Mundo** (clássico, considerando a latitude eclíptica real) e **Zodiacal** (projeção na eclíptica).
- **Mapa interativo offline**: visualização em **Leaflet** sobre geometrias vetoriais locais (Natural Earth 110m e 50m), sem dependência de tiles ou APIs externas.
- **Análise geográfica completa**: inspeção de linhas planetárias (`MC`, `IC`, `ASC`, `DSC`), zênites, cruzamentos de latitude (*parans*), radar de cidades próximas e comparação de mapas relocados.
- **Curadoria e compartilhamento**: seleção de cidades por objetivo e horizonte (moradia, viagem, carreira), exportação de relatório em PDF e geração de **links públicos por token** (`/cliente/astrocartografia/<token>`) para o cliente explorar o próprio mapa.

### Catálogo Geográfico Offline
- Índice SQLite local combinando localidades brasileiras do **IBGE** e base mundial do **GeoNames**, com sugestão automática de fuso horário por coordenadas (`timezonefinder` + `tzdata`).

---

## Stack Técnica

| Camada | Tecnologias |
| :--- | :--- |
| **Backend** | Python 3.12, Flask 3.1, Gunicorn |
| **Motor Astronômico** | Swiss Ephemeris (`pysweph`), `timezonefinder`, `tzdata` |
| **Visualização e PDF** | WeasyPrint, `ephemvis`, Leaflet (local), SVG |
| **Persistência** | SQLite (`atendimentos.sqlite` em modo WAL e `catalog.sqlite`) |
| **Infraestrutura e CI/CD** | Docker, Docker Compose, Cloudflare Tunnel + Access, AWS EC2/S3/SSM, GitHub Actions |

---

## Pré-requisitos

- **Python 3.12+** (ou **Docker** e **Docker Compose**)
- **Bibliotecas nativas do WeasyPrint**: `libcairo2`, `libpango-1.0-0`, `libpangoft2-1.0-0`, `libpangocairo-1.0-0`, `libgdk-pixbuf-2.0-0` e `shared-mime-info`
- **Dados locais offline** na pasta `data/` (efemérides Swiss, mapas Natural Earth e catálogo geográfico)

> [!IMPORTANT]
> A pasta `data/` é mantida fora do versionamento Git por conter bases extensas e dados de atendimento. Antes de rodar a aplicação ou os testes do motor, prepare os arquivos locais conforme descrito em [docs/dados-locais.md](docs/dados-locais.md).

---

## Executando Localmente

### 1. Instalar dependências

```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

### 2. Preparar os dados locais

Coloque os arquivos oficiais do Swiss Ephemeris (`sepl_18.se1` e `semo_18.se1`) em `data/ephe/` e gere os mapas vetoriais e o catálogo geográfico a partir das fontes em `data/sources/`:

```bash
# Mapas vetoriais offline (Natural Earth 110m e 50m)
.venv/bin/python scripts/build_maps.py \
  --input-110m data/sources/ne_110m_admin_0_countries.geojson \
  --input-50m data/sources/ne_50m_admin_0_countries.geojson \
  --output-dir data/maps

# Catálogo de localidades (IBGE + GeoNames)
.venv/bin/python scripts/build_catalog.py \
  --ibge data/sources/ibge-localidades-2022.gpkg \
  --municipalities data/sources/ibge-municipios.json \
  --dtb data/sources/DTB_2025.zip \
  --geonames data/sources/geonames-allCountries.zip \
  --countries data/sources/geonames-countryInfo.txt \
  --admin data/sources/geonames-admin1CodesASCII.txt \
  --output data/catalog.sqlite
```

Consulte [docs/dados-locais.md](docs/dados-locais.md) para os links oficiais de download e detalhes sobre licenciamento e conferência de fusos.

### 3. Iniciar o servidor de desenvolvimento

```bash
.venv/bin/python -m portal.app
```

Acesse `http://127.0.0.1:8765`.

> [!NOTE]
> Por padrão, sem `PORTAL_ALLOWED_HOSTS` configurado, o guarda de acesso da aplicação restringe as rotas administrativas estritamente a `127.0.0.1` e `localhost`.

---

## Variáveis de Ambiente

Copie `.env.example` para `.env` ao executar em container ou produção:

| Variável | Obrigatória | Descrição |
| :--- | :---: | :--- |
| `PORTAL_SECRET_KEY` | Produção | Chave secreta usada na assinatura de sessões e proteção CSRF. |
| `PORTAL_DATA_DIR` | Não | Diretório dos bancos SQLite, efemérides e mapas (padrão: `./data`). |
| `PORTAL_ALLOWED_HOSTS` | Produção | Lista separada por vírgulas de hosts permitidos (ex.: `app.astrocabala.com.br,app.rotainterna.com.br`). |
| `PORTAL_TRUST_PROXY` | Produção | Defina como `1` atrás de proxy reverso/Cloudflare (`ProxyFix` e cookies `Secure`). |
| `PORTAL_PUBLIC_BASE_URL` | Opcional | URL pública fixa do portal (ex.: `https://app.astrocabala.com.br`) para o callback do Google OAuth. Deixe vazio ao operar com múltiplos hosts em `PORTAL_ALLOWED_HOSTS`. |
| `PORTAL_ADMIN_EMAILS` | Produção | E-mails de administradores iniciais (separados por vírgula). O primeiro recebe atendimentos legados sem dono. |
| `PORTAL_GOOGLE_CLIENT_ID` | Produção | Client ID do Google OAuth (OIDC) para o login com Google. |
| `PORTAL_GOOGLE_CLIENT_SECRET` | Produção | Client Secret do Google OAuth. |
| `PORTAL_CF_ACCESS_TEAM_DOMAIN` | Opcional | Domínio Zero Trust (ex.: `https://rotainterna.cloudflareaccess.com`) para manter o login alternativo via Cloudflare Access. |
| `PORTAL_CF_ACCESS_AUD` | Opcional | Application Audience (AUD) Tag da aplicação `/auth/cloudflare` no Cloudflare Access. |
| `SWISS_EPHEMERIS_PATH` | Testes | Caminho para os arquivos `.se1` do Swiss Ephemeris (ex.: `data/ephe`). |
| `CLOUDFLARE_TUNNEL_TOKEN` | Produção | Token do container `cloudflared` no `docker-compose.yml`. |
| `BACKUP_S3_BUCKET` | Backup | Bucket S3 de destino usado por `scripts/backup_sqlite_s3.sh`. |

---

## Testes

Com os arquivos Swiss instalados em `data/ephe/`, execute a suíte completa de testes unitários e de aceitação:

```bash
SWISS_EPHEMERIS_PATH=data/ephe .venv/bin/python -m unittest discover -s tests -v
```

---

## Deploy e Operação

A aplicação roda em produção via **Docker Compose** (`portal` com Gunicorn + `cloudflared` para Cloudflare Tunnel), sem exposição direta de portas HTTP/HTTPS na instância EC2:

```bash
cp .env.example .env
# Preencha as variáveis em .env
docker compose up -d --build
```

- **Healthcheck**: `GET /health` retorna `{"status": "ok"}`.
- **Backups diários**: `scripts/backup_sqlite_s3.sh` realiza snapshot online seguro do `atendimentos.sqlite` (`.backup`), comprime com `gzip` e envia ao AWS S3 via IAM Role.
- **CI/CD**: o workflow [.github/workflows/deploy.yml](.github/workflows/deploy.yml) executa os testes em todo push na branch `main` e dispara a atualização na EC2 via **AWS SSM** autenticado por **OIDC**.

Para o passo a passo completo de infraestrutura (Cloudflare Tunnel/Access, AWS EC2, S3, IAM e GitHub Actions), consulte [docs/deploy-aws-cloudflare.md](docs/deploy-aws-cloudflare.md).

---

## Estrutura do Repositório

```text
.
├── portal/                         # Aplicação Flask, motor astronômico, PDFs e templates
│   ├── app.py                      # Rotas HTTP, APIs JSON e controle de acesso/CSRF
│   ├── natal.py / window.py        # Cálculo natal exato e janelas de horário incerto
│   ├── domain.py / service.py      # Regras de domínio, elementos, Tikun e orquestração
│   ├── wheel.py / pdf.py           # Mandala SVG e exportação de relatório natal em PDF
│   ├── astrocartography*.py        # Motor astrocartográfico, interpretações, SVG e PDF
│   ├── locations.py / storage.py   # Busca no catálogo geográfico e persistência SQLite
│   ├── templates/                  # Templates Jinja2 (estúdio, cliente e PDFs)
│   └── static/                     # CSS, JS do mapa interativo e Leaflet embutido
├── scripts/
│   ├── build_catalog.py            # Constrói data/catalog.sqlite (IBGE + GeoNames)
│   ├── build_maps.py               # Gera JSONs simplificados dos mapas Natural Earth
│   └── backup_sqlite_s3.sh         # Backup online do SQLite para AWS S3
├── docs/
│   ├── dados-locais.md             # Preparação das bases offline
│   └── deploy-aws-cloudflare.md    # Guia completo de deploy em produção
├── tests/                          # Suíte unittest (motor, domínio, PDF, rotas e aceitação)
├── *_dictionary.json / *.json      # Dicionários cabalísticos (signos, Sefirot, Shem, Tikun)
├── Dockerfile                      # Imagem Python 3.12 + WeasyPrint + Gunicorn
├── docker-compose.yml              # Orquestração do portal e Cloudflare Tunnel
└── .github/workflows/deploy.yml    # Pipeline de testes e deploy via AWS SSM
```
