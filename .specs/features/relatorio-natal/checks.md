# Relatório natal checks

Mutations: 3
Build: none - projeto sem comando próprio de build ou lint
Plan: `.specs/features/relatorio-natal/plan.md`

## Checks

**C1** - WHEN o astrólogo abre o app local THEN a interface SHALL mostrar campos para nome de preferência, data de nascimento, cidade/estado/país, hora local e grau de certeza, além da pergunta da pessoa. (AC 1)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_01`

**C2** - WHEN o astrólogo digita o nome ou prefixo de uma localidade THEN a busca SHALL apresentar sugestões sem distinção de caixa ou acento, identificadas por localidade, município quando aplicável, UF ou região e país. A escolha é feita pelo astrólogo. “sao paulo” → São Paulo, SP, Brasil. “Bom Jesus” → opções distintas em diferentes UFs. “Lisboa” → Lisboa, Portugal. (AC 2)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_02`

**C3** - WHEN o catálogo é preparado para a instalação THEN ele SHALL incluir uma sede pesquisável por código de município vigente na DTB e localidades pequenas do IBGE e do GeoNames sem limite mínimo de população. Conferir a correspondência de todas as sedes com a DTB e testar um distrito do IBGE e uma localidade estrangeira com menos de 500 habitantes, com rede desativada. (AC 3)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_03`

**C4** - IF a localidade estiver ausente ou o fuso sugerido estiver em dúvida THEN o app SHALL oferecer “Informar local manualmente” ou “Conferir fuso”. A entrada manual registra nome, região, país, coordenadas verificadas e fuso IANA confirmado pelo astrólogo. (AC 4)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_04`

**C5** - IF o nascimento for anterior a 1970 ou houver divergência conhecida no fuso THEN o app SHALL indicar que o horário precisa de conferência histórica antes da exportação. O astrólogo pode confirmar a regra exibida ou registrar uma correção documentada válida para o instante ou para toda a janela de nascimento. Uma janela que atravessa uma mudança de offset exige regras para os dois trechos. Um offset único informado manualmente só vale se a fonte cobrir a janela inteira. (AC 5)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_05`

**C6** - WHEN o astrólogo usa “Calcular mapa” com dados válidos THEN o app SHALL apresentar as posições calculadas e o local, o fuso IANA e a hora UTC ou janela UTC usados. São Paulo, 01/12/2018 às 12h00 → 14h00 UTC. Na mesma cidade e hora em 01/12/2020 → 15h00 UTC. (AC 6)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_06`

**C7** - IF a cidade for ambígua ou a hora local não existir ou ocorrer duas vezes THEN o app SHALL indicar o dado a corrigir e exigir a confirmação de uma opção válida antes de publicar o cálculo. (AC 7)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_07`

**C8** - WHEN a hora estiver marcada como aproximada THEN o app SHALL usar os limites informados pelo astrólogo e marcar os pontos que podem mudar de signo e os valores de ângulos ou cúspides que variam na faixa. (AC 8)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_08`

**C9** - WHEN a hora for desconhecida THEN o app SHALL avaliar todo o dia civil no fuso do nascimento, omitir Ascendente, Meio do Céu e casas, e indicar as posições cujo signo varia. A legenda indica o signo estável ou a faixa de posições. A mandala mantém o anel zodiacal e omite marcadores pontuais que dependeriam de uma hora presumida. (AC 9)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_09`

**C10** - IF Placidus não estiver disponível para o local e instante THEN o app SHALL exibir o motivo e omitir as cúspides indisponíveis. (AC 10)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_10`

**C11** - IF os arquivos necessários à Swiss Ephemeris estiverem ausentes ou o motor indicar outra fonte para um astro que requer esses arquivos THEN o app SHALL mostrar o erro de cálculo antes da exportação. (AC 11)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_11`

**C12** - WHEN um cálculo é concluído THEN o app SHALL produzir o mapa estruturado descrito em Landing com a proveniência efetiva. O signo de uma posição é decidido pela longitude antes do arredondamento visual. Uma longitude ainda abaixo de 30° permanece em Áries na mandala, na legenda e nas regras. A partir de 30° passa a Touro. (AC 12)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_12`

