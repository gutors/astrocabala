# Primeira entrega do Portal de Autoconhecimento

**Approved**: 2026-11-26 - user: "Eu acho que tá bom, vamos, vamos fechar esse plano aí pra gente fazer depois."

> Implementar depois com **tlc-implement**. O aceite da mandala está registrado em AD-002. Os padrões operacionais escolhidos para o piloto estão em Assumptions.

## Problem

O astrólogo precisa reunir dados de nascimento, conferir o mapa e escrever uma resposta pessoal em um relatório que faça sentido para alguém sem familiaridade com astrologia. Hoje o projeto tem dicionários e uma prova de mandala, e o fluxo de atendimento ainda não existe.

Na primeira entrega, o astrólogo informa os dados no próprio computador, confere o mapa e o Tikun, escolhe os pontos a comentar, escreve sua leitura e exporta o relatório revisado em PDF.

## Shape

Reutilizar `signs_dictionary.json` e `tikun_dictionary.json`. Conversão de fuso, classificação de signos, pontuação e consulta do Tikun ficam em código testável, acessível pelo mesmo fluxo usado na interface.

1. Entrada de atendimento (new) confirma nome, data, hora local ou grau de certeza, cidade e pergunta, e resolve coordenadas no catálogo local (door 4) e aplica o fuso histórico.
2. Cálculo natal (door 1) usa a hora UTC ou a janela local validada para produzir o mapa em formato próprio (door 2).
3. Leitura cabalística (new) usa o mapa e os dicionários (exists) para obter elementos e Tikun.
4. Edição do relatório (new) reúne mapa, mandala SVG, blocos selecionados e texto escrito pelo astrólogo.
5. Prévia e exportação (new) exibem a revisão atual e geram o PDF local associado a essa revisão e ao mapa.

```mermaid
flowchart LR
    A["1. Entrada de atendimento (new)"] --> B["2. Cálculo natal (door 1)"]
    G["Catálogo de localidades (door 4)"] --> A
    B --> C["3. Leitura cabalística (new)"]
    D["Dicionários (exists)"] --> C
    B --> E["4. Edição do relatório (new)"]
    C --> E
    E --> F["5. Prévia e exportação (new)"]
```

**Changes underneath**

| Frente | Mudança |
| --- | --- |
| Domínio | O Nodo Norte verdadeiro do mapa alimenta o Tikun e a pontuação. |
| Dados armazenados | O piloto cria registros locais. Os dicionários atuais são arquivos de referência e dispensam migração. |
| Leitores | Edição, mandala e PDF usam o mesmo mapa. O futuro portal poderá ler o mapa e o PDF aprovado. |

```mermaid
erDiagram
    ATENDIMENTO ||--o{ MAPA_NATAL : calcula
    MAPA_NATAL ||--o{ REVISAO_RELATORIO : fundamenta
    REVISAO_RELATORIO ||--o{ PDF : exporta
```

New: atendimento, mapa natal versionado, revisão do relatório e PDF associado. Cada PDF referencia a revisão que o gerou e o mapa usado por ela.

```mermaid
stateDiagram-v2
    [*] --> Dados
    Dados --> Calculando : Calcular mapa
    Calculando --> Dados : falha corrigível
    Calculando --> Edicao : mapa completo ou parcial
    Edicao --> Dados : Editar dados de nascimento
    Edicao --> Previa : Revisar relatório
    Previa --> Edicao : Voltar à edição
    Previa --> Exportado : Exportar PDF
    Exportado --> Edicao : editar nova revisão
```

## Surface

None - a interface roda no navegador local do astrólogo. O PDF A4 é o arquivo de entrega à pessoa atendida.

## Landing

