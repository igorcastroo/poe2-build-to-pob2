---
name: improve-codebase-architecture
description: Use para avaliar arquitetura, separar responsabilidades, consolidar módulos acoplados ou melhorar a testabilidade entre componentes.
---

# Revisar arquitetura

Leia as decisões existentes, como CONTEXT.md e docs/adr, se disponíveis. Siga uma operação concreta da entrada até a saída. Identifique regras repetidas, detalhes internos que os chamadores precisam conhecer e mudanças que exigem editar vários módulos.

Imagine remover cada abstração candidata. Se a complexidade se espalharia pelos chamadores, preserve a responsabilidade centralizada. Se só desaparecer uma camada de repasse, avalie eliminá-la. Procure uma interface pequena que concentre regras e permita testar resultados públicos.

Por exemplo, num conversor desktop, avalie se a interface gráfica precisa conhecer o formato do provedor ou se pode receber estágios já normalizados. Use casos reais para justificar novos adaptadores. Considere caminhos, recursos empacotados e compatibilidade de arquivos no Windows.

Priorize propostas pelo problema observado, alcance, custo de migração e risco. Mostre arquivos envolvidos, contrato proposto, custo de manter o desenho atual e um primeiro passo reversível com teste. Em pedidos de análise, entregue recomendações. Quando houver pedido de implementação, migre em etapas e verifique os consumidores afetados.

Inspirada em [akitaonrails/my-skills](https://github.com/akitaonrails/my-skills/tree/2cc5a4fca85cfb52cd8eeb7331e81aa42085faf9/improve-codebase-architecture).