**C13** - WHEN o astrólogo abre a prévia do mapa THEN a primeira página SHALL seguir a [captura aprovada](captures/mandala-colorida.png), com o título alterado conforme AD-002. A roda traz 12 setores e seus glifos, com fogo em vermelho, terra em verde, ar em amarelo e água em azul. Referência: `.specs/features/relatorio-natal/captures/mandala-colorida.png`. (AC 13)
Proof: browser - alcançar o estado e salvar `.specs/features/relatorio-natal/captures/mandala-colorida.running.png`

**C14** - WHEN a pessoa consulta a legenda THEN o relatório SHALL mostrar lado a lado os glifos e os nomes em português dos 12 signos e dos pontos exibidos. As abreviações AC e MC correspondem a Ascendente e Meio do Céu. A legenda de pontos mostra as posições disponíveis e identifica o símbolo de retrogradação. (AC 14)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_14`

**C15** - WHEN todos os pontos pontuáveis estão confirmados THEN o app SHALL mostrar **22 pontos**, distribuídos entre os quatro elementos. Cada posição soma seu peso ao elemento do signo que ocupa. Peso 3 para Sol, Lua e Ascendente. Peso 2 para Mercúrio, Vênus e Marte. Peso 1 para Júpiter, Saturno, Urano, Netuno, Plutão, Meio do Céu e Nodo Norte. A prova de Maceió de 15/07/1990 às 10h30 → Fogo 5, Terra 5, Ar 6, Água 6. (AC 15)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_15`

**C16** - WHEN algum signo de posição pontuável estiver indefinido THEN o app SHALL exibir “Pontuação parcial”, os pontos confirmados e os itens pendentes. Só sem Ascendente e Meio do Céu → 18 de 22. Sem esses dois pontos e com Lua de signo incerto → 15 de 22. (AC 16)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_16`

**C17** - WHEN o signo do Nodo Norte verdadeiro estiver confirmado THEN o app SHALL usar esse mesmo signo para a posição exibida, para seu ponto de elemento e para consultar `tikun_dictionary.json`. O Nodo Sul vem da longitude oposta. Nodo Norte em Aquário → Tikun Aquário/Leão. Se a janela cruza a mudança de signo do Nodo Norte → Tikun pendente, com os signos possíveis e sem somar o ponto incerto. (AC 17)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_17`

**C18** - WHEN o astrólogo abre a edição de um mapa recém-calculado THEN o app SHALL selecionar Sol, Lua e Ascendente entre os pontos disponíveis para comentário. A edição permite incluir ou retirar blocos disponíveis, incluindo pontos adicionais e aspectos presentes no mapa. (AC 18)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_18`

**C19** - WHEN o astrólogo inclui ou retira um bloco THEN o app SHALL refletir a escolha na prévia dos comentários e manter os subtotais de elementos calculados a partir do mapa. (AC 19)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_19`

**C20** - WHEN o astrólogo edita a pergunta, o texto de Tikun ou sua resposta THEN a prévia SHALL refletir a redação registrada. A resposta é preenchida pelo astrólogo e o aplicativo funciona durante toda a sessão com a rede desativada. Nome, nascimento, pergunta e resposta ficam fora dos logs. (AC 20)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_20`

**C21** - WHEN o astrólogo usa “Revisar relatório” THEN o app SHALL exibir a sequência do PDF em português: mapa e elementos, pontos comentados, Tikun e a leitura autoral sobre a pergunta. A primeira página diz “Mapa natal de [nome da pessoa]”, usando o nome informado, com quebra de linha se necessário para preservar o nome completo. (AC 21)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_21`

**C22** - WHEN o astrólogo usa “Exportar PDF” após revisar THEN o app SHALL gerar localmente um A4 com **4 a 5 páginas**, correspondentes à revisão exibida, com glifos legíveis e texto completo. (AC 22)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_22`

**C23** - IF o conteúdo revisado ultrapassar cinco páginas THEN a prévia SHALL indicar o excesso e manter o texto disponível para edição, com a exportação liberada quando o conteúdo voltar ao limite. (AC 23)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_23`