| Decisão | Formato adotado | Consequência |
| --- | --- | --- |
| Motor e convenções | Swiss Ephemeris via `pysweph`, posições geocêntricas, tropical, Placidus, `TRUE_NODE`. A janela de nascimento e a fonte efetiva dos dados acompanham o cálculo. | As convenções ficam explícitas para reproduzir o mapa e comparar com o Astro.com. |
| Contrato do mapa | JSON próprio com versão do esquema, data e hora locais ou intervalo, fuso IANA, UTC ou janela UTC, coordenadas, fonte e versão da localidade e das regras de fuso, posições em graus, signo, direção, casas, ângulos, nodos, aspectos, avisos, convenções e versões do motor e dos dados. IDs estáveis para pontos e signos. Nome, pergunta e leitura ficam no atendimento ou no relatório. | Mandala, PDF, regras cabalísticas e futuros leitores recebem o mesmo mapa. Posições, casas ou ângulos indisponíveis são representados explicitamente. |
| Mandala e relatório | Adaptar o JSON ao `ephemvis` para gerar SVG. O relatório usa modelo autoral em português. A exportação guarda o PDF com a identificação do mapa e da revisão do relatório e do modelo. | Um PDF já exportado continua associado ao cálculo que o originou. Uma edição gera uma nova revisão. |
| Catálogo geográfico e fusos | Importar o arquivo nacional de Localidades do Brasil do IBGE, incluindo sedes municipais, distritos e demais localidades disponíveis. Conferir as sedes contra a edição vigente da Divisão Territorial Brasileira e complementar lacunas com coordenadas verificadas. Importar as localidades habitadas do extrato mundial do GeoNames para fora do Brasil, sem corte por população e com atribuição CC BY 4.0. Para o IBGE, entradas manuais e resultados do GeoNames sem ID IANA válido, pré-associar ou sugerir o fuso IANA a partir das coordenadas com a base completa de limites de fusos. Para GeoNames, usar o ID IANA do registro quando válido. Converter a hora local com uma versão identificada da base IANA. | A busca funciona sem rede. Uma atualização do catálogo preserva as coordenadas e o fuso já usados nos mapas salvos. |
| Renderização local | Usar WeasyPrint 66 para paginar HTML A4 e gerar o PDF; bloquear acesso a URLs externas na renderização. Rejeitar a alternativa de impressão dependente de uma sessão manual do navegador. | Prévia e exportação compartilham o conteúdo, e o total de páginas pode ser verificado antes de salvar o PDF. |
| Interface local | Servidor Flask acessível somente pelo endereço de loopback, com armazenamento SQLite local. Rejeitar uma interface exposta na rede. | O astrólogo opera no navegador sem publicar os dados de atendimento. |

## Criteria

### S1: Calcular e conferir o mapa natal (P1)

**Acceptance Criteria**

1. WHEN o astrólogo abre o app local THEN a interface SHALL mostrar campos para nome de preferência, data de nascimento, cidade/estado/país, hora local e grau de certeza, além da pergunta da pessoa.
2. WHEN o astrólogo digita o nome ou prefixo de uma localidade THEN a busca SHALL apresentar sugestões sem distinção de caixa ou acento, identificadas por localidade, município quando aplicável, UF ou região e país. A escolha é feita pelo astrólogo.
   - “sao paulo” → São Paulo, SP, Brasil. “Bom Jesus” → opções distintas em diferentes UFs. “Lisboa” → Lisboa, Portugal.
3. WHEN o catálogo é preparado para a instalação THEN ele SHALL incluir uma sede pesquisável por código de município vigente na DTB e localidades pequenas do IBGE e do GeoNames sem limite mínimo de população.
   - Conferir a correspondência de todas as sedes com a DTB e testar um distrito do IBGE e uma localidade estrangeira com menos de 500 habitantes, com rede desativada.
4. IF a localidade estiver ausente ou o fuso sugerido estiver em dúvida THEN o app SHALL oferecer “Informar local manualmente” ou “Conferir fuso”. A entrada manual registra nome, região, país, coordenadas verificadas e fuso IANA confirmado pelo astrólogo.
5. IF o nascimento for anterior a 1970 ou houver divergência conhecida no fuso THEN o app SHALL indicar que o horário precisa de conferência histórica antes da exportação. O astrólogo pode confirmar a regra exibida ou registrar uma correção documentada válida para o instante ou para toda a janela de nascimento.
   - Uma janela que atravessa uma mudança de offset exige regras para os dois trechos. Um offset único informado manualmente só vale se a fonte cobrir a janela inteira.
6. WHEN o astrólogo usa “Calcular mapa” com dados válidos THEN o app SHALL apresentar as posições calculadas e o local, o fuso IANA e a hora UTC ou janela UTC usados.
   - São Paulo, 01/12/2018 às 12h00 → 14h00 UTC. Na mesma cidade e hora em 01/12/2020 → 15h00 UTC.
