# Guia de Deploy: AWS (EC2 + S3 + IAM) + Cloudflare (Tunnel + Access)

Este guia coloca o Portal de Autoconhecimento no ar em **`https://app.astrocabala.com.br`** (com suporte opcional ao domínio legado **`https://app.rotainterna.com.br`**) com:

- **Tela de login própria** (`/login`) com **Google (OIDC)** e, opcionalmente, **código por e-mail via Cloudflare Access** (em `/auth/cloudflare`).
- **Controle de usuários no próprio sistema**: apenas e-mails cadastrados (administradores iniciais via `PORTAL_ADMIN_EMAILS` e demais astrólogos cadastrados em `/admin/usuarios`) conseguem entrar.
- **Links de geocartografia do cliente** (`/cliente/astrocartografia/<token>`) públicos apenas para quem tiver o link secreto.
- **Zero portas HTTP/HTTPS abertas na EC2** (todo o tráfego entra via **Cloudflare Tunnel**).
- **Backup diário automático** do `atendimentos.sqlite` em um bucket **AWS S3** usando **IAM Role** (sem chaves fixas da AWS no servidor).

---

## Visão geral da arquitetura

```text
Astrólogo ─────────▶ https://app.astrocabala.com.br/
                           │
                  [Cloudflare Tunnel]  ← conexão criptografada de saída da EC2
                           │
                  [Login próprio /login]
                    ├── Google OAuth (OIDC) ──▶ /auth/google/callback
                    └── (Opcional) Cloudflare Access apenas em /auth/cloudflare
                           │
Cliente ───────────▶ https://app.astrocabala.com.br/cliente/astrocartografia/<token>
                           │  (abre direto, sem login)
                           ▼
        [AWS EC2 (Docker: cloudflared -> portal:8000)]
                           │
           [Disco local: /opt/portal/data/]
             ├── catalog.sqlite (1,6 GB)
             ├── atendimentos.sqlite (WAL — usuários, atendimentos e mapas)
             ├── ephe/
             └── maps/
                           │
            (cron diário) ─┴─▶ [AWS S3 (backups .sqlite.gz)]
```

---

## Parte 1 — Conectar `rotainterna.com.br` (Hostinger) na Cloudflare

1. Crie uma conta gratuita em **dash.cloudflare.com**.
2. Clique em **Add a domain** e informe `rotainterna.com.br`.
3. Escolha o plano **Free (US$ 0)**.
4. A Cloudflare vai exibir **2 nameservers** (ex: `aria.ns.cloudflare.com` e `bob.ns.cloudflare.com`).
5. No painel da **Hostinger**:
   - Vá em **Domínios → `rotainterna.com.br` → DNS / Nameservers**.
   - Clique em **Alterar nameservers**, selecione **Alterar nameservers personalizados** e cole os 2 nameservers da Cloudflare.
   - Salve e aguarde a propagação (normalmente 5 a 30 minutos).

> Se você já usa e-mail ou outro site em `rotainterna.com.br`, confira se a Cloudflare importou os registros DNS existentes (MX, TXT, A) antes de trocar os nameservers na Hostinger.

---

## Parte 2 — Configurar Cloudflare Tunnel e Cloudflare Access

### 2.1 Criar o Tunnel

1. No menu lateral da Cloudflare, abra **Zero Trust** (ative o plano **Free** de até 50 usuários).
2. Vá em **Networks → Tunnels → Create a tunnel → Cloudflared**.
3. Dê um nome (ex: `portal-rotainterna`) e clique em **Save tunnel**.
4. Copie o **token** do tunnel (o valor longo depois de `--token`) — ele irá para `CLOUDFLARE_TUNNEL_TOKEN` no arquivo `.env` da EC2.
5. Na aba **Public Hostname**, clique em **Add a public hostname**:
   - **Subdomain**: `app`
   - **Domain**: `astrocabala.com.br` *(adicione também outro Public Hostname para `app.rotainterna.com.br` se quiser manter o domínio antigo ativo)*
   - **Service Type**: `HTTP`
   - **URL**: `portal:8000`