**C24** - WHEN o astrólogo exporta uma nova revisão THEN o app SHALL manter acessível o PDF anterior e a associação de cada arquivo ao mapa e à revisão que o geraram. (AC 24)
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_ac_24`

**C25** - Duas gravações concorrentes da mesma revisão não perdem silenciosamente alterações.
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_concurrent_revision`

**C26** - Nome, nascimento, pergunta e resposta não aparecem nos logs durante cálculo, revisão ou exportação.
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_private_logs`

**C27** - Após salvar, reabrir e salvar novamente, pergunta e resposta permanecem idênticas.
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_reopen_revision`

**C28** - Uma falha ao salvar não publica revisão parcial e uma nova tentativa pode ser concluída.
Proof: `python3 -m unittest discover -s tests -p "test_acceptance.py" -k test_save_failure`

## Coverage

| Conjunto | Membro -> prova | Unproven |
| --- | --- | --- |
| Critérios do plano (24) | AC 1 C1 · AC 2 C2 · AC 3 C3 · AC 4 C4 · AC 5 C5 · AC 6 C6 · AC 7 C7 · AC 8 C8 · AC 9 C9 · AC 10 C10 · AC 11 C11 · AC 12 C12 · AC 13 C13 · AC 14 C14 · AC 15 C15 · AC 16 C16 · AC 17 C17 · AC 18 C18 · AC 19 C19 · AC 20 C20 · AC 21 C21 · AC 22 C22 · AC 23 C23 · AC 24 C24 | - |
| Motor e convenções (4) | Swiss C11 · tropical C12 · Placidus C10 · nodo verdadeiro C17 | - |
| Contrato e ciclo (4) | atendimento C1 · mapa C12 · revisão C27 · PDF C24 | - |
| Localidades (4) | sedes DTB C3 · IBGE C3 · GeoNames C3 · entrada manual C4 | - |
| Fusos (4) | 2018 C6 · 2020 C6 · inexistente C7 · ambíguo C7 | - |
| Incerteza (3) | aproximada C8 · desconhecida C9 · nodo incerto C17 | - |
| Pontuação (3) | completa C15 · 18 pontos C16 · 15 pontos C16 | - |
| Relatório (4) | seleção C18 · prévia C21 · limite C23 · versões C24 | - |

## Swept

- validation: C4, C5, C7
- failure modes: C10, C11, C28
- idempotency: C28
- authorization: n/a - aplicativo local de um único operador sem contas remotas no escopo
- concurrency: C25
- data lifecycle: C24, C27
- dependency failure: C11
- state transitions: C21, C22, C23, C28
- observability: C26

## Handoff

