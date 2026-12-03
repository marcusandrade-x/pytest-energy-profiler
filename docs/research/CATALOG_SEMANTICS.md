# Semântica dos catálogos AST

Os módulos `scripts/phase1_catalog.py` e `scripts/phase1_catalog_batch.py` são
mantidos separadamente porque suas estimativas não são equivalentes.

- `phase1_catalog_batch.catalog_test_modules` conta definições de funções de
  teste identificadas no AST; não expande parametrização.
- `phase1_catalog.catalog_test_modules` estima itens e expande valores literais
  reconhecidos de `pytest.mark.parametrize`; expressões não resolvidas são
  documentadas em `catalog_test_modules_details`.

Exemplo: uma função parametrizada com três valores contribui 1 no primeiro e 3
no segundo. Nenhuma dessas estimativas substitui uma coleta do pytest. Ambos
os comportamentos são caracterizados em `tests/phase1/test_reproducibility.py`.
Uma futura consolidação deve preservar a versão do método de cada catálogo e
as amostras já geradas; não regenerar os CSVs históricos silenciosamente.
