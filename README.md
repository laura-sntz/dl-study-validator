# dl-study-validator

Robô que confere, todo dia, se houve estudo de verdade (tempo registrado no ActivityWatch via resumo assinado + commit com conteúdo) e só então envia +1 para a meta do Beeminder. Roda no GitHub Actions, sem servidor.

- **Repo público (este):** só o robô. Nada pessoal.
- **Repo privado `stanford-dl-tracker`:** suas fotos de anotações (`notas/`), notebooks (`notebooks/`) e o resumo diário assinado (`resumo/estudo_diario.json`).

## Regras (arquivos `check_study.py` e `coletor_aw.py`)

- Tempo de estudo: mínimo de **12 min** em `coursera.org` + `colab.research.google.com` no dia (Brasília), lidos de `resumo/estudo_diario.json` no repo privado e validados com assinatura HMAC (`SUMMARY_HMAC_SECRET`) e data do dia.
- Commit do dia no repo privado com conteúdo: foto nova ou `.pdf` em `notas/` ou `notebooks/`, ou `.md/.txt/.py` com 5+ linhas adicionadas, ou `.ipynb` com 15+ linhas adicionadas. Commit vazio ou de bot não conta.
- Execuções às **21:17, 22:37, 23:17, 23:47 e 23:55** (Brasília). O primeiro que passar envia o ponto; as demais não duplicam (`requestid` por dia).

## Montagem

Trave **por último**: depois do bloqueio, mudar o código exige nova tag + PR.

### 1. Repo privado de notas
Crie `stanford-dl-tracker` (**Private**) e adicione os arquivos da pasta `stanford-dl-tracker/` (README e `LEIA-ME.md` em `notas/` e `notebooks/`).

### 2. Repo público do robô
Crie `dl-study-validator` (**Public**) e adicione estes arquivos:

1. `check_study.py`
2. `.github/workflows/daily_check.yml`
3. `tests/test_check_study.py`
4. `README.md`

### 3. Congelar o código na tag
**Releases → Create a new release → Choose a tag:** digite `v1.0` → *Create new tag* → título `v1.0` → **Publish release**.

### 4. Token do repo privado (PAT)
GitHub → foto de perfil → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**:

- Resource owner: sua conta. Expiration: 1 ano (anote a data para renovar).
- Repository access: **Only select repositories → `stanford-dl-tracker`**.
- Permissions → Repository permissions → **Contents: Read and write** (necessário para o `coletor_aw.py` publicar `resumo/estudo_diario.json` e para o `check_study.py` ler o resumo e os commits).
- Copie o token (começa com `github_pat_`).

### 5. Coletor local do ActivityWatch (`coletor_aw.py`)
No seu computador, mantenha o ActivityWatch rodando (`http://localhost:5600`) com o watcher de navegador (`aw-watcher-web-chrome`) e salve o `coletor_aw.py` fora do repo público (ex.: `D:\automacao-estudo\coletor_aw.py`), com as variáveis de ambiente `SUMMARY_HMAC_SECRET`, `NOTES_REPO` e `NOTES_PAT` configuradas.

### 6. Secrets no GitHub Actions
No repo `dl-study-validator`: **Settings → Secrets and variables → Actions → New repository secret**:

| Nome | Valor |
|---|---|
| `SUMMARY_HMAC_SECRET` | mesma chave secreta usada pelo `coletor_aw.py` para assinar o resumo |
| `NOTES_REPO` | `seu-usuario/stanford-dl-tracker` |
| `NOTES_PAT` | token do passo 4 |
| `BEEMINDER_USER` | seu usuário no Beeminder |
| `BEEMINDER_TOKEN` | Beeminder → Account Settings → Apps & API → Personal Auth Token |
| `BEEMINDER_GOAL` | slug da meta (ex.: `deeplearning`) |

### 7. Teste (ainda sem travas)
1. Estude pelo menos 12 min no Coursera/Colab com o ActivityWatch ativo e rode `python coletor_aw.py` para atualizar `resumo/estudo_diario.json` no repo privado.
2. No repo privado, suba uma nota ou notebook válido do dia em `notas/` ou `notebooks/`.
3. No repo público: **Actions → Validar Estudo Deep Learning → Run workflow** (deixe *dry_run* marcado).
4. Abra a execução e leia o log. Esperado: `OK` nos dois critérios + `DRY RUN`.
5. Rode uma vez com *dry_run* desmarcado e confira o ponto `+1` no gráfico do Beeminder.

Se precisar corrigir código nesta fase: edite, atualize a branch `main` e recrie a release/tag `v1.0`.

### 8. Travas (Rulesets) — só depois do teste passar
**Settings → Rules → Rulesets → New ruleset → New branch ruleset**
- Nome `Travar main`, Enforcement **Active**, bypass list **vazia**.
- Target: **Include default branch**.
- Marque: **Restrict deletions**, **Require a pull request before merging** (aprovações: 0), **Block force pushes**.

**New ruleset → New tag ruleset**
- Nome `Travar tag`, Enforcement **Active**, bypass list **vazia**.
- Target tags: **Include by pattern** → `v*`.
- Marque: **Restrict updates** e **Restrict deletions**.

## O que a trava faz e o que não faz

O robô executa o código da tag `v1.0`, que não pode ser movida nem apagada. Para afrouxar a regra você precisaria: editar o workflow via branch + PR, ou desativar o ruleset, e ainda criar outra tag. É atrito deliberado para o momento de preguiça, não um cofre: quem é dona do repo sempre consegue desfazer.

Pontos a conferir/aceitar:

- **Ponto manual no Beeminder:** se a meta for do tipo manual, o site permite lançar um +1 à mão. Teste após criar a meta; se permitir, o robô não fecha essa brecha. Opcional (pode bloquear entrada manual; confirme testando): `curl -X PUT "https://www.beeminder.com/api/v1/users/SEU_USUARIO/goals/SEU_GOAL.json" -d auth_token=SEU_TOKEN -d datasource=api`
- **Assinatura do resumo:** alterar `minutes` ou `date` diretamente em `resumo/estudo_diario.json` sem recalcular o HMAC com `SUMMARY_HMAC_SECRET` invalida o resumo e faz o validador considerar `0.0` min.
- **Logs públicos:** o log mostra minutos e contagem de commits, nunca nomes de arquivo nem mensagens.
- **Token expira:** ao vencer o PAT, o robô falha (e o GitHub avisa por e-mail). Gere outro e atualize `NOTES_PAT`.
- **Jupyter local:** você pode incluir termos/endereços do Jupyter em `DOMINIOS_OU_TERMOS` no `coletor_aw.py` e atualizar o código/tag antes de travar as rulesets.
