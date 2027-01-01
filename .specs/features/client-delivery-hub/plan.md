# Central de Entrega do Cliente (E-mail + WhatsApp 1 Clique)

**Approved**: 2027-01-01 - user: "Sim, chame um agente separado para construir"
**Settled mid-build:** none
**Review:** sent at 8d1cdf0
**Fix pass:** done - fixed WhatsApp window.open returning null with noopener, added Ver Central de Entrega to mobile drawer, and restored 2-column mobile action stack in delivery modal
**Break the plan:** round 1 - critical: 2, high: 4 - C1: `_load_client_share` e `_load_transit_share` passam a respeitar flags `include_*` do hub quando existir; C2: `client_delivery_hubs` ancorado em `appointment_id UNIQUE` (não `chart_id`) para sobreviver a `conferir-fuso`; H1: `POST /api/mapas/<chart_id>/entrega/enviar` usa form/CSRF nativo compatível com `access_guard()`; H2: abertura síncrona de janela + link fallback `<a href>` para `whatsapp_url`; H3: tratamento explícito de `chart.uncertainty` e revisão ausente; H4: contrato explícito para falha parcial em `channel='both'` (`200` + `status='partial'` + `whatsapp_url` disponível).

## Problem

Hoje, para entregar um estudo astrológico no Portal (`app.astrocabala.com.br`), o astrólogo precisa copiar manualmente o link da Astrocartografia ou de Trânsitos, colar no WhatsApp ou e-mail do cliente e, para qualquer PDF (Mapa Natal ou Astrocartografia), baixar o arquivo no computador, salvar localmente e anexar manualmente na conversa — porque as rotas de PDF (`/pdfs/<export_id>` e `/astrocartografia/pdfs/<export_id>`) exigem login e o fluxo atual de envio por e-mail (`/mapas/<chart_id>/enviar-links`) só existe escondido no rodapé lateral do Mapa Natal, não inclui PDFs e não oferece envio pelo WhatsApp.

Evidência do pedido do usuário: *"hoje, mapa das cartografias, eu tenho que copiar o link aí eu preciso mandar o link para a pessoa, seja pelo WhatsApp ou e-mail, o que for. E também PDF, eu tenho que baixar o PDF, salvar e enviar pra pessoa. Isso tá muito rudimentar."*

Quando esta entrega for publicada, o astrólogo cadastra o e-mail e o WhatsApp do cliente no atendimento e, de qualquer tela do mapa (Mapa Natal, Astrocartografia ou Trânsitos) via botão no cabeçalho (desktop) ou topo do menu `☰` (mobile), escolhe quais materiais liberar e envia em um fluxo único por **E-mail**, **WhatsApp (1 clique via `wa.me`)** ou **Ambos** o link de uma **Central de Entrega** white-label (`/cliente/entrega/<token>`), onde o cliente acessa seus mapas interativos e baixa seus PDFs sem precisar de login.

## Must never

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| Expor marca fixa "AstroCabala" na Central de Entrega ou no e-mail para clientes de outros astrólogos white-label (`AD-007`) | Renderização de `/cliente/entrega/<token>` e do e-mail usa exclusivamente `_resolve_appointment_branding(appointment_id)` (`BrandProfile`), e `ListmonkProvider.send_transactional` mantém `subscriber_mode='external'` | 2, 7 |
| Permitir que o cliente baixe um PDF ou acesse um módulo interativo que o astrólogo desmarcou/não liberou na Central | `/cliente/entrega/<token>`, `/pdf/natal`, `/pdf/astrocartografia`, `_load_client_share` e `_load_transit_share` validam as flags `include_*` de `client_delivery_hubs` (quando o hub existir para o atendimento) e retornam `404` quando desmarcadas | 3, 4 |
| Permitir acesso cruzado entre atendimentos ou astrólogos via API de entrega ou adivinhação de IDs | Rotas `/api/mapas/<chart_id>/entrega*` exigem sessão autenticada, CSRF via `access_guard()` e ownership via `_require_chart_access(chart_id)`; tokens públicos usam `secrets.token_urlsafe(24)` (192 bits de entropia) | 1, 8 |
| Quebrar um link da Central de Entrega já enviado ao cliente ao reenviar, atualizar itens ou confirmar fuso histórico (`conferir-fuso`) | `client_delivery_hubs` impõe `UNIQUE(appointment_id)` (não `chart_id`), reutiliza sempre o mesmo `token` em `upsert_client_delivery_hub` e resolve o mapa/exports mais recentes do `appointment_id` | 5 |
| Liberar Astrocartografia para mapas com horário de nascimento incerto (`chart.uncertainty`) | `portal/delivery_hub.py` bloqueia `include_astro_map` e `include_astro_pdf` quando `chart.get('uncertainty')` é verdadeiro (UI desabilita e POST retorna `400`) | 10 |
| Cadastrar clientes de astrólogos parceiros (`role != 'admin'`) na base de marketing do Listmonk ou CRM ao enviar entregas | Disparo de entrega usa exclusivamente `send_transactional(..., subscriber_mode='external')` e nunca chama `sync_admin_client` para `owner_role != 'admin'` | 7 |

