---
name: verification-planning
description: Planeje e execute a verificação de bugs, integrações ou mudanças com risco de regressão quando testes isolados podem ocultar falhas.
---

# Planejar a verificação

Defina o resultado observável e o que provaria que a mudança falhou. Leia as instruções locais e encontre o comando de teste usado pelo projeto. Preserve parâmetros, versão e arquivos fornecidos. Reproduza o problema antes da edição quando viável. Se o pedido for apenas de teste, mantenha o código intacto.

Escolha o teste mais curto que detecta a falha. Combine uma regressão determinística com uma execução no consumidor real quando a fronteira entre sistemas for relevante. Confira também um caso que já funcionava. Se faltar acesso ao consumidor, delimite o que foi demonstrado.

No Build2PoB2, teste cada entrada fornecida separadamente. Compare a variante, árvore, equipamentos, joias, gemas e níveis pertinentes com o estado carregado no PoB instalado em ambiente descartável. Um XML válido pode carregar com slots vazios. Distinga importação, conversão e execução no PoB.

No Windows, confira o código de saída dos comandos nativos em $LASTEXITCODE antes de copiar artefatos. Quando AGENTS.md exigir distribuição, siga o spec e o destino indicados e compare os SHA-256 com Get-FileHash. Registre versão, resultado e lacunas relevantes.

Inspirada em [akitaonrails/my-skills](https://github.com/akitaonrails/my-skills/tree/2cc5a4fca85cfb52cd8eeb7331e81aa42085faf9/verification-planning).