6. Salve. A Cloudflare cria automaticamente o registro DNS CNAME de `app.astrocabala.com.br`.

### 2.2 Configurar o Login com Google (Google Cloud Console)

1. Acesse **console.cloud.google.com** e crie (ou selecione) um projeto.
2. Vá em **APIs e serviços → Tela de permissão OAuth (Google Auth Platform)**:
   - Tipo de usuário: **Externo** (ou Interno, se usar Google Workspace).
   - Preencha o nome do app (ex.: `Astrocabala`), e-mail de suporte e contato.
   - Publique o app (ou adicione os e-mails dos astrólogos como *usuários de teste* enquanto estiver em modo de teste).
3. Vá em **Credenciais → Criar credenciais → ID do cliente OAuth**:
   - **Tipo de aplicativo**: `Aplicativo da Web`.
   - **Origens JavaScript autorizadas**: `https://app.astrocabala.com.br` *(e `https://app.rotainterna.com.br`, se mantiver ambos ativos)*
   - **URIs de redirecionamento autorizados**: `https://app.astrocabala.com.br/auth/google/callback` *(e `https://app.rotainterna.com.br/auth/google/callback`, se mantiver ambos ativos)*
4. Copie o **ID do cliente** (`PORTAL_GOOGLE_CLIENT_ID`) e a **Chave secreta do cliente** (`PORTAL_GOOGLE_CLIENT_SECRET`) para o `.env` da EC2.

### 2.3 Configurar o Cloudflare Access (opcional — login alternativo por código no e-mail)

Como o próprio sistema agora controla a autenticação em `/login`:

- **Remova** (ou desative) as 4 aplicações antigas do Cloudflare Access (`Portal - Painel Admin`, `Portal - Cliente Astrocartografia`, `Portal - API Cliente` e `Portal - Static`). Se você mantiver a aplicação na raiz do domínio, a tela da Cloudflare continuará aparecendo antes da tela de login do sistema.
- **Se quiser manter o login alternativo por código no e-mail** (botão *"Receber código por e-mail"* na tela `/login`), crie **apenas 1 aplicação** em **Access → Applications → Add an application → Self-hosted**:
  - **Application name**: `Portal - Login por e-mail`
  - **Subdomain**: `app` | **Domain**: `rotainterna.com.br` | **Path**: `auth/cloudflare`
  - **Policy**: Action = `Allow` | Include → **Emails** → coloque os e-mails autorizados (os mesmos cadastrados no portal; o sistema também valida o cadastro antes de liberar a sessão).
  - Na aba **Overview** da aplicação criada, copie o **Application Audience (AUD) Tag** → `PORTAL_CF_ACCESS_AUD` no `.env`.
  - Em **Zero Trust → Settings → Custom Pages**, copie o **Team domain** (ex.: `rotainterna.cloudflareaccess.com`) → `PORTAL_CF_ACCESS_TEAM_DOMAIN` no `.env`.

> Se não quiser essa segunda opção, basta deixar `PORTAL_CF_ACCESS_TEAM_DOMAIN` e `PORTAL_CF_ACCESS_AUD` em branco no `.env`: o botão desaparece automaticamente da tela `/login` e só fica o login com Google.

---

## Parte 3 — Configurar AWS (Budget, S3, IAM e EC2)

### 3.1 Criar alerta de custo (AWS Budgets)

1. No Console AWS, abra **Billing and Cost Management → Budgets → Create budget**.
2. Escolha **Zero spend budget** ou um limite mensal (ex: US$ 15) com seu e-mail para alertas.

### 3.2 Criar o bucket S3 para backups

1. Abra **S3 → Create bucket**.
2. Nome: ex. `rotainterna-portal-backups` (nome globalmente único).
3. Região: `sa-east-1` (São Paulo) ou `us-east-1` (N. Virginia — mais barata).
4. Mantenha **Block all public access** ativado e crie o bucket.
5. *(Opcional recomendado)* Em **Management → Lifecycle rules**, crie uma regra para apagar backups com mais de **90 dias** automaticamente.

### 3.3 Criar a IAM Role para a EC2

