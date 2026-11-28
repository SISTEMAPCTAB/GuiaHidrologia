"""Pruebas aisladas: base temporal, datos ficticios y clave de examen simulada."""
import os
import tempfile
import unittest
import json

tmp = tempfile.TemporaryDirectory()
os.environ["GUIA_DB"] = tmp.name + "/test.sqlite3"
os.environ["GUIA_PREFIX"] = ""
os.environ["GUIA_ORIGIN"] = "https://test.invalid"
from pathlib import Path
bank=[{"q":f"Pregunta ficticia {i}","o":["A","B","C","D"],"a":0} for i in range(60)]
Path(tmp.name+"/bank.json").write_text(json.dumps(bank))
os.environ["GUIA_EXAM_BANK"]=tmp.name+"/bank.json"
os.environ["GUIA_MINI_KEY"]=json.dumps([0]*18)

from fastapi.testclient import TestClient
from server.app import app, REQUIRED, db, password_hash

class Integration(unittest.TestCase):
    def test_full_flow(self):
        with TestClient(app, base_url="https://test.invalid") as c:
            def post(path, body, origin="https://test.invalid"):
                return c.post(path,json=body,headers={"Origin":origin})
            self.assertEqual(c.get("/health").status_code,200)
            self.assertEqual(c.get("/progress").status_code,401)
            body=dict(full_name="Persona de prueba",municipality="Centro",institution="Prueba",email="prueba@example.invalid",password="Prueba-Segura-123")
            self.assertEqual(post("/register",body,"https://otro.invalid").status_code,403)
            response=post("/register",body)
            self.assertEqual(response.status_code,200,response.text)
            self.assertIn("HttpOnly",response.headers["set-cookie"])
            self.assertIn("Secure",response.headers["set-cookie"])
            self.assertEqual(c.get("/admin/dashboard").status_code,401)
            self.assertEqual(post("/exam",{"answers":[0]*20}).status_code,403)
            self.assertEqual(post("/activity",{"module_index":1,"activity_id":"mini"}).status_code,403)
            self.assertEqual(post("/activity",{"module_index":0,"activity_id":"fake"}).status_code,400)
            self.assertEqual(post("/activity",{"module_index":0,"activity_id":"mini","answer":1}).status_code,400)
            self.assertEqual(post("/activity",{"module_index":0,"activity_id":"mini"}).status_code,400)
            for i in range(18):
                for a in REQUIRED[str(i)]:
                    response=post("/activity",{"module_index":i,"activity_id":a,"answer":0})
                    self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(len(c.get("/progress").json()["completed_modules"]),18)
            def form():
                f=c.get("/exam/form").json()
                self.assertEqual(len(f["questions"]),20)
                self.assertEqual(len({q["q"] for q in f["questions"]}),20)
                self.assertTrue(all(set(q)=={"q","o"} for q in f["questions"]))
                self.assertEqual(c.get("/exam/form").json(),f)
                key=[q["o"].index("A") for q in f["questions"]]
                self.assertEqual([key.count(i) for i in range(4)],[5,5,5,5])
                self.assertFalse(any(key[i]==key[i+1]==key[i+2] for i in range(18)))
                return f,key
            f,key=form()
            self.assertEqual(post("/exam",{"form_id":"incorrecto","answers":key}).status_code,409)
            failed=post("/exam",{"form_id":f["form_id"],"answers":key[:15]+[(x+1)%4 for x in key[15:]]}).json()
            self.assertEqual(failed["score"],75)
            self.assertFalse(failed["approved"])
            self.assertIsNone(failed["certificate"])
            self.assertEqual(c.get("/exam/form").status_code,429)
            self.assertEqual(post("/exam",{"form_id":f["form_id"],"answers":key}).status_code,429)
            with db() as conn:
                conn.execute("UPDATE attempts SET created_at='2000-01-01T00:00:00+00:00'")
            f2,key=form()
            self.assertNotEqual(f["form_id"],f2["form_id"])
            passed=post("/exam",{"form_id":f2["form_id"],"answers":key[:16]+[(x+1)%4 for x in key[16:]]}).json()
            self.assertEqual(passed["score"],80)
            self.assertTrue(passed["approved"])
            folio=passed["certificate"]["folio"]
            self.assertEqual(post("/exam",{"answers":[0]*20}).status_code,409)
            self.assertEqual(c.get("/progress").json()["certificate"]["folio"],folio)
            self.assertEqual(c.get("/verify",params={"folio":folio}).json()["full_name"],body["full_name"])
            self.assertEqual(c.get("/verify",params={"folio":"NO-EXISTE"}).status_code,404)
            self.assertEqual(post("/logout",{}).status_code,200)
            self.assertEqual(c.get("/progress").status_code,401)
            self.assertEqual(post("/login",{"email":body["email"],"password":"incorrecta"}).status_code,401)
            self.assertEqual(post("/login",{"email":body["email"],"password":body["password"]}).status_code,200)
            self.assertEqual(len(c.get("/progress").json()["completed_modules"]),18)
            with db() as conn:
                conn.execute("UPDATE users SET is_admin=1 WHERE email=?",(body["email"],))
            self.assertEqual(c.get("/admin/dashboard").status_code,200)
            self.assertEqual(post("/exam",{"answers":[0]*20}).status_code,403)

if __name__=="__main__":
    unittest.main()