7. IF a cidade for ambígua ou a hora local não existir ou ocorrer duas vezes THEN o app SHALL indicar o dado a corrigir e exigir a confirmação de uma opção válida antes de publicar o cálculo.
8. WHEN a hora estiver marcada como aproximada THEN o app SHALL usar os limites informados pelo astrólogo e marcar os pontos que podem mudar de signo e os valores de ângulos ou cúspides que variam na faixa.
9. WHEN a hora for desconhecida THEN o app SHALL avaliar todo o dia civil no fuso do nascimento, omitir Ascendente, Meio do Céu e casas, e indicar as posições cujo signo varia. A legenda indica o signo estável ou a faixa de posições. A mandala mantém o anel zodiacal e omite marcadores pontuais que dependeriam de uma hora presumida.
10. IF Placidus não estiver disponível para o local e instante THEN o app SHALL exibir o motivo e omitir as cúspides indisponíveis.
11. IF os arquivos necessários à Swiss Ephemeris estiverem ausentes ou o motor indicar outra fonte para um astro que requer esses arquivos THEN o app SHALL mostrar o erro de cálculo antes da exportação.
12. WHEN um cálculo é concluído THEN o app SHALL produzir o mapa estruturado descrito em Landing com a proveniência efetiva. O signo de uma posição é decidido pela longitude antes do arredondamento visual.
   - Uma longitude ainda abaixo de 30° permanece em Áries na mandala, na legenda e nas regras. A partir de 30° passa a Touro.

### S2: Ler a mandala, a pontuação e o Tikun (P1)

**Acceptance Criteria**

13. WHEN o astrólogo abre a prévia do mapa THEN a primeira página SHALL seguir a [captura aprovada](captures/mandala-colorida.png), com o título alterado conforme AD-002. A roda traz 12 setores e seus glifos, com fogo em vermelho, terra em verde, ar em amarelo e água em azul.
14. WHEN a pessoa consulta a legenda THEN o relatório SHALL mostrar lado a lado os glifos e os nomes em português dos 12 signos e dos pontos exibidos. As abreviações AC e MC correspondem a Ascendente e Meio do Céu. A legenda de pontos mostra as posições disponíveis e identifica o símbolo de retrogradação.
15. WHEN todos os pontos pontuáveis estão confirmados THEN o app SHALL mostrar **22 pontos**, distribuídos entre os quatro elementos. Cada posição soma seu peso ao elemento do signo que ocupa.
    - Peso 3 para Sol, Lua e Ascendente. Peso 2 para Mercúrio, Vênus e Marte. Peso 1 para Júpiter, Saturno, Urano, Netuno, Plutão, Meio do Céu e Nodo Norte.
    - A prova de Maceió de 15/07/1990 às 10h30 → Fogo 5, Terra 5, Ar 6, Água 6.
16. WHEN algum signo de posição pontuável estiver indefinido THEN o app SHALL exibir “Pontuação parcial”, os pontos confirmados e os itens pendentes.
    - Só sem Ascendente e Meio do Céu → 18 de 22. Sem esses dois pontos e com Lua de signo incerto → 15 de 22.
17. WHEN o signo do Nodo Norte verdadeiro estiver confirmado THEN o app SHALL usar esse mesmo signo para a posição exibida, para seu ponto de elemento e para consultar `tikun_dictionary.json`. O Nodo Sul vem da longitude oposta.
    - Nodo Norte em Aquário → Tikun Aquário/Leão. Se a janela cruza a mudança de signo do Nodo Norte → Tikun pendente, com os signos possíveis e sem somar o ponto incerto.

### S3: Escrever, revisar e exportar o relatório (P1)

**Acceptance Criteria**

18. WHEN o astrólogo abre a edição de um mapa recém-calculado THEN o app SHALL selecionar Sol, Lua e Ascendente entre os pontos disponíveis para comentário. A edição permite incluir ou retirar blocos disponíveis, incluindo pontos adicionais e aspectos presentes no mapa.
19. WHEN o astrólogo inclui ou retira um bloco THEN o app SHALL refletir a escolha na prévia dos comentários e manter os subtotais de elementos calculados a partir do mapa.
20. WHEN o astrólogo edita a pergunta, o texto de Tikun ou sua resposta THEN a prévia SHALL refletir a redação registrada. A resposta é preenchida pelo astrólogo e o aplicativo funciona durante toda a sessão com a rede desativada. Nome, nascimento, pergunta e resposta ficam fora dos logs.
21. WHEN o astrólogo usa “Revisar relatório” THEN o app SHALL exibir a sequência do PDF em português: mapa e elementos, pontos comentados, Tikun e a leitura autoral sobre a pergunta. A primeira página diz “Mapa natal de [nome da pessoa]”, usando o nome informado, com quebra de linha se necessário para preservar o nome completo.
22. WHEN o astrólogo usa “Exportar PDF” após revisar THEN o app SHALL gerar localmente um A4 com **4 a 5 páginas**, correspondentes à revisão exibida, com glifos legíveis e texto completo.
23. IF o conteúdo revisado ultrapassar cinco páginas THEN a prévia SHALL indicar o excesso e manter o texto disponível para edição, com a exportação liberada quando o conteúdo voltar ao limite.
24. WHEN o astrólogo exporta uma nova revisão THEN o app SHALL manter acessível o PDF anterior e a associação de cada arquivo ao mapa e à revisão que o geraram.

