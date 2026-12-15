# Instruções do Projeto

## Fluxo de trabalho obrigatório para QUALQUER mudança

1. **Analisar primeiro** — ler o código relevante antes de propor qualquer alteração
2. **Criar tarefas** — usar TaskCreate para listar cada mudança necessária
3. **Aguardar aprovação** — apresentar a lista de tarefas ao usuário e esperar ele mandar executar
4. **Nunca implementar** sem que o usuário tenha visto as tarefas e dado o sinal verde

## Regra de modularização
- Toda lógica existente em um arquivo que precise ser replicada em outro lugar **deve ser extraída para um módulo em `modules/`** e importada onde necessário
- Nunca reescrever a mesma lógica em outro arquivo — sempre criar/atualizar o módulo compartilhado
- Isso vale especialmente para: formulários, cálculos, helpers de UI, lógica de banco de dados

## Regras de segurança
- `h-hoteis-compras-ab8bb9c498fc.json` nunca deve ser commitado
- `.gitignore` exclui `h-hoteis-compras-*.json` e `credentials.json`
- Sempre verificar se `pages/12_Ajuda.py` precisa ser atualizado após qualquer mudança de funcionalidade
