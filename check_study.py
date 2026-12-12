"""Valida o estudo do dia e envia +1 ao Beeminder.

Regras (congeladas pela tag v1.0 do repositório):
  1. Resumo assinado do dia: >= MINUTOS_MINIMOS em Coursera/Colab/Jupyter no dia (fuso Brasília).
  2. Repo de notas: >= 1 commit do dia com conteúdo real (foto, PDF, nota ou notebook).

Só stdlib. Logs são públicos (repo público): nunca imprimir nomes de arquivos,
mensagens de commit ou nome do repo privado.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Sao_Paulo")

# ---------------- REGRAS (mudar = nova tag + PR; ver README) ----------------
MINUTOS_MINIMOS = 25
DOMINIOS = ("coursera.org", "colab.research.google.com")
PASTAS_VALIDAS = ("notas/", "notebooks/")
EXT_IMAGEM = (".jpg", ".jpeg", ".png", ".heic", ".webp", ".pdf")
# extensão -> mínimo de linhas adicionadas no commit para contar como estudo
MIN_LINHAS = {".md": 5, ".txt": 5, ".py": 5, ".ipynb": 15}
RESUMO_ARQUIVO = "resumo/estudo_diario.json"
# ----------------------------------------------------------------------------

VARS_OBRIGATORIAS = (
    "SUMMARY_HMAC_SECRET",
    "NOTES_REPO",
    "NOTES_PAT",
    "BEEMINDER_USER",
    "BEEMINDER_TOKEN",
    "BEEMINDER_GOAL",
)


# ------------------------------- HTTP ---------------------------------------
def http_json(url, params=None, headers=None, data=None, tentativas=3):
    """GET (ou POST se data) com retry em erro de rede/5xx. Retorna dict/list."""
    if params:
        url = f"{url}?{urlencode(params)}"
    corpo = urlencode(data).encode() if data is not None else None
    req = Request(url, data=corpo, headers=headers or {})
    for i in range(tentativas):
        try:
            with urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode() or "null")
        except HTTPError as e:
            if e.code >= 500 and i < tentativas - 1:
                time.sleep(2 * (i + 1))
                continue
            raise
        except URLError:
            if i < tentativas - 1:
                time.sleep(2 * (i + 1))
                continue
            raise


# ----------------------------- Resumo Assinado ------------------------------
def casa_dominio(atividade: str) -> bool:
    nome = str(atividade).lower().strip().removeprefix("www.")
    return any(nome == d or nome.endswith("." + d) for d in DOMINIOS)


def somar_minutos(dados: dict) -> float:
    """Soma o tempo (min) das atividades que casam com DOMINIOS."""
    cab = [str(h).lower() for h in dados.get("row_headers", [])]
    i_tempo = next((i for i, h in enumerate(cab) if "time spent" in h), 1)
    i_ativ = next((i for i, h in enumerate(cab) if h == "activity"), 3)
    segundos = 0
    for row in dados.get("rows", []):
        if casa_dominio(row[i_ativ]):
            segundos += row[i_tempo]
    return segundos / 60


def verificar_assinatura_resumo(resumo: dict, segredo: str) -> bool:
    try:
        dia_str = str(resumo["date"])
        minutos_val = float(resumo["minutes"])
        generated_at = str(resumo["generated_at"])
        sig_recebida = str(resumo["sig"])
    except (KeyError, TypeError, ValueError):
        return False

    mensagem = f"{dia_str}:{minutos_val:.2f}:{generated_at}".encode("utf-8")
    sig_esperada = hmac.new(segredo.encode("utf-8"), mensagem, hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig_esperada, sig_recebida)


def minutos_resumo_assinado(hoje: date) -> float:
    repo = os.environ["NOTES_REPO"]
    segredo = os.environ["SUMMARY_HMAC_SECRET"]
    cab = {
        "Authorization": f"Bearer {os.environ['NOTES_PAT']}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    url = f"https://api.github.com/repos/{repo}/contents/{quote(RESUMO_ARQUIVO)}"
    try:
        resp = http_json(url, headers=cab)
    except HTTPError as e:
        if e.code == 404:
            print("[Resumo] Arquivo de resumo ainda não encontrado.")
            return 0.0
        raise

    if not isinstance(resp, dict) or "content" not in resp:
        print("[Resumo] Resposta inválida ao ler resumo.")
        return 0.0

    try:
        raw = base64.b64decode(resp["content"]).decode("utf-8")
        resumo = json.loads(raw)
    except Exception:
        print("[Resumo] Falha ao decodificar JSON do resumo.")
        return 0.0

    if not isinstance(resumo, dict):
        return 0.0

    if str(resumo.get("date")) != hoje.isoformat():
        print("[Resumo] Data do resumo não corresponde ao dia de hoje.")
        return 0.0

    if not verificar_assinatura_resumo(resumo, segredo):
        print("[Resumo] Assinatura HMAC inválida ou resumo alterado manualmente.")
        return 0.0

    try:
        return max(0.0, float(resumo["minutes"]))
    except (KeyError, TypeError, ValueError):
        return 0.0


# ------------------------------- GitHub -------------------------------------
def commit_vale(arquivos: list[dict]) -> bool:
    """Commit conta se tem foto/PDF novo ou texto/notebook com linhas suficientes."""
    for f in arquivos:
        nome = f.get("filename", "").lower()
        if not nome.startswith(PASTAS_VALIDAS) or f.get("status") == "removed":
            continue
        if nome.endswith(EXT_IMAGEM):
            return True
        for ext, minimo in MIN_LINHAS.items():
            if nome.endswith(ext) and f.get("additions", 0) >= minimo:
                return True
    return False


def janela_do_dia(hoje: date) -> tuple[str, str]:
    ini = datetime(hoje.year, hoje.month, hoje.day, tzinfo=TZ)
    fim = ini + timedelta(days=1)
    f = lambda d: d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f(ini), f(fim)


def commits_validos(hoje: date) -> int:
    repo = os.environ["NOTES_REPO"]
    cab = {
        "Authorization": f"Bearer {os.environ['NOTES_PAT']}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    desde, ate = janela_do_dia(hoje)
    base = f"https://api.github.com/repos/{repo}/commits"
    lista = http_json(base, {"since": desde, "until": ate, "per_page": 100}, cab)
    validos = 0
    for c in lista:
        login = ((c.get("author") or {}).get("login") or "").lower()
        if login.endswith("[bot]"):
            continue
        det = http_json(f"{base}/{c['sha']}", headers=cab)
        if commit_vale(det.get("files", [])):
            validos += 1
    print(f"[GitHub] Commits na branch padrão hoje: {len(lista)} | com conteúdo válido: {validos}")
    return validos


# ------------------------------- Beeminder ----------------------------------
def enviar_beeminder(hoje: date, minutos: float, n_commits: int) -> None:
    user = os.environ["BEEMINDER_USER"]
    meta = os.environ["BEEMINDER_GOAL"]
    url = f"https://www.beeminder.com/api/v1/users/{user}/goals/{meta}/datapoints.json"
    dados = {
        "auth_token": os.environ["BEEMINDER_TOKEN"],
        "value": 1,
        "daystamp": hoje.strftime("%Y%m%d"),
        "requestid": f"estudo-{hoje:%Y%m%d}",  # idempotente: 1 ponto por dia
        "comment": f"Validado: {minutos:.0f} min ativos + {n_commits} commit(s) com conteudo",
    }
    try:
        http_json(url, data=dados)
        print("[Beeminder] +1 enviado.")
    except HTTPError as e:
        corpo = e.read().decode(errors="ignore")
        if "duplicate" in corpo.lower():
            print("[Beeminder] Ponto de hoje já existia (ok).")
            return
        print(f"[Beeminder] Erro HTTP {e.code}.")
        raise


# --------------------------------- main -------------------------------------
def main() -> int:
    faltando = [v for v in VARS_OBRIGATORIAS if not os.environ.get(v)]
    if faltando:
        print(f"ERRO: secrets ausentes: {', '.join(faltando)}")
        return 1

    hoje = datetime.now(TZ).date()
    dry = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")

    minutos = minutos_resumo_assinado(hoje)
    n_commits = commits_validos(hoje)
    ok_tempo = minutos >= MINUTOS_MINIMOS
    ok_commit = n_commits >= 1
    print(f"[{hoje}] Tempo validado: {minutos:.1f} min (mínimo {MINUTOS_MINIMOS}) -> {'OK' if ok_tempo else 'FALTA'}")
    print(f"[{hoje}] Commits com conteúdo: {n_commits} -> {'OK' if ok_commit else 'FALTA'}")

    if not (ok_tempo and ok_commit):
        print("Critérios não atingidos hoje. Nenhum ponto enviado.")
        return 0
    if dry:
        print("DRY RUN: critérios atingidos, ponto NÃO enviado.")
        return 0
    enviar_beeminder(hoje, minutos, n_commits)
    return 0


if __name__ == "__main__":
    sys.exit(main())