## Out of scope

| Excluído | Motivo |
| --- | --- |
| Portal para clientes, login, implantação pública e cobrança | O piloto é um app interno local. A escolha de tecnologia do portal fica para a próxima etapa. |
| PWA, trânsitos, luas novas, calendário cabalístico e notificações | Etapa posterior que poderá reaproveitar o mapa natal. |
| Geração de resposta com IA e envio automático | A leitura é escrita pelo astrólogo, que exporta o PDF após revisar. |
| Árvore da Vida e 72 nomes | Os dicionários ficam disponíveis para um relatório futuro. |

## Assumptions

| Ponto | Padrão adotado | Motivo | Confirmed? |
| --- | --- | --- | --- |
| Hora aproximada | O astrólogo informa início e fim da faixa | A incerteza vem do relato da pessoa. | n |
| Aspectos | Usar a convenção versionada da prova entre os dez astros e os dois nodos. Conjunção 8°, sextil 6°, quadratura 7°, trígono 8° e oposição 8° como orbes máximos, sem bônus de luminárias | Preserva a referência visual e permite comparar as posições com as opções equivalentes no Astro.com. | n |
| Armazenamento | Rascunhos, revisões e PDFs ficam no computador do astrólogo | Permite retomar a edição e rastrear o PDF remetido. | n |
| Limite de páginas | Avisar na prévia quando o conteúdo exceder cinco páginas e permitir editar | Preserva o formato acordado e a autoria do texto. | n |

**Open questions:** none.

Na conferência após a implementação, o astrólogo usará seus mapas no Astro.com com as mesmas convenções. Os casos prioritários são fuso histórico, hora incerta, virada de signo ou de nodo e soma de 22 pontos com mudança na seleção de comentários. Conferir também a prévia e o PDF final com texto longo, acentos e glifos. Antes de disponibilizar cálculo a clientes, revisar os termos de licença aplicáveis ao modo de distribuição escolhido.

## Differences from the source

| Na prova visual | No relatório | Confirmação |
| --- | --- | --- |
| “Mapa natal” | “Mapa natal de [nome da pessoa]” | y - AD-002 |
| Posições sem indicador individual de retrogradação | ℞ junto às posições retrógradas | y - AD-005 |

## Sources

- ![Mandala colorida e legendas aprovadas](captures/mandala-colorida.png) - binding - composição da primeira página, cores, legendas e referência de impressão.
- [PDF aprovado da mandala](../../../output/pdf/mandala-colorida.pdf) - prova visual A4.
- [Estrutura do relatório](../../../pesquisa-relatorio-astrologia-cabalistica.md) - conteúdo e sequência do relatório.
- [Fluxo e roteiro de conferência](../../../pesquisa-automacao-mapa-cabalistico.md) - dados, pontuação e casos de referência.
- [Motores e arquitetura](../../../pesquisa-motores-mapa-cabalistico.md) - origem das decisões técnicas e condições para um portal futuro.
- [Astrodienst, estilos de mapa](https://www.astro.com/faq/fq_fh_owstyle_e.htm?lang=n&nhor=15) - convenção do Nodo Norte verdadeiro em Web default.
- [IBGE, Localidades do Brasil](https://www.ibge.gov.br/estatisticas/sociais/educacao/27385-localidades.html) e [Divisão Territorial Brasileira](https://www.ibge.gov.br/geociencias/organizacao-do-territorio/divisao-regional/23701-divisao-territorial) - localização e conferência das sedes brasileiras.
- [GeoNames, dados e licença](https://download.geonames.org/export/dump/readme.txt) - localidades do exterior.
- [TimezoneFinder](https://timezonefinder.readthedocs.io/en/latest/) e [IANA, escopo e precisão histórica](https://data.iana.org/time-zones/theory.html) - associação geográfica e conversão civil.
- [Atlas do Astrodienst](https://www.astro.com/atlas) - referência para conferência manual de localidades e horários.