## External behavior

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| `ListmonkProvider.send_transactional` (`POST /api/tx`) envia e-mail HTML com `subscriber_mode='external'`, `from_email` white-label e `Reply-To` do astrólogo sem gravar o destinatário nas listas de marketing | `test` | `portal/email_service.py` (linhas 165–227) e suíte `tests/test_email_service.py` |
| URL oficial `https://wa.me/<digits>?text=<urlencoded>` abre conversa no WhatsApp Web/App com a mensagem pré-preenchida para números em formato internacional apenas com dígitos (ex.: `5511987654321`) | `doc` | https://faq.whatsapp.com/5913398998672934 (Click to Chat oficial WhatsApp) |

## Shape

Esta entrega reutiliza `ListmonkProvider.send_transactional`, `store.update_appointment_contact`, `store.record_email_delivery`, `store.get_astrocartography_share_for_chart`, `store.get_transit_share_for_chart`, `store.list_exports`, `store.list_astrocartography_exports`, `_resolve_appointment_branding`, `PUBLIC_GET_PREFIXES`, `access_guard()` e o layout/drawer de `base.html`, sem duplicar motor de e-mail, geração de PDF ou autenticação. Todas as regras de negócio (normalização de telefone para `wa.me`, montagem da mensagem WhatsApp, verificação de elegibilidade por `chart.uncertainty`, validação de canais/itens e resolução dos itens liberados na Central) vivem no módulo puro `portal/delivery_hub.py`, coberto diretamente pela suíte `unittest` do repositório.

1. Astrólogo abre o modal de entrega no cabeçalho (desktop) ou topo do menu `☰` (mobile) -> `GET /api/mapas/<chart_id>/entrega` em `portal/app.py` (exists) carrega contato, status e elegibilidade dos materiais (incluindo `chart.uncertainty`), token da Central do `appointment_id` e histórico recente.
2. Astrólogo ajusta contato/checkboxes/mensagem e aciona **Enviar por E-mail**, **WhatsApp** ou **Ambos** -> `POST /api/mapas/<chart_id>/entrega/enviar` (form/CSRF compatível com `access_guard()`) em `portal/app.py` (exists) delega validação e formatação para `portal/delivery_hub.py` (new).
3. `portal/storage.py` (exists) atualiza contato (`update_appointment_contact`), faz `upsert_client_delivery_hub` em `client_delivery_hubs` (door 1, `UNIQUE(appointment_id)`) mantendo o mesmo token mesmo após recálculo de fuso, e garante revisão/PDF/shares conforme configuração.
4. Para canal `email` ou `both`, `portal/email_service.py` (exists) dispara `send_transactional` com o template `emails/delivery_hub.html` (new) contendo o link da Central de Entrega; `portal/storage.py` (exists) grava o registro em `email_deliveries` (door 2) com status `sent`, `partial` (em `both` se o e-mail falhar mas o WhatsApp estiver pronto) ou `failed`.
5. `portal/delivery_hub.py` (new) devolve `whatsapp_url` para canal `whatsapp` ou `both`; o frontend redireciona janela aberta sincronamente no clique e exibe também um botão/link direto `<a href>` de fallback contra bloqueadores de popup.
6. Cliente final abre `GET /cliente/entrega/<token>` (sem login, via `PUBLIC_GET_PREFIXES` em `portal/app.py`) -> lê `client_delivery_hubs` + `BrandProfile` + mapa mais recente do `appointment_id` e serve cards de mapas interativos e downloads `/cliente/entrega/<token>/pdf/natal` e `/cliente/entrega/<token>/pdf/astrocartografia`; `_load_client_share` e `_load_transit_share` em `portal/app.py` (exists) também validam as flags do hub quando presente.

