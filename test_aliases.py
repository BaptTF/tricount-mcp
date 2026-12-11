"""Pruebas unitarias de los alias de tricounts (sin red: el cliente de Tricount va simulado).

    python -m unittest test_aliases
"""

import asyncio
import os
import unittest
from unittest import mock

import httpx
from mcp.server.mcpserver.exceptions import ToolError

import server
from tricount_client import Tricount

COLOC_LINK = "https://tricount.com/tColocKey123"
VAC_KEY = "tVacancesKey456"
SECRETS = ("tColocKey123", COLOC_LINK, VAC_KEY)


def fake_tricount(key: str, title: str) -> Tricount:
    return Tricount(key=key, id=1, title=title, description=None, currency="EUR", members=["Ana", "Bob"], entries=[])


class AliasTests(unittest.TestCase):
    def setUp(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("TRICOUNT_")}
        env.update({"TRICOUNT_COLOC": COLOC_LINK, "TRICOUNT_VACANCES": VAC_KEY})
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.titles = {"tColocKey123": "Coloc", VAC_KEY: "Vacances"}

        def get(tricount, fresh=False):
            key = server.parse_key(tricount)
            if key not in self.titles:
                raise ValueError(f"No existe un tricount con la key '{key}'.")
            return fake_tricount(key, self.titles[key])

        client = mock.Mock()
        client.get_tricount.side_effect = get
        patcher = mock.patch.object(server, "client", client)
        patcher.start()
        self.addCleanup(patcher.stop)

    def assert_no_secret(self, obj):
        text = str(obj)
        for secret in SECRETS:
            self.assertNotIn(secret, text)

    def test_resolve_alias_case_insensitive(self):
        self.assertEqual(server._resolve("coloc"), COLOC_LINK)
        self.assertEqual(server._resolve(" Vacances "), VAC_KEY)

    def test_resolve_direct_link_and_key(self):
        self.assertEqual(server._resolve("https://tricount.com/tOther"), "https://tricount.com/tOther")
        self.assertEqual(server._resolve("tOther"), "tOther")

    def test_resolve_without_value(self):
        with self.assertRaises(ValueError):
            server._resolve(None)  # dos alias y sin defecto: no se adivina

    def test_default_variable(self):
        os.environ["TRICOUNT_DEFAULT"] = VAC_KEY
        self.assertEqual(server._resolve(None), VAC_KEY)
        self.assertEqual(server._resolve(""), VAC_KEY)

    def test_default_not_listed_as_alias(self):
        os.environ["TRICOUNT_DEFAULT"] = COLOC_LINK
        self.assertNotIn("default", server._aliases())
        self.assertEqual(sorted(server._registry()), ["coloc", "vacances"])

    def test_default_distinct_from_aliases(self):
        os.environ["TRICOUNT_DEFAULT"] = "tOther"
        self.assertEqual(server._registry()["default"], "tOther")
        self.assertEqual(server._resolve("default"), "tOther")

    def test_single_alias_is_default(self):
        del os.environ["TRICOUNT_VACANCES"]
        self.assertEqual(server._resolve(None), COLOC_LINK)

    def test_list_tricounts_hides_links(self):
        out = server.list_tricounts()
        self.assertEqual(
            out["tricounts"],
            [
                {"alias": "coloc", "por_defecto": False, "titulo": "Coloc"},
                {"alias": "vacances", "por_defecto": False, "titulo": "Vacances"},
            ],
        )
        self.assert_no_secret(out)

    def test_list_tricounts_marks_default(self):
        os.environ["TRICOUNT_DEFAULT"] = COLOC_LINK
        out = server.list_tricounts()
        self.assertEqual([t["alias"] for t in out["tricounts"] if t["por_defecto"]], ["coloc"])

    def test_list_tricounts_error_is_isolated_and_redacted(self):
        del self.titles[VAC_KEY]
        out = server.list_tricounts()
        coloc, vacances = out["tricounts"]
        self.assertEqual(coloc["titulo"], "Coloc")
        self.assertNotIn("titulo", vacances)
        self.assertIn("<vacances>", vacances["error"])
        self.assert_no_secret(out)

    def test_list_tricounts_http_error_redacted(self):
        server.client.get_tricount.side_effect = httpx.HTTPError(f"GET ...?public_identifier_token={VAC_KEY}")
        out = server.list_tricounts()
        self.assert_no_secret(out)
        self.assertTrue(all("error" in t for t in out["tricounts"]))

    def test_list_tricounts_invalid_value(self):
        os.environ["TRICOUNT_ROTO"] = "no es un link!"
        broken = next(t for t in server.list_tricounts()["tricounts"] if t["alias"] == "roto")
        self.assertIn("error", broken)
        self.assertNotIn("no es un link!", broken["error"])

    def test_empty_value_is_ignored(self):
        os.environ["TRICOUNT_VACIO"] = "  "
        self.assertNotIn("vacio", server._aliases())

    def test_connect_returns_alias_not_key(self):
        out = server.connect_tricount("coloc")
        self.assertEqual(out["alias"], "coloc")
        self.assertNotIn("key", out)
        self.assert_no_secret(out)

    def test_connect_with_direct_link_to_registered_tricount_returns_alias(self):
        out = server.connect_tricount(COLOC_LINK)
        self.assertEqual(out["alias"], "coloc")
        self.assertNotIn("key", out)

    def test_connect_unregistered_keeps_key(self):
        self.titles["tOther"] = "Otro"
        out = server.connect_tricount("tOther")
        self.assertEqual(out["key"], "tOther")

    def test_tool_error_is_redacted(self):
        del self.titles[VAC_KEY]
        with self.assertRaises(ToolError) as ctx:
            server.get_tricount_summary("vacances")
        self.assertIn("<vacances>", str(ctx.exception))
        self.assert_no_secret(ctx.exception)

    def test_audit_uses_alias(self):
        t = fake_tricount("tColocKey123", "Coloc")
        with mock.patch("sys.stderr") as err:
            server._audit("create_expense", t, "Ana")
        written = "".join(c.args[0] for c in err.write.call_args_list)
        self.assertIn('"tricount_key": "coloc"', written)
        self.assert_no_secret(written)

    def test_tool_registered(self):
        tools = asyncio.run(server.server.list_tools())
        self.assertIn("list_tricounts", [t.name for t in tools])

    def test_call_tool_end_to_end(self):
        result = asyncio.run(server.server.call_tool("list_tricounts", {}))
        self.assertFalse(result.is_error)
        self.assert_no_secret(result)


if __name__ == "__main__":
    unittest.main()
