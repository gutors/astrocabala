# Verificação Pós-Push no GitHub Actions (`gutors/astrocabala`)

Sempre que executar um `git push` para `origin/main` neste repositório (`gutors/astrocabala`), **não encerre a tarefa assumindo que o CI/deploy passou**:

1. **Agende um timer de verificação:** chame a ferramenta `schedule` com `DurationSeconds: 90` (1m30s) para conferir o status do workflow `Test and Deploy to EC2` (`deploy.yml`).
2. **Verifique o status via `gh`:** quando o timer disparar, execute `gh run list --repo gutors/astrocabala --limit 3` para conferir o run correspondente ao último commit:
   - Se ainda estiver `in_progress` ou `queued` (ex.: durante o build Docker na EC2 via SSM), agende mais 1 timer curto (ex.: `60`–`90s`) até concluir.
   - Se concluir com `success`: reporte brevemente ao usuário que os testes e o deploy na EC2 passaram.
   - Se concluir com `failure`: execute `gh run view <run_id> --repo gutors/astrocabala --log-failed`, diagnostique a causa raiz imediatamente e proponha ou aplique a correção (pedindo confirmação apenas se a correção exigir mudança de produto ou outro `git push` não autorizado).
3. **Cuidado com o ambiente do CI:** lembre-se de que o GitHub Actions roda `python -m unittest discover -s tests` **sem** os arquivos binários de `data/ephe/` (Swiss Ephemeris). Antes de dar push em novos testes, valide que eles também passam sem `data/ephe`.
