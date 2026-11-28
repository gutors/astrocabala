# Preparação dos dados locais

O aplicativo ainda está em construção. O script de catálogo recebe arquivos já baixados, para que a importação e a busca possam rodar sem rede. Ele não substitui a conferência histórica do fuso pelo astrólogo.

Fontes usadas pelo importador:

- [Localidades do Brasil, IBGE — GeoPackage nacional](https://geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/localidades/Localidades_do_Brasil/2022/Localidades_Brasil_gpkg.zip).
- [Lista de municípios do IBGE](https://servicodados.ibge.gov.br/api/v1/localidades/municipios) e [Divisão Territorial Brasileira 2025](https://geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/divisao_territorial/2025/DTB_2025.zip).
- [GeoNames, arquivos allCountries.zip, countryInfo.txt e admin1CodesASCII.txt](https://download.geonames.org/export/dump/). Dados GeoNames são disponibilizados sob [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); a atribuição ao GeoNames deve acompanhar as distribuições que os utilizem.
- Limites geográficos dos fusos: `timezonefinder` 8.1.0. Regras de horário: `tzdata` 2025.2. O fuso obtido por coordenadas é uma sugestão e pode exigir revisão histórica.
- Mapas vetoriais offline (Astrocartografia): [Natural Earth 110m e 50m Admin 0 Countries](https://www.naturalearthdata.com/) (`ne_110m_admin_0_countries.geojson` e `ne_50m_admin_0_countries.geojson`, Domínio Público / CC0). Gerar os JSONs simplificados em `data/maps/` com:

```sh
.venv/bin/python scripts/build_maps.py \
  --input-110m data/sources/ne_110m_admin_0_countries.geojson \
  --input-50m data/sources/ne_50m_admin_0_countries.geojson \
  --output-dir data/maps
```

No carregamento offline, o mapa-múndi usa `data/maps/world_110m.json` e os recortes regionais usam `data/maps/world_50m.json`, com fallback automático para `data/maps/world_110m.json` se `world_50m.json` estiver ausente; se ambos faltarem, a renderização falha indicando `scripts/build_maps.py`.

Depois de instalar `requirements.txt`, extrair o GeoPackage do IBGE e obter os arquivos acima, gerar o índice:

```sh
.venv/bin/python scripts/build_catalog.py \
  --ibge data/sources/ibge-localidades-2022.gpkg \
  --municipalities data/sources/ibge-municipios.json \
  --dtb data/sources/DTB_2025.zip \
  --geonames data/sources/geonames-allCountries.zip \
  --countries data/sources/geonames-countryInfo.txt \
  --admin data/sources/geonames-admin1CodesASCII.txt \
  --output data/catalog.sqlite
```

O importador registra os hashes das fontes e só substitui o catálogo anterior após concluir a importação e a conferência de unicidade das sedes. A pasta `data/` é local e não é incluída no Git. Para os testes do motor, instale também os arquivos oficiais Swiss `sepl_18.se1` e `semo_18.se1` em `data/ephe` e execute `SWISS_EPHEMERIS_PATH=data/ephe .venv/bin/python -m unittest discover -s tests -v`. Outras datas podem exigir arquivos Swiss adicionais; a aplicação deve interromper o cálculo se eles faltarem.

Para abrir a versão em desenvolvimento no próprio computador, execute `.venv/bin/python -m portal.app` e acesse `http://127.0.0.1:8765`. A aplicação ainda precisa de conferência visual e validação independente antes de ser considerada concluída.

Nas faixas de nascimento, o cálculo atual avalia posições a cada 60 segundos e usa uma margem conservadora junto aos limites de signo. O limite de velocidade de 40°/dia usado nessa margem é uma hipótese da implementação que ainda precisa de validação independente; as faixas de ângulos e cúspides são os extremos amostrados, não extremos contínuos demonstrados.