```mermaid
sequenceDiagram
    participant UI as Portal UI (Header / Drawer / Modal)
    participant App as portal/app.py (exists)
    participant Hub as portal/delivery_hub.py (new)
    participant DB as portal/storage.py (exists)
    participant Mail as portal/email_service.py (exists)
    participant Client as Cliente Final (sem login)

    UI->>App: 1. GET /api/mapas/<chart_id>/entrega
    App->>DB: Lê contato, hub (appointment_id), shares, exports e histórico
    App-->>UI: Estado atual da Central e elegibilidade dos materiais

    UI->>App: 2. POST /api/mapas/<chart_id>/entrega/enviar (form + csrf)
    App->>Hub: Valida contato, uncertainty, itens e normaliza telefone
    App->>DB: 3. Atualiza contato + upsert client_delivery_hubs (door 1)
    App->>Mail: 4. send_transactional (se email ou both)
    App->>DB: Grava log em email_deliveries (door 2)
    App-->>UI: 5. JSON com hub_url, email_sent, email_error e whatsapp_url

    Client->>App: 6. GET /cliente/entrega/<token> (+ /pdf/natal ou /pdf/astrocartografia)
    App->>DB: Valida token, flags include_* e BrandProfile
    App-->>Client: Página Central de Entrega white-label ou download do PDF
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | Conceito de "entrega ao cliente" evolui de envio isolado de links por e-mail para uma **Central de Entrega** unificada (`/cliente/entrega/<token>`) ancorada no `appointment_id`, com seleção de itens (PDFs + mapas interativos) e canais (`email`, `whatsapp`, `both`). |
| stored data | Nova tabela `client_delivery_hubs` (migração automática idempotente em `Storage._init_db`); coluna aditiva `channel TEXT NOT NULL DEFAULT 'email'` em `email_deliveries` via `ALTER TABLE` seguro (registros existentes preservados como `'email'`). |
| readers | `edit.html`, `base.html`, `astrocartography.html`, `transits.html`, `index.html`, `_birth_edit_drawer.html`, novo `client_delivery_hub.html` e novo `emails/delivery_hub.html`. |
| shared code | `PUBLIC_GET_PREFIXES` em `portal/app.py` recebe `'/cliente/entrega/'` (callers `grep -rn "PUBLIC_GET_PREFIXES"`: `portal/app.py`); `_load_client_share` e `_load_transit_share` em `portal/app.py` passam a bloquear com `404` se houver `client_delivery_hub` com a respectiva flag desmarcada (callers: rotas `/cliente/astrocartografia/*` e `/cliente/transitos/*` em `portal/app.py`); `Storage.record_email_delivery` recebe parâmetro opcional `channel='email'` mantendo retrocompatibilidade (callers `grep -rn "record_email_delivery"`: `portal/app.py`, `tests/test_email_service.py`). |

```mermaid
erDiagram
    appointments ||--o| client_delivery_hubs : "central unica"
    appointments ||--o{ charts : "possui versoes"
    charts ||--o| astrocartography_shares : "link mapa"
    charts ||--o| transit_shares : "link transitos"
    charts ||--o{ revisions : "gera"
    revisions ||--o{ exports : "pdf natal"
    charts ||--o{ astrocartography_drafts : "cura"
    astrocartography_drafts ||--o{ astrocartography_exports : "pdf astro"
    appointments ||--o{ email_deliveries : "registra envios"
```

New: tabela `client_delivery_hubs` (1:1 com `appointments`) e coluna `channel` em `email_deliveries`. One-way constraints: `client_delivery_hubs.appointment_id` UNIQUE e `client_delivery_hubs.token` UNIQUE (door 1).

```mermaid
stateDiagram-v2
    [*] --> Rascunho : atendimento criado (sem hub)
    Rascunho --> Liberado : astrólogo envia/gera Central (token criado)
    Liberado --> Atualizado : astrólogo altera itens, confirma fuso ou reenvia (mesmo token)
    Atualizado --> Atualizado : cliente baixa PDF ou abre módulos liberados
```

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /api/mapas/<int:chart_id>/entrega` | — | JSON `{contact, hub, items, deliveries, email_configured}` | `200`, `302`, `403`, `404` | Astrólogo dono do atendimento ou `admin`; não logado redireciona para `/login`, demais recebem `403`/`404` |
| `POST /api/mapas/<int:chart_id>/entrega/enviar` | Form `application/x-www-form-urlencoded` (`csrf`, `client_email`, `client_whatsapp`, `channel`, `include_natal_pdf`, `include_astro_map`, `include_astro_pdf`, `include_transits`, `personal_note`) | JSON `{ok, hub_url, email_sent, email_error, whatsapp_url, delivery}` | `200`, `400`, `403`, `404`, `502` | Astrólogo dono do atendimento ou `admin` com CSRF válido (`502` apenas quando `channel='email'` e o provedor falha; em `channel='both'` retorna `200` com `email_sent: false` e `whatsapp_url` disponível) |
| `GET /cliente/entrega/<token>` | — | HTML Central de Entrega white-label | `200`, `404` | Anyone com token válido (sem login) |
| `GET /cliente/entrega/<token>/pdf/natal` | — | `application/pdf` (PDF mais recente do Mapa Natal do atendimento) | `200`, `404` | Anyone com token válido quando `include_natal_pdf = 1` e PDF disponível |
| `GET /cliente/entrega/<token>/pdf/astrocartografia` | — | `application/pdf` (PDF mais recente da Astrocartografia do atendimento) | `200`, `404` | Anyone com token válido quando `include_astro_pdf = 1` e PDF disponível |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. Tabela `client_delivery_hubs` ancorada em `appointment_id` e URL permanente `/cliente/entrega/<token>` | `CREATE TABLE IF NOT EXISTS client_delivery_hubs (id INTEGER PRIMARY KEY, appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(id) ON DELETE CASCADE, token TEXT NOT NULL UNIQUE, include_natal_pdf INTEGER NOT NULL DEFAULT 0, include_astro_map INTEGER NOT NULL DEFAULT 0, include_astro_pdf INTEGER NOT NULL DEFAULT 0, include_transits INTEGER NOT NULL DEFAULT 0, personal_note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)` | Vincular a `chart_id UNIQUE` — rejeitado porque `POST /mapas/<chart_id>/conferir-fuso` cria um novo `chart_id` para o mesmo atendimento, o que geraria novo token e deixaria o link anterior órfão e irrevogável. |
| 2. Coluna `channel` em `email_deliveries` | `ALTER TABLE email_deliveries ADD COLUMN channel TEXT NOT NULL DEFAULT 'email'` (valores: `'email'`, `'whatsapp'`, `'both'`; `status`: `'sent'`, `'partial'`, `'failed'`) | Criar tabela `whatsapp_deliveries` separada — rejeitado para manter um único histórico cronológico unificado de entregas por atendimento. |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Central de Entrega white-label e download público de PDFs por token (P1)

O cliente final abre um único link secreto (sem login), vê a marca do astrólogo e acessa apenas os mapas interativos e PDFs liberados para ele.

**Acceptance Criteria**

1. WHEN um visitante sem login acessa `GET /cliente/entrega/<token>` com um token válido THEN the system SHALL responder `200` com HTML contendo o nome do cliente, a mensagem pessoal (se preenchida) e apenas os cards dos itens marcados como liberados (`include_natal_pdf`, `include_astro_map`, `include_astro_pdf`, `include_transits`), retornando `404` para tokens inexistentes.
2. The system SHALL renderizar `/cliente/entrega/<token>` exclusivamente com o `BrandProfile` do astrólogo dono do atendimento (`brand_name`, `astrologer_name`, tema, logo e contatos de suporte), nunca exibindo "AstroCabala" fixo quando o astrólogo tiver marca própria.
3. WHEN um visitante sem login acessa `GET /cliente/entrega/<token>/pdf/natal` ou `/pdf/astrocartografia` THEN the system SHALL responder `200` com `Content-Type: application/pdf` e o binário do PDF mais recente daquele atendimento.
4. IF uma flag (`include_natal_pdf`, `include_astro_pdf`, `include_astro_map` ou `include_transits`) estiver desmarcada (`0`) em `client_delivery_hubs` THEN the system SHALL responder `404` tanto nas rotas de download `/cliente/entrega/<token>/pdf/*` quanto nos acessos diretos `/cliente/astrocartografia/<astro_token>` e `/cliente/transitos/<transit_token>` daquele atendimento, além de omitir o item na página da Central.
5. WHEN o astrólogo atualiza as flags, reenvia a Central ou confirma fuso histórico (`POST /mapas/<chart_id>/conferir-fuso`) para o mesmo atendimento THEN the system SHALL preservar exatamente o mesmo `token` em `client_delivery_hubs` e servir os materiais mais recentes daquele `appointment_id`.
6. The system SHALL renderizar `/cliente/entrega/<token>` em viewport mobile `390×844` sem overflow horizontal (`scrollWidth <= innerWidth`), com botões empilháveis e legíveis.

### S2: Modal "Enviar ao cliente" na Opção 1 (Cabeçalho Desktop + Menu `☰` Mobile) com E-mail, WhatsApp 1 clique e Histórico (P1)

Em qualquer tela do atendimento (Mapa Natal, Astrocartografia ou Trânsitos), o astrólogo abre o modal pela Opção 1, ajusta contato/itens e envia por E-mail, WhatsApp ou Ambos.

**Acceptance Criteria**

7. WHEN o astrólogo envia via `POST /api/mapas/<chart_id>/entrega/enviar` com `channel='email'` ou `channel='both'` THEN the system SHALL disparar o e-mail transacional via `ListmonkProvider.send_transactional` com `subscriber_mode='external'`, `Reply-To` do astrólogo e link da Central de Entrega, gravar o registro em `email_deliveries` e retornar `200` com `email_sent: true`; IF o provedor de e-mail falhar em `channel='email'` THEN the system SHALL responder `502` e gravar `status='failed'`, e IF falhar em `channel='both'` THEN the system SHALL responder `200` com `email_sent: false`, `email_error` preenchido, `whatsapp_url` válido e gravar `status='partial'`.
8. IF um usuário tentar chamar `GET /api/mapas/<chart_id>/entrega` ou `POST /api/mapas/<chart_id>/entrega/enviar` para um atendimento de outro astrólogo (não sendo `admin`) ou sem CSRF válido THEN the system SHALL recusar com `403` ou `404` sem expor dados ou disparar envios.
9. WHEN o astrólogo envia com `channel='whatsapp'` ou `channel='both'` THEN the system SHALL normalizar o telefone em `portal/delivery_hub.py` para dígitos internacionais (prefixando `55` para números brasileiros de 10 ou 11 dígitos sem DDI), retornar `whatsapp_url` no domínio `wa.me/<digits>?text=<encoded>` contendo o link da Central e os itens selecionados, e no frontend redirecionar janela aberta no gesto do clique exibindo também um link clicável `<a href>` de fallback.
   - `(11) 98765-4321` → `5511987654321`; `+55 11 98765-4321` → `5511987654321`; `+1 415 555 0199` → `14155550199`; `abc` → erro `400`
10. IF `channel` exigir e-mail (`email` ou `both`) e `client_email` for vazio ou inválido, OR exigir WhatsApp (`whatsapp` ou `both`) e `client_whatsapp` tiver menos de 10 dígitos, OR nenhum item estiver marcado, OR `include_astro_map`/`include_astro_pdf` for marcado em um mapa com `chart.uncertainty` verdadeiro THEN the system SHALL responder `400` com mensagem clara em pt-BR sem disparar e-mail nem alterar o histórico.
11. WHEN o astrólogo abre Mapa Natal (`edit.html`), Astrocartografia (`astrocartography.html`) ou Trânsitos (`transits.html`) THEN the system SHALL exibir o botão `Enviar ao cliente` no cabeçalho verde (desktop) e em destaque no topo do menu `☰` (mobile `390×844`), abrindo o mesmo modal de entrega com edição rápida de e-mail/WhatsApp, checkboxes de itens (desabilitando Astrocartografia quando `chart.uncertainty` for verdadeiro), link da Central, link "Ver como cliente" e botões **Enviar por E-mail + Abrir WhatsApp**, **Só E-mail** e **Só WhatsApp (1 clique)**.
12. WHEN o astrólogo marca um item ainda não gerado (`include_natal_pdf`, `include_astro_map`, `include_astro_pdf` ou `include_transits`) e aciona o envio pelo modal THEN the system SHALL gerar automaticamente o recurso ausente sob demanda (criando revisão padrão se não houver revisão salva para o PDF Natal, ou criando o share/export correspondente) antes de concluir a entrega, sem exigir exportação manual prévia.
13. WHEN o astrólogo salva/envia pelo modal THEN the system SHALL persistir `client_email` e `client_whatsapp` no atendimento e exibir o envio no histórico recente do atendimento indicando canal (`E-mail`, `WhatsApp` ou `E-mail + WhatsApp`) e status (`Enviado`, `Parcial` ou `Falhou`).

### S3: Cadastro de contato no fluxo inicial do atendimento e sincronização de documentação (P2)

O astrólogo pode informar e-mail e WhatsApp já ao cadastrar ou editar os dados da pessoa, e a arquitetura do ecossistema permanece sincronizada.

**Acceptance Criteria**

14. WHEN o astrólogo cria um novo atendimento na página inicial (`index.html`) ou edita dados no drawer (`_birth_edit_drawer.html`) THEN the system SHALL oferecer campos opcionais de `E-mail do cliente` e `WhatsApp` que persistem em `appointments.data` (`client_email`, `client_whatsapp`) sem exigir preenchimento obrigatório para calcular o mapa.
15. WHEN a implementação for concluída THEN `astrocabala-hq/contratos/integracoes.md` e `astrocabala-hq/sistemas/portal-astrologia.md` SHALL documentar a nova rota pública `/cliente/entrega/<token>` e a tabela `client_delivery_hubs`.

## Out of scope

| Excluded | Why |
| --- | --- |
| Envio automático via WhatsApp Business Cloud API (Meta) ou Evolution API | Usuário confirmou explicitamente uso de WhatsApp em 1 clique (`wa.me`) sem conexão via API nesta etapa. |
| Login com senha / área autenticada do cliente final | Planejado para etapa futura; a Central de Entrega por token atende o período anterior ao login. |
| Anexar binário do PDF direto no e-mail transacional | Decidido usar link seguro por token na Central para evitar falhas por tamanho e proteger entregabilidade. |
| Expiração automática de tokens da Central | O cliente deve poder guardar o link para consultar seus materiais sempre que quiser. |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| PDF ou share ainda não gerado quando o astrólogo marca o checkbox no modal (inclusive mapa sem revisão salva ainda) | Gerar automaticamente sob demanda no clique de enviar (criando revisão padrão se não existir revisão salva para o PDF Natal, e criando o share da Astrocartografia/Trânsitos se ainda não existir) | Elimina o passo manual de ir exportar/compartilhar antes de enviar; se falhar a geração, retorna erro claro sem enviar link quebrado | y |
| Desmarcar um item depois de já ter enviado a Central | Oculta imediatamente o item na Central e bloqueia (`404`) tanto o download do PDF quanto o acesso direto ao link do módulo interativo | Dá controle real ao astrólogo caso tenha liberado algo por engano | y |
| Quando o astrólogo edita e exporta uma nova revisão do PDF depois de enviar a Central | O link `/pdf/natal` e `/pdf/astrocartografia` sempre serve o PDF mais recente daquele atendimento | Evita ter que reenviar um novo link toda vez que o astrólogo corrige um detalhe no texto | y |

**Open questions:** none - all resolved or logged above.

## Answers

- Q0 (WhatsApp, Central de Entrega e PDFs): "Gostei dessa central de entrega. Opção A: um link seguro por token. Muito bom. O WhatsApp me é muito bom, vamos enviar assim, não vamos fazer a conexão via API, não precisa. Vamos utilizar a central de entrega única também, né? O cliente acessa o link e lá ele consegue baixar todos os PDFs e os mapas e as leituras. Vai ser interessante que vai ter um local onde ele consegue acessar os seus serviços que ele comprou com a gente. Isso antes da gente ter o login. Uma hora a gente vai fazer um login para a pessoa. Antes disso, essa central aí de entrega ficou muito bom. E o e-mail também, mesma coisa, vamos mandar o link da central de entrega e também talvez o link de PDF, se for o caso." - criteria 1, 3, 7, 9; Out of scope (WhatsApp API, login cliente, anexo PDF).
- Q0b (Posicionamento da UI): "Gostei da opcao 1" - criteria 11.
- Q1 (Auto-geração sob demanda): "1. Automaticamente" - criteria 12; Assumptions (row 1).
- Q2 (Desmarcar item depois de enviar): "2. Sem problema, pode sumir ou bloquear." - criteria 4; Assumptions (row 2).
- Q3 (Servir versão mais recente do PDF): "3. Sim." - criteria 3, 5; Assumptions (row 3).
- Q4 (Must never adicionais): "4. Nada mais que eu me lembre." - criteria 1, 2, 3, 4, 5, 7, 8, 10 (Must never fechado).

## Differences from the source

None - the product matches the source (Opção 1 do protótipo).

## Sources

- `prototypes/entrega-cliente/index.html` (Opção 1 — Cabeçalho Global + Menu Mobile `☰` + Modal de Entrega + Central de Entrega) - binding - define o posicionamento na Opção 1, os controles do modal e a estrutura visual da Central de Entrega.
