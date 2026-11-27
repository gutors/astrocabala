# Relatório natal verification

**Verdict**: PASS
**Mutations**: 4 - C15, C23, C9 e C17; todas detectadas
**Proofs**: `proofs.md` no HEAD final
**Verifier**: independent sub-agent (author != verifier)

**Histórico**: em 32a772d, 28 provas passaram e as 3 mutações foram detectadas. O refinamento posterior reduz falsos pendentes; a garantia contínua permanece limitada conforme os avisos abaixo.

## Findings

| Finding | Evidence | Fix | Closed |
| --- | --- | --- | --- |
| Um mapa exato com Placidus indisponível não pode ser revisado nem exportado. | Para Tromsø (69,65 N, 18,96 E), 01/01/2000 12h, `calculate_exact` devolve casas nulas e aviso; `first_page` lança `ValueError` em `portal/wheel.py:24`. C10 testa só o cálculo, não a revisão. | Renderizar mandala e relatório sem cúspides indisponíveis e provar o fluxo completo em latitude polar. | 32a772d — C10 |
| Confirmar o fuso depois de escrever uma revisão deixa o texto no mapa antigo, impedido de exportação. | Via cliente HTTP: nascimento em 1960, salvar resposta e confirmar IANA redireciona de `/mapas/1` para `/mapas/2`; a resposta não aparece no novo mapa. `portal/app.py:194` salva novo mapa sem levar a revisão. | Preservar a revisão ao confirmar ou corrigir fuso e testar retomada e exportação da leitura. | 32a772d — C5 |
| Uma faixa inteiramente em um signo pode ser marcada como incerta, retirando pontos confirmados. | Em 20/03/2024, 02:30–02:35 UTC, coordenadas 0/0, o Sol percorre 359,9748837°–359,9783333°, permanecendo em Peixes, mas `portal/window.py:50` inclui Áries pela margem fixa e retorna signo indefinido. | Determinar se a borda é efetivamente alcançada e testar faixas curtas próximas à virada, inclusive sem cruzamento. | e616d81 — refinamento e testes; posição extremamente próxima pode permanecer pendente, conforme decisão do usuário. |
| A prova do limite de páginas não verifica a barreira no servidor de exportação. | Mutação em `portal/pdf.py:45` permitindo seis páginas sobreviveu a `test_ac_23`; o teste verifica somente o botão na interface. | Gerar revisão de seis páginas e verificar que uma requisição direta de exportação é recusada. | 32a772d — C23 |

## Exemplos independentes e execução

- 359,999999° e 360° produzem Peixes e Áries, respectivamente.
- Em São Paulo, 17/02/2018 às 23h30 retorna duas opções UTC distintas (01h30 e 02h30).
- Teste adicional em Tromsø confirmou a falha de relatório acima.
- Mutações e `check_proofs.py` rodaram em cópia isolada em `/private/tmp/relatorio-verificacao`, com os mesmos dados e `.venv` apontados para a árvore real; 27 provas passaram, C13 não foi julgado pelo verificador mecânico e a cópia não possui HEAD Git. A prova visual é independente.

## Limites da amostragem

- A margem para astros assume velocidade máxima contínua de 40°/dia, mas o código apenas testa velocidade nos instantes amostrados; isso não prova o limite entre eles. Sem uma garantia independente para todo o domínio suportado, não há prova de que toda passagem por signo será detectada.
- As faixas de casas e ângulos registram somente mínimo e máximo das amostras, sem margem para extremos intermediários nem prova de monotonicidade. Não foi encontrado um contraexemplo de extremo interior; portanto isso é uma lacuna de garantia, não uma falha demonstrada. Em 21/06/2000 às 00:02 UTC e latitude 66,55°, Swiss informou velocidade do Ascendente de aproximadamente 674.467°/dia, ilustrando a necessidade de tratar ângulos separadamente.
- A [documentação oficial da Swiss Ephemeris](https://www.astro.com/swisseph/swisseph.htm) relata pequenas descontinuidades no nodo verdadeiro ao usar arquivos lunares comprimidos `semo*.se1`. Assim, um limite de velocidade isolado não demonstra, por si só, um limite de variação em todo intervalo.
- Após 32a772d, o exemplo original deixou de gerar falso pendente, mas ele persiste para 20/03/2024 02:55–03:00 UTC, latitude/longitude 0/0: o Sol passa de 359,9921319° a 359,9955815° e a resposta continua indicando Áries e Peixes como possíveis.

## Revisão independente em 06989f8

Dois exemplos de horários incertos com signo amostrado único mantiveram os nodos pendentes; um horário exato confirmou o signo. A prova C17 cobria apenas uma janela com mudança observada: foi acrescentada uma janela com signo amostrado único e uma mutação específica.

A comparação visual adicional encontrou fundos ausentes nos quadros dos elementos, corrigidos em 1f8c570; a nova comparação independente passou. A prova C17 foi reforçada no mesmo commit.
