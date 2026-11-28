"""Validar operaciones administrativas y paquete sin acceder al servidor."""
import os, tempfile, unittest, sqlite3, tarfile
from pathlib import Path
from unittest.mock import patch

tmp=tempfile.TemporaryDirectory()
os.environ["GUIA_DB"]=tmp.name+"/operations.sqlite3"
os.environ["GUIA_PREFIX"]="/guia-hidrologia"
from server import manage
from server.app import db, password_hash
from server.build_package import build

class Operations(unittest.TestCase):
    def test_admin_backup(self):
        email="admin-test@example.invalid"
        with patch("getpass.getpass",side_effect=["Testing-pass-123","Testing-pass-123"]):
            manage.admin(email,"Administrador ficticio")
        with db() as c:
            u=c.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
            self.assertEqual(u["is_admin"],1)
            self.assertNotEqual(u["password"],"Testing-pass-123")
            self.assertEqual(u["password"],password_hash("Testing-pass-123",u["password"].split(":")[0]))
            uid=u["id"]
            c.execute("INSERT INTO sessions VALUES(?,?,?)",("test-token",uid,9999999999))
        with patch("getpass.getpass",side_effect=["New-testing-pass-456","New-testing-pass-456"]):
            manage.admin(email,"",True)
        with db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM sessions WHERE user_id=?",(uid,)).fetchone()[0],0)
            value=c.execute("SELECT password FROM users WHERE id=?",(uid,)).fetchone()[0]
            self.assertEqual(value,password_hash("New-testing-pass-456",value.split(":")[0]))
        folder=Path(tmp.name)/"backups"
        manage.backup(folder)
        file=next(folder.glob("*.sqlite3"))
        self.assertEqual(file.stat().st_mode & 0o777,0o600)
        with sqlite3.connect(file) as c:
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertEqual(c.execute("SELECT count(*) FROM users WHERE email=?",(email,)).fetchone()[0],1)

    def test_package(self):
        out=Path(tmp.name)/"guide.tar.gz"
        build(out)
        with tarfile.open(out) as tar:
            names=set(tar.getnames())
            for name in ("public/index.html","public/js/cloud.js","public/admin/index.html","public/verificar/index.html","server/app.py","server/manage.py"):
                self.assertIn("guia-hidrologia/"+name,names)
            for member in tar.getmembers():
                self.assertFalse(member.issym() or member.islnk())
                self.assertNotIn(".git",Path(member.name).parts)
                self.assertFalse(member.name.endswith((".sqlite3",".env",".sql",".pem")))
                self.assertNotIn("/public/server/",member.name)
        with self.assertRaises(SystemExit):
            build(out)

if __name__=="__main__":
    unittest.main()
