# Energia de fixtures pytest em 137 projetos candidatos

**71 projetos completaram duas medições cada. Em 4.273 definições de fixtures próprias, conseguimos relacionar a mesma definição da Fase 1 a uma linha de energia nas duas repetições.** O estudo estima energia com CodeCarbon em modo `cpu_load`. Os valores dependem do ambiente, da carga e da duração dos eventos.

## Da triagem à medição

| Etapa | Quantidade | Interpretação |
|---|---:|---|
| Projetos auditados na Fase 1 | 417 | População examinada |
| Candidatos com fixtures próprias elegíveis | 137 | 10.691 definições utilizáveis na triagem |
| Projetos medidos | 71 | 142 repetições utilizáveis, duas por projeto |
| Projetos excluídos na campanha energética | 66 | 41 no baseline, 19 na medição, 5 na instalação e 1 exclusão manual |
| Projetos com correspondência completa para análise agregada | 36 | 72 repetições em RQ1; os demais 35 medidos têm correspondência parcial |

A cobertura foi **4.273/4.645 (92,0%)** entre as fixtures utilizáveis dos projetos medidos e **4.273/10.691 (40,0%)** entre as dos candidatos. A diferença reflete principalmente os projetos excluídos antes de completar a medição. [Auditoria da seleção](data/eligibility_audit_portable.csv) · [Exclusões](data/exclusion_funnel.csv)

## Quanto da energia estimada ocorreu em setup e teardown?

Nos 36 projetos com correspondência completa, a mediana da parcela de energia atribuída às fases de setup e teardown foi **18,9%**, com quartis de **6,0% e 29,7%**. Calculamos a porcentagem média das duas repetições de cada projeto e demos o mesmo peso aos projetos. Essas fases incluem trabalho do pytest e dos plugins. [Fases por repetição](data/rq1_all.csv)

## Quão próximas foram as estimativas por fixture?

Para cada par projeto–definição, comparamos a energia total do ciclo de vida nas duas repetições. A diferença absoluta dividida pela média do par teve mediana de **8,3%**. **871 das 4.273 definições (20,4%)** apresentaram diferença superior a 50%. As 8.546 linhas representam duas observações por definição. A duração e o número de ativações merecem atenção ao interpretar eventos mais curtos que o intervalo de amostragem. [Fixtures por repetição](data/rq2_fixtures_all.csv)

## Limitação identificada na auditoria

O Cookiecutter apresenta cerca de **48.322 kWh em aproximadamente nove segundos** nas duas repetições. Sua tabela de revisão registra uma duração de setup incompatível com o tempo de parede. A causa requer inspeção dos eventos brutos. A amostra principal de RQ1 já exclui esse projeto pela regra de correspondência. A análise por fixture inclui correspondências individuais em projetos parciais; rankings e totais absolutos de energia exigem auditoria de plausibilidade. [Agregados em revisão](data/rq1_review.csv) · [Qualidade por repetição](data/runs.csv)

## Como conferir em um clone

A partir da raiz do repositório, use Python 3 e GNU sha256sum:

```bash
(cd publication/energy-137/data && sha256sum --check SHA256SUMS)
python3 publication/energy-137/summary.py
```

O arquivo `data/provenance.json` identifica por hash os insumos originais da seleção. `data/SHA256SUMS` identifica os arquivos desta publicação. A exportação remove as colunas livres `failure_message` e `message`, que podem conter caminhos locais e trechos de logs. As categorias de erro, métricas e tabelas de revisão foram preservadas.

Para reproduzir a exportação a partir dos dois diretórios originais, forneça um destino novo:

```bash
python3 scripts/export_energy_results.py \
  results/energy-137-final-20261129.QhRY8E \
  results/phase1-eligibility-own-fixtures-20261123 \
  /tmp/energy-137-publication
```

Os arquivos `*_scopes_*` agregam por escopo e repetição. `projects_status.csv` contém o estado final por projeto, `selection_comparison.csv` descreve os grupos e `energy_candidates.csv` fixa os commits da campanha. Para reproduzir o protocolo de execução consulte a [ligação entre triagem e medição](../../docs/research/PHASE1_ENERGY_LINK.md).
