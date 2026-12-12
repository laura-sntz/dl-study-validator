import base64
import hashlib
import hmac
import json
import os
import sys
import unittest
from datetime import date
from io import BytesIO
from unittest import mock
from urllib.error import HTTPError

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import check_study as cs  # noqa: E402


class Dominios(unittest.TestCase):
    def test_casa(self):
        for ok in ("coursera.org", "www.coursera.org", "COLAB.research.google.com"):
            self.assertTrue(cs.casa_dominio(ok), ok)

    def test_nao_casa(self):
        for no in ("notcoursera.org", "youtube.com", "coursera.org.evil.com", ""):
            self.assertFalse(cs.casa_dominio(no), no)


class Somar(unittest.TestCase):
    def test_soma_por_cabecalho(self):
        d = {
            "row_headers": ["Date", "Time Spent (seconds)", "Number of People", "Activity", "Category", "Productivity"],
            "rows": [
                ["2026-11-26T00:00:00", 600, 1, "coursera.org", "Learning", 2],
                ["2026-11-26T00:00:00", 900, 1, "colab.research.google.com", "Dev", 2],
                ["2026-11-26T00:00:00", 5000, 1, "youtube.com", "Video", -2],
            ],
        }
        self.assertEqual(cs.somar_minutos(d), 25.0)

    def test_vazio(self):
        self.assertEqual(cs.somar_minutos({"rows": []}), 0)