1. Abra **IAM → Roles → Create role**.
2. **Trusted entity**: `AWS service` → **Use case**: `EC2`.
3. Anexe a política gerenciada **`AmazonSSMManagedInstanceCore`** (permite deploy automático via GitHub Actions SSM e acesso ao terminal pelo console AWS sem abrir porta SSH).
4. Crie/anexe também uma política inline permitindo apenas gravar backups no seu bucket:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:PutObject"],
      "Resource": "arn:aws:s3:::rotainterna-portal-backups/atendimentos/*"
    }
  ]
}
```

5. Dê o nome `portal-ec2-backup-role` e salve.

### 3.4 Criar a instância EC2

1. Abra **EC2 → Launch instance** (na mesma região do bucket S3, ex: `sa-east-1` para menor latência no Brasil ou `us-east-1` para menor custo).
2. **Name**: `portal-rotainterna`
3. **AMI**: `Ubuntu Server 24.04 LTS` (**64-bit Arm** se usar `t4g.small`, ou **64-bit x86** se usar `t3.small`).
4. **Instance type**: `t4g.small` (2 vCPU, 2 GB RAM — excelente custo-benefício).
5. **Key pair**: crie uma chave `.pem` (para acessar via SSH) e guarde com segurança.
6. **Network settings (Security Group)**:
   - Permita **SSH (porta 22)** apenas para **My IP** (ou use AWS Systems Manager Session Manager).
   - **Não abra portas 80 nem 443** — o Cloudflare Tunnel cuida disso!
7. **Storage**: `20 GB gp3` (espaço de sobra para SO, Docker, `catalog.sqlite` de 1,6 GB e backups temporários).
8. **Advanced details → IAM instance profile**: selecione `portal-ec2-backup-role`.
9. Clique em **Launch instance**.

---

## Parte 4 — Preparar a EC2 e subir a aplicação

### 4.1 Conectar na EC2 e instalar Docker + utilitários

```bash
ssh -i sua-chave.pem ubuntu@IP_DA_EC2
```

Dentro da EC2:

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 sqlite3 awscli git
sudo usermod -aG docker $USER
newgrp docker
```

*(Opcional, recomendado em instâncias de 2 GB RAM para dar folga ao WeasyPrint)* — criar 2 GB de swap:

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### 4.2 Clonar o repositório na EC2

```bash
sudo mkdir -p /opt/portal
sudo chown -R $USER:$USER /opt/portal
git clone URL_DO_SEU_REPOSITORIO /opt/portal
cd /opt/portal
```

### 4.3 Enviar a pasta `data/` do seu Mac para a EC2 (sem `data/sources/`)

No seu **Mac** (na pasta do projeto), rode:

```bash
rsync -avz --progress \
  --exclude 'sources/' \
  -e "ssh -i sua-chave.pem" \
  ./data/ ubuntu@IP_DA_EC2:/opt/portal/data/
```

Isso transfere apenas `catalog.sqlite`, `atendimentos.sqlite`, `ephe/` e `maps/`, pulando os 433 MB de `data/sources/`.

### 4.4 Configurar o `.env` e subir os containers

Na **EC2**, dentro de `/opt/portal`:

```bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Edite `.env` (`nano .env`) e preencha:

- `PORTAL_SECRET_KEY` com a chave gerada acima.
- `CLOUDFLARE_TUNNEL_TOKEN` com o token do tunnel criado na Parte 2.1.
- `BACKUP_S3_BUCKET` com o nome do seu bucket S3.
- `PORTAL_ADMIN_EMAILS` com o(s) e-mail(s) de administrador (o primeiro recebe automaticamente os atendimentos antigos que ainda não tinham responsável).
- `PORTAL_GOOGLE_CLIENT_ID` e `PORTAL_GOOGLE_CLIENT_SECRET` obtidos na Parte 2.2.
- *(Opcional)* `PORTAL_CF_ACCESS_TEAM_DOMAIN` e `PORTAL_CF_ACCESS_AUD` obtidos na Parte 2.3, caso queira manter o login alternativo por código no e-mail via Cloudflare Access.

Suba a aplicação:

```bash
docker compose up -d --build
```

Verifique se os dois containers estão saudáveis:

```bash
docker compose ps
docker compose logs --tail=50
```

---

## Parte 5 — Ativar o backup diário automático no S3

Na **EC2**, teste o script uma vez:

```bash
/opt/portal/scripts/backup_sqlite_s3.sh
```

Se aparecer `Backup concluido: s3://...`, agende no `cron` para rodar todo dia às 03:00 (UTC):

