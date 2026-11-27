# Project state

## Decisions

| ID | Decision | Rationale | Status | Date |
| --- | --- | --- | --- | --- |
| AD-001 | Calcular com Swiss Ephemeris via `pysweph`, zodíaco tropical, casas Placidus e Nodo Norte verdadeiro. | O usuário aprovou Swiss e pediu tropical, Placidus e o nodo padrão do Astrodienst. A referência usada é o estilo Web default do Astro.com. | active | 2026-11-26 |
| AD-002 | Usar a mandala colorida de `ephemvis` aprovada, com o título “Mapa natal de [nome da pessoa]”. | À vista da prova intitulada “Mapa natal”, o usuário aprovou o desenho e pediu “tem que botar depois, né, D e o nome da pessoa”. | active | 2026-11-26 |
| AD-003 | Produzir um mapa natal versionado em formato próprio, separado dos dados de atendimento e do desenho. | O portal futuro precisa ler o mapa salvo e reaproveitar o cálculo para trânsitos. | active | 2026-11-26 |
| AD-004 | Preparar um catálogo local com IBGE para o Brasil e GeoNames para o exterior. Usar regras IANA versionadas e registrar correções históricas quando necessárias. | O piloto precisa atender nascimentos em localidades pequenas do Brasil e no exterior com busca por nome, sem depender de um cadastro curto. | active | 2026-11-26 |
| AD-005 | Manter ℞ junto às posições retrógradas na legenda do relatório. | Ao comparar a referência sem ℞ nas posições com o critério de retrogradação, o usuário escolheu “Manter ℞ nas posições”. | active | 2026-11-26 |
| AD-006 | Manter pendente, com aviso no relatório, um signo extremamente próximo da virada quando não for possível confirmar se ela ocorreu. | O usuário aceitou a cautela para não atribuir pontos sem confirmação. | active | 2026-11-27 |