class ResumoAssinado(unittest.TestCase):
    SEGREDO = "segredo-teste-123"

    def _payload_github(self, dia_str: str, minutos: float, generated_at: str, alterar_sig: bool = False):
        sig = hmac.new(
            self.SEGREDO.encode("utf-8"),
            f"{dia_str}:{minutos:.2f}:{generated_at}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if alterar_sig:
            sig = "0" * len(sig)
        corpo = json.dumps({
            "date": dia_str,
            "minutes": minutos,
            "generated_at": generated_at,
            "sig": sig,
        }).encode("utf-8")
        return {"content": base64.b64encode(corpo).decode("ascii")}

    def test_resumo_valido_hoje(self):
        resp = self._payload_github("2026-12-11", 32.5, "2026-12-11T22:00:00Z")
        with mock.patch.dict(os.environ, {"NOTES_REPO": "u/r", "NOTES_PAT": "p", "SUMMARY_HMAC_SECRET": self.SEGREDO}), \
             mock.patch.object(cs, "http_json", return_value=resp):
            self.assertEqual(cs.minutos_resumo_assinado(date(2026, 12, 11)), 32.5)

    def test_resumo_adulterado_retorna_zero(self):
        resp = self._payload_github("2026-12-11", 32.5, "2026-12-11T22:00:00Z", alterar_sig=True)
        with mock.patch.dict(os.environ, {"NOTES_REPO": "u/r", "NOTES_PAT": "p", "SUMMARY_HMAC_SECRET": self.SEGREDO}), \
             mock.patch.object(cs, "http_json", return_value=resp):
            self.assertEqual(cs.minutos_resumo_assinado(date(2026, 12, 11)), 0.0)

    def test_resumo_outro_dia_retorna_zero(self):
        resp = self._payload_github("2026-12-10", 32.5, "2026-12-10T22:00:00Z")
        with mock.patch.dict(os.environ, {"NOTES_REPO": "u/r", "NOTES_PAT": "p", "SUMMARY_HMAC_SECRET": self.SEGREDO}), \
             mock.patch.object(cs, "http_json", return_value=resp):
            self.assertEqual(cs.minutos_resumo_assinado(date(2026, 12, 11)), 0.0)


class Commits(unittest.TestCase):
    def test_imagem_vale(self):
        self.assertTrue(cs.commit_vale([{"filename": "notas/p1.JPG", "status": "added", "additions": 0}]))

    def test_pdf_vale(self):
        self.assertTrue(cs.commit_vale([{"filename": "notas/aula1.pdf", "status": "added", "additions": 0}]))

    def test_texto_curto_nao_vale(self):
        self.assertFalse(cs.commit_vale([{"filename": "notas/a.md", "status": "added", "additions": 2}]))

    def test_texto_longo_vale(self):
        self.assertTrue(cs.commit_vale([{"filename": "notas/a.md", "status": "added", "additions": 5}]))

    def test_ipynb_trivial_nao_vale(self):
        self.assertFalse(cs.commit_vale([{"filename": "notebooks/a.ipynb", "status": "modified", "additions": 6}]))

    def test_fora_das_pastas_nao_vale(self):
        self.assertFalse(cs.commit_vale([{"filename": "README.md", "status": "modified", "additions": 50}]))

    def test_removido_nao_vale(self):
        self.assertFalse(cs.commit_vale([{"filename": "notas/a.jpg", "status": "removed", "additions": 0}]))

    def test_commit_vazio_nao_vale(self):
        self.assertFalse(cs.commit_vale([]))


class Janela(unittest.TestCase):
    def test_brasilia_para_utc(self):
        ini, fim = cs.janela_do_dia(date(2026, 11, 26))
        self.assertEqual(ini, "2026-11-26T03:00:00Z")
        self.assertEqual(fim, "2026-11-27T03:00:00Z")


class Beeminder(unittest.TestCase):
    ENV = {"BEEMINDER_USER": "u", "BEEMINDER_GOAL": "g", "BEEMINDER_TOKEN": "t"}

    def test_envia_idempotente(self):
        with mock.patch.dict(os.environ, self.ENV), mock.patch.object(cs, "http_json") as h:
            cs.enviar_beeminder(date(2026, 11, 26), 30, 1)
        dados = h.call_args.kwargs["data"]
        self.assertEqual(dados["requestid"], "estudo-20261126")
        self.assertEqual(dados["daystamp"], "20261126")
        self.assertEqual(dados["value"], 1)

    def test_duplicado_e_ok(self):
        err = HTTPError("u", 422, "x", {}, BytesIO(b'{"errors":"duplicate datapoint"}'))
        with mock.patch.dict(os.environ, self.ENV), mock.patch.object(cs, "http_json", side_effect=err):
            cs.enviar_beeminder(date(2026, 11, 26), 30, 1)

    def test_outro_erro_propaga(self):
        err = HTTPError("u", 401, "x", {}, BytesIO(b"unauthorized"))
        with mock.patch.dict(os.environ, self.ENV), mock.patch.object(cs, "http_json", side_effect=err):
            with self.assertRaises(HTTPError):
                cs.enviar_beeminder(date(2026, 11, 26), 30, 1)


class Main(unittest.TestCase):
    ENV = {v: "x" for v in cs.VARS_OBRIGATORIAS}

    def run_main(self, minutos, commits, dry=""):
        env = {**self.ENV, "DRY_RUN": dry}
        with mock.patch.dict(os.environ, env), \
             mock.patch.object(cs, "minutos_resumo_assinado", return_value=minutos), \
             mock.patch.object(cs, "commits_validos", return_value=commits), \
             mock.patch.object(cs, "enviar_beeminder") as env_b:
            rc = cs.main()
        return rc, env_b

    def test_ambos_ok_envia(self):
        rc, b = self.run_main(30, 1)
        self.assertEqual(rc, 0)
        b.assert_called_once()

    def test_so_tempo_nao_envia(self):
        self.assertFalse(self.run_main(30, 0)[1].called)

    def test_so_commit_nao_envia(self):
        self.assertFalse(self.run_main(24.9, 2)[1].called)

    def test_dry_run_nao_envia(self):
        self.assertFalse(self.run_main(30, 1, dry="true")[1].called)

    def test_secret_ausente_falha(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(cs.main(), 1)


if __name__ == "__main__":
    unittest.main()