```bash
crontab -e
```

Adicione a linha:

```cron
0 3 * * * /opt/portal/scripts/backup_sqlite_s3.sh >> /var/log/portal-backup.log 2>&1
```

---

## Parte 6 — Deploy automático no `git push` com GitHub Actions (AWS SSM + OIDC)

O workflow [.github/workflows/deploy.yml](../.github/workflows/deploy.yml) já está configurado para rodar os testes e, se passarem na branch `main`, atualizar a EC2 automaticamente via **AWS Systems Manager (SSM)** usando **OIDC** (sem precisar abrir porta SSH nem salvar chaves da AWS no GitHub).

### 6.1 Criar o Identity Provider (OIDC) do GitHub no IAM

1. No Console AWS, abra **IAM → Identity providers → Add provider**.
2. Escolha **OpenID Connect**.
3. **Provider URL**: `https://token.actions.githubusercontent.com`
4. **Audience**: `sts.amazonaws.com`
5. Clique em **Add provider**.

### 6.2 Criar a IAM Role para o GitHub Actions

1. Vá em **IAM → Roles → Create role**.
2. **Trusted entity type**: selecione **Web identity**.
3. **Identity provider**: selecione `token.actions.githubusercontent.com`.
4. **Audience**: `sts.amazonaws.com`.
5. **GitHub organization / repository**: preencha seu usuário/organização e o nome do repositório (ex: `seu-usuario/portaldeautoconhecimento`), e em **Branch** coloque `main`.
6. Na etapa de permissões, anexe uma **política inline** restrita ao seu `ssm:SendCommand` na sua instância EC2:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["ssm:SendCommand"],
      "Resource": [
        "arn:aws:ssm:*:*:document/AWS-RunShellScript",
        "arn:aws:ec2:REGIAO:ACCOUNT_ID:instance/INSTANCE_ID"
      ]
    },
    {
      "Effect": "Allow",
      "Action": ["ssm:GetCommandInvocation"],
      "Resource": "*"
    }
  ]
}
```

*(Substitua `REGIAO`, `ACCOUNT_ID` e `INSTANCE_ID` pelos valores da sua EC2.)*

7. Dê o nome `github-actions-portal-deploy` e salve. Copie o **ARN** da Role criada.

### 6.3 Configurar Secrets e Variables no GitHub

No seu repositório no GitHub, vá em **Settings → Secrets and variables → Actions**:

* Em **Secrets** (*Repository secrets*), crie:
  * `AWS_DEPLOY_ROLE_ARN`: o ARN da role `github-actions-portal-deploy` (ex: `arn:aws:iam::123456789012:role/github-actions-portal-deploy`).
  * `EC2_INSTANCE_ID`: o ID da sua instância EC2 (ex: `i-0abc123def4567890`).
* Em **Variables** (*Repository variables*), crie (se não usar `sa-east-1`):
  * `AWS_REGION`: a região da sua EC2 (ex: `sa-east-1` ou `us-east-1`).

> **Importante**: na EC2, o repositório `/opt/portal` precisa estar autenticado para rodar `git pull` sem pedir senha (use repositório HTTPS público ou uma **Deploy Key** SSH somente leitura no GitHub configurada para o usuário `ubuntu`).

---

## Como atualizar o código manualmente (caso precise)

Se quiser atualizar manualmente sem usar o GitHub Actions:

```bash
ssh -i sua-chave.pem ubuntu@IP_DA_EC2
cd /opt/portal
git pull
docker compose up -d --build
```

Seus dados em `/opt/portal/data/` permanecem intactos fora do container.
