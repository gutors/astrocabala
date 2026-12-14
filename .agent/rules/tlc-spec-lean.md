---
trigger: always_on
description: Critérios para decidir automaticamente quando usar a skill tlc-spec-lean ou seguir o fluxo direto de desenvolvimento.
---

# Uso Proativo da Skill `tlc-spec-lean`

Utilize a skill `tlc-spec-lean` automaticamente (mesmo que o usuário não a cite) quando a tarefa apresentar **qualquer um** dos critérios abaixo:

- **Decisões de produto em aberto:** feature nova com regras de negócio ambíguas ou casos de borda ainda não definidos.
- **Decisões irreversíveis (*one-way doors*):** alterações de schema/migrações de banco de dados, políticas RLS/autenticação, contratos públicos de API, fluxos financeiros/pagamentos ou operações destrutivas de dados.
- **Integrações externas:** mudanças que dependem de escrita ou comportamento de serviços/APIs de terceiros ou webhooks.
- **Fidelidade visual vinculante:** o pedido acompanha capturas, frames ou telas de referência que precisam ser seguidos fielmente.
- **Escopo multi-camada:** features novas que atravessam várias camadas (ex.: > 3–4 arquivos entre banco/domínio/API/UI), onde fatiamento vertical (*slice by slice*) e revisão por sub-agente independente reduzem risco de regressão.

## Quando NÃO utilizar (seguir fluxo direto)

- Correções de bugs, ajustes visuais pontuais ou refatorações locais.
- Mudanças pequenas (até ~3–4 arquivos) com requisitos claros e sem *one-way doors*.
- Perguntas, investigações exploratórias ou tarefas que já trazem um checklist fechado de execução.

## Em casos limítrofes

- Se houver dúvida se a tarefa justifica o fluxo completo da `tlc-spec-lean`, prefira iniciar com uma pergunta curta de alinhamento ou informar brevemente por que escolheu o fluxo direto vs. a skill.
