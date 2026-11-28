import os
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

URL = "https://localhost:8765/guia-hidrologia/"
class BrowserTest(unittest.TestCase):
    def test_guest_and_participant(self):
        with sync_playwright() as p:
            browser=p.chromium.launch()
            ctx=browser.new_context(ignore_https_errors=True, viewport={"width":1280,"height":900})
            # Prevent real GA events and external requests in CI.
            ctx.route("**/*",lambda route: route.continue_() if route.request.url.startswith("https://localhost:8765/") else route.abort())
            page=ctx.new_page()
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(URL)
            expect(page.locator("#hero")).to_be_visible()
            page.get_by_role("button",name="No aceptar",exact=True).click()
            page.get_by_role("button",name="Consultar guía sin registro").click()
            expect(page.locator("#app")).to_be_visible()
            expect(page.locator("#nav17")).to_be_enabled()
            expect(page.locator("#nav18")).to_be_disabled()
            page.locator("#nav17").click()
            expect(page.locator("#content")).to_contain_text("Consulta libre")
            page.get_by_role("button",name="Registrarme para acreditar").click()
            expect(page.locator("#rName")).to_be_visible()
            for id,value in {"rName":"Participante ficticio","rInst":"Prueba","rMun":"Centro","rEmail":"browser@example.invalid","rPass":"Prueba-segura-123"}.items():
                page.locator("#"+id).fill(value)
            page.locator("#registerBtn").click()
            expect(page.locator("#userMini")).to_contain_text("Participante ficticio")
            expect(page.locator("#nav1")).to_be_disabled()
            # Complete the first mini evaluation through the real interface.
            buttons=page.locator(".mini-eval button.option")
            for b in buttons.all():
                attr=b.get_attribute("onclick")
                parts=attr.rstrip(")").split(",")
                if parts[-1]==parts[-2]:
                    b.click()
                    break
            expect(page.locator("#nav1")).to_be_enabled(timeout=10000)
            page.reload()
            expect(page.locator("#userMini")).to_contain_text("Participante ficticio")
            expect(page.locator("#nav1")).to_be_enabled()
            page.screenshot(path="browser-desktop.png",full_page=False)
            self.assertFalse(errors,errors)
            ctx.close()
            mobile=browser.new_context(ignore_https_errors=True,viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            mobile.route("**/*",lambda route: route.continue_() if route.request.url.startswith("https://localhost:8765/") else route.abort())
            m=mobile.new_page()
            m.goto(URL)
            m.get_by_role("button",name="No aceptar",exact=True).click()
            expect(m.get_by_role("button",name="Consultar guía sin registro")).to_be_visible()
            m.screenshot(path="browser-mobile.png")
            browser.close()

if __name__=="__main__":
    unittest.main()
