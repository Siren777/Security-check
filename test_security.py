import unittest
from ownintel.security import scan_code, SecurityCheckAgent, RuleAdapter
from ownintel.models import Context


class Security(unittest.TestCase):
    def ids(self, code): return {f.id.split(":")[1] for f in scan_code(code)}

    def test_detects(self):
        self.assertIn("sql-injection", self.ids('cur.execute("SELECT * FROM t WHERE id=" + uid)'))
        self.assertIn("sql-injection", self.ids('cur.execute(f"SELECT * FROM t WHERE id={uid}")'))
        self.assertIn("hardcoded-secret", self.ids('api_key = "sk-12345678"'))
        self.assertIn("code-exec", self.ids("eval(user_input)"))
        self.assertIn("shell-injection", self.ids("subprocess.run(cmd, shell=True)"))
        self.assertIn("tls-verify-off", self.ids("requests.get(u, verify=False)"))

    def test_clean_code_passes(self):
        code = 'cur.execute("SELECT * FROM t WHERE id=%s", (uid,))\nh = hashlib.sha256(b)\n# eval(x)'
        self.assertEqual(scan_code(code), [])

    def test_agent_and_adapter(self):
        ctx = Context("t", code={"a.py": "eval(x)"})
        self.assertFalse(SecurityCheckAgent().run(ctx).passed)
        self.assertTrue(RuleAdapter().detect("eval(x)"))
        self.assertFalse(RuleAdapter().detect("print(1)"))

if __name__ == "__main__":
    unittest.main()