- **Settled mid-build:** Em 27/11/2026, o usuário decidiu manter o Nodo Norte pendente em horários incertos. O usuário autorizou renderizar a primeira página do PDF diretamente em PNG de 909 × 1287 pixels para a comparação visual, como alternativa à captura no navegador bloqueada. Escolheu “Manter ℞ nas posições” (AD-005). Autorizou corrigir o cálculo após a segunda rodada e realizar uma comparação visual independente adicional. Para um signo extremamente próximo da virada cuja transição não possa ser confirmada, aceitou mantê-lo pendente com aviso no relatório; isso não autoriza presumir como certa uma posição cuja mudança não foi detectada.
- **Dispatched:** Em 06989f8: verificador independente e verificador visual adicional, despachados para a rodada final. Worker para implementar a decisão sobre o nodo. fd0351d: verificador independente e verificador visual, rodada 1 (ambos retornaram; achados em verification.md e screens.md). 32a772d: verificador visual, rodada 2 (retornou: matches). Correção das faixas: subagente worker e novo verificador independente retornaram.
- **Boundary:** Fluxo de horário exato em `faa21ae`, conferência da DTB 2025 em `09221dc`, faixas aproximadas e desconhecidas em `14fbd7b`, provas de aceitação em `d4e329c`. `check_proofs.py` passou em 27 provas e deixou C13 pendente por ausência da captura; os testes HTTP não substituem gestos no navegador. A análise das faixas usa amostras de 60 segundos e hipótese de velocidade máxima de 40°/dia; esse limite e os extremos de casas exigem julgamento independente antes de encerrar os critérios.
- **Abandoned:** none. O catálogo real, DTB 2025 e os arquivos Swiss de 1800–2399 estão em `data/`, fora do Git. Os 5.571 códigos da DTB têm sede no catálogo.
- **Walked:** teste de aplicação via cliente Flask com hora exata e desconhecida, revisão e exportação; não substitui a navegação visual. O navegador bloqueou a abertura de `file:` pela política de URLs e proibiu contornar o bloqueio; a captura comparativa e o julgamento visual continuam pendentes.
- **Retomada:** imagem da primeira página renderizada diretamente do PDF, com autorização do usuário, em `captures/mandala-colorida.running.png`. A rodada 1 independente registrou divergências em `screens.md` e três achados em `verification.md`. Há alterações locais ainda não commitadas para as casas indisponíveis, preservação de revisão, prova do limite e parte da renderização; C5, C10 e C23 passaram isoladamente. A imagem foi regenerada após essas alterações, mas ainda não foi julgada na rodada 2 e os signos continuam com aparência de emoji no PDF. Faltam corrigir e provar todos os achados, fazer o commit, regenerar a imagem no HEAD e concluir a rodada 2 e os gates com mutações.
- **Continuação:** os glifos usam contornos da fonte incorporada; círculos, legenda e exemplo fictício foram ajustados. A rodada 2 ainda precisa julgar a imagem. A revisão adicional reproduziu falso pendente próximo da virada de Peixes em 20/03/2024: a margem foi reduzida ao meio passo e o caso passou, mas a hipótese contínua de 40°/dia permanece sem prova e extremos de casas continuam amostrados; avisos explícitos foram adicionados. Não declarar encerrado enquanto essas garantias e os gates estiverem pendentes.
- **Verificação em 32a772d:** rodada 2 visual `matches`; 28 provas e 3 mutações passaram. Três achados foram corrigidos; continua aberto o achado geral sobre detecção de bordas, junto à ausência de garantia contínua para os extremos de casas. A documentação da Swiss também informa descontinuidades no nodo verdadeiro com os arquivos lunares comprimidos; velocidade limitada entre amostras não basta para provar ausência de mudança.
- **Retomada posterior:** o worker adicionou refinamento adaptativo e ordenação por janela; a revisão independente confirmou que o risco de falsa certeza do nodo permanece sem demonstração de um caso real. A escolha do usuário entre manter o nodo pendente, aceitar o risco com aviso ou investigar a garantia está pendente. A representação por mínimo/máximo pode abranger o espaço entre janelas separadas. A suíte configurada com `SWISS_EPHEMERIS_PATH=data/ephe` passou com 63 testes; as alterações desta retomada ainda não foram commitadas nem submetidas à comparação visual adicional.
- **Estado atual:** o refinamento foi commitado em `e616d81`; a comparação visual adicional ainda não ocorreu. `proofs.md` está não rastreado e foi gerado em `7eb8520`, portanto precisa ser refeito no HEAD final. A decisão sobre o risco do nodo segue pendente; não presumir aceite de confirmação possivelmente incorreta. Depois da escolha, implementar o tratamento correspondente, realizar a comparação visual adicional autorizada, rodar as provas e mutações e concluir o gate. Os registros anteriores sobre alterações não commitadas e a rodada 2 pendente são históricos.

- **Conclusão da rodada:** Em 06989f8, o tratamento conservador foi implementado. Em 1f8c570, a prova C17 foi reforçada e os fundos dos elementos corrigidos; a comparação visual independente passou. A suíte passou com 65 testes e a execução das provas em 1f8c570 passou 28 verificações e 4 mutações. Os limites de amostragem dos demais astros e dos extremos das casas continuam avisados e não foram demonstrados como garantias contínuas.
