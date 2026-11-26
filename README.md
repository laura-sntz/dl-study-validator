# dl-study-validator

Robô que confere, todo dia, se houve estudo de verdade (tempo ativo no Coursera/Colab + commit com conteúdo) e só então envia +1 para a meta do Beeminder. Roda no GitHub Actions, sem servidor.

- **Repo público (este):** só o robô. Nada pessoal.
- **Repo privado `stanford-dl-tracker`:** suas fotos de anotações (`notas/`) e notebooks (`notebooks/`).

## Regras (arquivo `check_study.py`)

- RescueTime: mínimo de 25 min ativos em `coursera.org` + `colab.research.google.com` no dia (Brasília).
- Commit do dia no repo privado com conteúdo: foto nova em `notas/`, ou `.md/.txt/.py` com 5+ linhas adicionadas, ou `.ipynb` com 15+ linhas adicionadas. Commit vazio ou de bot não conta.
- Execuções às 21:17, 22:37, 23:17 e 23:47 (Brasília). O primeiro que passar envia o ponto; as demais não duplicam (`requestid` por dia).

## Montagem (tudo pelo navegador, nesta ordem)

Trave **por último**: depois do bloqueio, mudar o código exige nova tag + PR.

### 1. Repo privado de notas
Crie `stanford-dl-tracker` (**Private**) e adicione os arquivos da pasta `stanford-dl-tracker/` (README e `LEIA-ME.md` em `notas/` e `notebooks/`).

### 2. Repo público do robô
Crie `dl-study-validator` (**Public**) e, com **Add file → Create new file**, crie exatamente estes caminhos colando o conteúdo:

1. `check_study.py`
2. `.github/workflows/daily_check.yml` (digitar as `/` cria as pastas)
3. `tests/test_check_study.py`
4. `README.md`

### 3. Congelar o código na tag
**Releases → Create a new release → Choose a tag:** digite `v1.0` → *Create new tag* → título `v1.0` → **Publish release**.

### 4. Token de leitura do repo privado (PAT)
GitHub → foto de perfil → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**:

- Resource owner: sua conta. Expiration: 1 ano (anote a data para renovar).
- Repository access: **Only select repositories → `stanford-dl-tracker`**.
- Permissions → Repository permissions → **Contents: Read-only**. Nenhuma outra.
- Copie o token (começa com `github_pat_`).

### 5. Secrets
No repo `dl-study-validator`: **Settings → Secrets and variables → Actions → New repository secret**:

| Nome | Valor |
|---|---|
| `RESCUETIME_KEY` | RescueTime → Account Settings → API & Integrations → API Key |
| `NOTES_REPO` | `seu-usuario/stanford-dl-tracker` |
| `NOTES_PAT` | token do passo 4 |
| `BEEMINDER_USER` | seu usuário no Beeminder |
| `BEEMINDER_TOKEN` | Beeminder → Account Settings → Apps & API → Personal Auth Token |
| `BEEMINDER_GOAL` | slug da meta (ex.: `deeplearning`) |

### 6. Teste (ainda sem travas)
1. No repo privado, suba uma nota de teste em `notas/` (ex.: `notas/teste.md` com 5+ linhas).
2. No repo público: **Actions → Validar Estudo Deep Learning → Run workflow** (deixe *dry_run* marcado).
3. Abra a execução e leia o log. Esperado no trabalho (RescueTime ainda não instalado): `0.0 min -> FALTA` e `Commits com conteúdo: 1 -> OK`. Isso prova que as chaves e o token funcionam.
4. Em casa: instale o RescueTime, estude 25+ min no Coursera/Colab, suba notas/notebook, **espere ~30 min** (o plano Lite sincroniza a cada 30 min) e rode de novo com *dry_run* marcado. Esperado: `OK` nos dois + `DRY RUN`.
5. Rode uma vez com *dry_run* desmarcado e confira o ponto no gráfico do Beeminder (os primeiros 7 dias têm cobrança US$ 0).

Se precisar corrigir código nesta fase: edite, apague a release/tag `v1.0` e recrie.

### 7. Travas (Rulesets) — só depois do teste passar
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
- **Logs públicos:** o log mostra minutos e contagem de commits, nunca nomes de arquivo nem mensagens.
- **Token expira:** ao vencer o PAT, o robô falha (e o GitHub avisa por e-mail). Gere outro e atualize `NOTES_PAT`.
- **Jupyter local:** sites em `localhost` não são contados; só Coursera e Colab. Para incluir, altere `DOMINIOS` e publique `v1.1`.
