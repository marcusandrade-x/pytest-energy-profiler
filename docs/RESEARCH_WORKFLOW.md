# Fluxo e organização da pesquisa

## Etapas e estado

1. **Inventário estático:** `input_data/mined_projects.csv` e catálogo AST;
   os números de testes e fixtures são estimativas estáticas, não uma coleta pytest.
2. **Fase 1:** triagem com commits fixados, duas coletas, controles de isolamento
   e execuções para observar fixtures. A varredura e as duas recuperações foram
   concluídas nas campanhas de 417, 108 e 24 projetos. Os relatórios mantêm os
   resultados e as falhas; não os sobrescreva ao consolidar.
3. **Elegibilidade:** a análise preliminar selecionou 161 projetos. A seleção final restringiu N e U às fixtures próprias e fixou 137 candidatos. O manifesto identifica os commits usados.
4. **Inventário dinâmico independente:** `scripts/dynamic_inventory.py` coleta
   itens de teste e fixtures registradas pelo pytest no ambiente escolhido.
   Definições registradas, observadas, utilizáveis e medidas são conjuntos distintos.
5. **Medição:** o piloto validou a correspondência com a Fase 1 em dois projetos. A campanha energética em `cpu_load` terminou com 71 projetos medidos e 66 excluídos. A calibração caracteriza cargas curtas de CPU; a revisão de plausibilidade dos valores absolutos permanece aberta. [Resultados e dados da campanha](../publication/energy-137/README.md)

## Onde guardar dados

`/tmp` serve a trabalho descartável e pode ser apagado automaticamente ou estar
em memória. `/var/tmp` normalmente sobrevive à reinicialização, mas continua
sendo área temporária; não é arquivo definitivo nem substitui backup.

Use `workspace/research/` como diretório local persistente de trabalho, ignorado
pelo Git, ou uma pasta institucional equivalente com backup. Separe:

```text
workspace/research/
  phase1/        # cópia verificada de relatórios e artefatos por campanha
  eligibility/   # seleções e auditorias derivadas, identificadas pela origem
  calibration/   # protocolo, dados brutos e resultados de cada calibração
  energy/        # manifesto congelado, execução e resultados por campanha
```

Ambientes, caches e clones são recriáveis; relatórios, JSONs de coleta, eventos,
logs, resultados de calibração e medições são evidência científica. Guarde os
originais, a amostra, commit, versões e configuração; mantenha também uma cópia
externa verificada. `workspace/` é ignorado pelo Git: não é backup automático.
Não publique segredos, credenciais ou dados pessoais presentes em logs; revise
antes de criar uma versão pública dos dados.

`scripts/archive_research_artifacts.py` cria uma cópia **nova**, verifica SHA-256
por arquivo e registra fontes e omissões. Omite clones `pilot/<id>/<sha>/source`
e symlinks; não altera nem remove os originais. O manifesto preserva o mapa das
origens porque caminhos absolutos já escritos nos JSONs não são reescritos. A
cópia precisa ser validada para consumo antes de qualquer remoção da origem.
Resumir os dados e preservar só o necessário para reprodução são tarefas
diferentes; verifique os diretórios omitidos antes de liberar espaço.

Para executar como `phase1runner`, a pasta de destino e todos os seus diretórios
ancestrais precisam permitir acesso a esse usuário. Um clone em `/home/marcus`
pode não permitir travessia; escolha um armazenamento compartilhado configurado
para o usuário dedicado ou realize a cópia com permissões administrativas e
ajuste a propriedade depois. Não amplie o acesso ao diretório pessoal inteiro.

## Rastreabilidade

Mantenha o commit e o hash dos scripts efetivamente instalados, o arquivo da
amostra, os relatórios de cada tentativa, o ambiente e os resultados originais.
As recuperações são decisões posteriores: reporte resultados antes e depois e
registre a regra usada para escolher a tentativa mais recente de cada projeto.
Não modifique pré-registros antigos para fazê-los parecer decisões anteriores.
