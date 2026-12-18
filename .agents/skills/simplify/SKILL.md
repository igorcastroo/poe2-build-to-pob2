---
name: simplify
description: Use para simplificar código existente, remover duplicação ou melhorar legibilidade quando o comportamento esperado já está definido.
---

# Simplificar código

Delimite o trecho pedido ou o diff relevante. Identifique os contratos visíveis pelos chamadores, incluindo exceções, valores ausentes, ordem de execução e efeitos em disco ou na interface. Capture exemplos antes de alterar código pouco coberto.

Reduza aninhamento com retornos antecipados quando eles preservarem a limpeza de recursos. Extraia uma função quando ela concentrar uma regra compartilhada. Mantenha separados casos parecidos que evoluem por motivos diferentes. Confira se uma abstração reduz o que o leitor precisa acompanhar.

No PowerShell, preserve a distinção entre saída de dados e mensagens de diagnóstico. Em Python, verifique diferenças entre None, zero e coleção vazia ao simplificar condicionais.

Compare os resultados antes e depois, rode os testes pertinentes e revise o diff para excluir reformatação incidental. Siga as regras locais de build. Relate separadamente bugs encontrados que exigiriam alterar o comportamento.

Inspirada em [akitaonrails/my-skills](https://github.com/akitaonrails/my-skills/tree/2cc5a4fca85cfb52cd8eeb7331e81aa42085faf9/simplify).
