#!/usr/bin/env python3
"""End-to-end test in a real Chrome: the compiled app + the real Python server (demo vault) + a fake Ollama.

  pip install playwright && playwright install chromium
  (cd web && pnpm install && pnpm build)
  python3 e2e/run.py

Touches neither your real notes nor a real Ollama. Screenshots go to e2e/shots/.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import re
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
BACKEND = pathlib.Path(os.environ.get("BRAIN_BACKEND", ROOT / "server")).expanduser()
DIST = pathlib.Path(os.environ.get("BRAIN_DIST", ROOT / "web" / "apps" / "web" / "dist"))
SHOTS = ROOT / "e2e" / "shots"
TOKEN = "e2e-" + "x" * 20
PORT = int(os.environ.get("E2E_PORT", "8123"))
BASE = f"http://127.0.0.1:{PORT}"

if not (DIST / "index.html").is_file():
    sys.exit("web/apps/web/dist is missing: run  pnpm build  in web/ first")
if not (BACKEND / "graph_server.py").is_file():
    sys.exit(f"Server not found in {BACKEND}: set BRAIN_BACKEND=...")


def toy_embedding(text, dim=512):
    """A toy 'embedding' (hashed bag of words) so that the app has some 'similar meaning' links to draw. Not a real model."""
    v = [0.0] * dim
    for w in "".join(c if c.isalnum() else " " for c in text.lower()).split():
        if len(w) >= 5:
            v[zlib.crc32(w.encode()) % dim] += 1.0
    return v


class FakeOllama(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/embed":
            return self.reply({"embeddings": [toy_embedding(t) for t in body["input"]]})
        time.sleep(1.0)
        card = {"title": "Noé joue à un jeu de pirates", "kind": "observation", "event_date": "2026-12-26",
                "date_uncertain": False, "confidence": "sure", "entities": [{"name": "Noé", "category": "person"}],
                "themes": ["children", "screens", "sleep"], "keywords": [], "feeling": {"label": "anxious", "intensity": 2},
                "status": "open", "impact": 2, "attribute": "", "value": "", "text": "x"}
        self.reply({"message": {"content": json.dumps(card)}})

    def reply(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def check(label, cond):
    print(("OK   " if cond else "FAIL ") + label)
    if not cond:
        check.failed += 1


check.failed = 0

tmp = tempfile.mkdtemp()
vault = pathlib.Path(tmp) / "vault"
subprocess.run([sys.executable, str(BACKEND / "make_demo_vault.py"), "--out", str(vault)], check=True, capture_output=True)
ollama = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
threading.Thread(target=ollama.serve_forever, daemon=True).start()
env = dict(os.environ, BRAIN_TOKEN=TOKEN, BRAIN_TODAY="2026-12-27", BRAIN_SEMANTIC_MIN="0.3")   # 0.3: the toy embedding is crude
server = subprocess.Popen(
    [sys.executable, str(BACKEND / "graph_server.py"), "--vault", str(vault), "--port", str(PORT), "--web", str(DIST),
     "--ollama-url", f"http://127.0.0.1:{ollama.server_address[1]}"],
    env=env, cwd=BACKEND, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
time.sleep(1.5)
SHOTS.mkdir(parents=True, exist_ok=True)

problems, external = [], []
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        page = browser.new_context(viewport={"width": 1280, "height": 800}).new_page()
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("console", lambda m: problems.append(m.text) if m.type == "error" and "401" not in m.text else None)
        page.on("request", lambda r: external.append(r.url) if not r.url.startswith(BASE) else None)

        # access
        page.goto(BASE + "/")
        page.get_by_label("Access token").fill("wrong")
        page.get_by_role("button", name="Sign in").click()
        expect(page.get_by_role("alert")).to_contain_text("Missing or wrong token", timeout=8000)
        page.get_by_label("Access token").fill(TOKEN)
        page.get_by_role("button", name="Sign in").click()
        expect(page.get_by_role("status").filter(has_text="notes")).to_contain_text("85 notes", timeout=10000)
        page.wait_for_selector("canvas")
        time.sleep(4)
        page.screenshot(path=str(SHOTS / "1_network.png"))
        check("network displayed (85 notes)", True)

        # legend: link strength tiers (hide / show), foldable
        tiers = page.get_by_role("navigation", name="Link strength")
        check("legend shows the strength tiers", all(tiers.get_by_role("button", name=n).count() == 1 for n in ("Extreme", "Strong", "Medium", "Weak")))
        check("no link-type rows in the legend", page.get_by_role("button", name="Similar meaning (AI guess)").count() == 0)
        weak = tiers.get_by_role("button", name="Weak")
        weak.click()
        check("a tier can be hidden", weak.get_attribute("aria-pressed") == "false")
        weak.click()
        check("... and shown again", weak.get_attribute("aria-pressed") == "true")
        fold = page.get_by_role("button", name="Hide legend")
        fold.click()
        check("the legend can be folded", tiers.count() == 0 and page.get_by_role("button", name="Legend").count() == 1)
        page.screenshot(path=str(SHOTS / "1c_legend_folded.png"))
        page.get_by_role("button", name="Legend").click()
        check("... and opened again", tiers.count() == 1)
        time.sleep(3)
        page.screenshot(path=str(SHOTS / "1b_links.png"))

        # hovering a note in the busiest area: its title is drawn on top of every other note
        found = False
        for dx in range(-120, 121, 12):
            for dy in range(-90, 91, 12):
                page.mouse.move(640 + dx, 400 + dy)
                if page.evaluate("document.querySelector('[aria-label=\"Note network\"]').style.cursor") == "pointer":
                    found = True
                    break
            if found:
                break
        time.sleep(0.4)
        page.screenshot(path=str(SHOTS / "1d_hover.png"))
        check("a note can be hovered", found)
        page.mouse.move(5, 5)

        # legend: highlight a family
        page.get_by_role("navigation", name="Theme families").get_by_role("button", name="Health").click()
        time.sleep(0.5)
        check("family ticked", page.get_by_role("button", name="Health").get_attribute("aria-pressed") == "true")
        page.get_by_role("button", name="Health").click()

        # search
        page.get_by_label("Question").fill("Pourquoi mon fils dort mal en ce moment ?")
        page.get_by_label("Question").press("Enter")
        panel = page.locator("aside")
        expect(panel.get_by_role("heading", name="12 notes")).to_be_visible(timeout=8000)
        check("search plan displayed", "Understood" in panel.inner_text())
        time.sleep(1.5)
        page.screenshot(path=str(SHOTS / "2_search.png"))

        # open a note, back to results, Escape
        panel.locator("li button").first.click()
        expect(panel.get_by_role("button", name="Back to results")).to_be_visible(timeout=5000)
        check("note URL", "/note/" in page.url)
        time.sleep(1.2)
        page.screenshot(path=str(SHOTS / "3_note.png"))
        groups = page.locator("aside details")
        states = [groups.nth(i).evaluate("e => e.open") for i in range(groups.count())]
        check("link groups fold, only the strongest starts open", len(states) >= 1 and states[0] and not any(states[1:]))
        page.keyboard.press("Escape")
        expect(panel.get_by_role("heading", name="12 notes")).to_be_visible()
        check("Escape closes the note and keeps the results", "/note/" not in page.url)
        page.get_by_role("button", name="Clear the search").first.click()

        # question without an answer
        page.get_by_label("Question").fill("Quel est le numéro de sécu de ma fille ?")
        page.get_by_label("Question").press("Enter")
        expect(panel).to_contain_text("Nothing in your notes about that", timeout=8000)
        page.get_by_role("button", name="Clear the search").first.click()
        check("question without an answer", True)

        # deep link to a note
        page.goto(BASE + "/note/A01")
        expect(page.locator("aside h2")).to_be_visible(timeout=8000)
        check("deep link /note/A01", "forfait" in page.locator("aside h2").inner_text().lower())
        page.get_by_role("button", name="Close").click()

        # adding a note
        page.get_by_role("button", name="Add", exact=True).click()
        page.get_by_role("textbox", name="Note").fill("Ce soir Noé a joué à un jeu de pirates, il a posé plein de questions.")
        page.screenshot(path=str(SHOTS / "4_add_text.png"))
        page.get_by_role("button", name="Fill the card first").click()      # check the card before saving ...
        expect(page.get_by_label("Title")).to_have_value("Noé joue à un jeu de pirates", timeout=15000)
        expect(page.get_by_text("Will link to")).to_be_visible(timeout=8000)
        check("the card appears under the text, which stays editable", page.get_by_role("textbox", name="Note").is_editable())
        page.get_by_label("Themes").fill("Binge watching")
        page.get_by_label("Themes").press("Enter")
        expect(page.get_by_role("button", name="Remove theme binge-watching")).to_be_visible()
        check("custom theme added as a normalised chip", True)
        page.get_by_label("People and things").fill("Garage Martin")
        page.get_by_label("People and things").press("Enter")
        time.sleep(1.0)
        page.screenshot(path=str(SHOTS / "5_add_card.png"))
        page.get_by_role("textbox", name="Note").fill("Ce soir Noé a joué à un jeu de pirates, il a posé plein de questions. Il veut y rejouer.")
        expect(page.get_by_text("The text changed")).to_be_visible()
        check("an edited text asks for a new analysis", page.get_by_role("button", name="Analyse again").count() == 1)
        page.get_by_role("button", name="Analyse again").click()
        expect(page.get_by_role("button", name="Add to the network")).to_be_visible(timeout=15000)
        page.get_by_label("Themes").fill("Binge watching")
        page.get_by_label("Themes").press("Enter")
        page.get_by_label("People and things").fill("Garage Martin")
        page.get_by_label("People and things").press("Enter")
        page.keyboard.press("Control+Enter")                      # ... then one shortcut to save it
        expect(page.locator("aside h2")).to_contain_text("Noé joue à un jeu de pirates", timeout=15000)
        expect(page.get_by_role("status").filter(has_text="notes")).to_contain_text("86 notes", timeout=8000)
        check("note added (86 notes) and opened", True)

        # click a theme and a person in the note panel: the notes that share it are highlighted
        panel = page.locator("aside")
        panel.get_by_role("button", name="binge-watching").click()
        expect(page.get_by_role("button", name="Highlighting theme binge-watching")).to_be_visible(timeout=5000)
        check("custom theme is highlighted (1 note)", "1 note" in page.get_by_role("button", name="Highlighting theme binge-watching").inner_text())
        page.keyboard.press("Escape")
        panel.get_by_role("button", name="Noé", exact=True).click()
        pill = page.get_by_role("button", name="Highlighting Noé")
        expect(pill).to_be_visible(timeout=5000)
        check("person is highlighted", "notes" in pill.inner_text())
        expect(panel.get_by_role("heading", name="Noé", exact=True)).to_be_visible()
        check("the page of the person opens with the highlight", panel.get_by_role("button", name="Back to the note").count() == 1)
        page.screenshot(path=str(SHOTS / "6b_topic.png"))
        panel.get_by_role("button", name="Back to the note").click()
        expect(panel.get_by_role("button", name="Edit", exact=True)).to_be_visible()
        pill.click()
        expect(pill).to_have_count(0)
        check("highlight cleared", True)

        # the registry: People and things (list, add with the preview of the notes it links, rename, remove)
        page.get_by_role("button", name="People and things").click()
        expect(panel.get_by_role("heading", name="People and things")).to_be_visible()
        expect(panel.get_by_role("button", name=re.compile("^Zara"))).to_be_visible()      # in the notes, not in the registry yet
        page.screenshot(path=str(SHOTS / "9_people.png"))
        check("the registry lists the people and things, and the names not registered yet", True)
        panel.get_by_role("button", name="Add", exact=True).click()
        panel.get_by_label("Name", exact=True).fill("Tram")
        panel.get_by_label("Category").select_option("object")
        panel.get_by_label("Other ways to write it").fill("le tram")
        panel.get_by_label("Other ways to write it").press("Enter")
        panel.get_by_label("Description").fill("the line under the window")
        page.screenshot(path=str(SHOTS / "9b_entity.png"))
        panel.get_by_role("button", name="Add to the registry").click()
        expect(panel.get_by_role("alertdialog")).to_be_visible()
        expect(panel.get_by_text("links 1 more note")).to_be_visible()
        check("a new alias shows the notes it would link", True)
        panel.get_by_role("button", name="Save and link").click()
        expect(panel.get_by_role("heading", name="People and things")).to_be_visible()
        expect(panel.get_by_role("button", name=re.compile("^Tram.*1 note"))).to_be_visible()
        check("the entry is saved with its note", True)
        panel.get_by_role("button", name=re.compile("^Théo(?!dore)")).click()
        panel.get_by_label("Name", exact=True).fill("Théodore")
        panel.get_by_role("button", name="Save", exact=True).click()
        expect(panel.get_by_role("button", name=re.compile("^Théodore"))).to_be_visible()
        check("an entry can be renamed", panel.get_by_role("button", name=re.compile("^Théo(?!dore)")).count() == 0)
        panel.get_by_role("button", name=re.compile("^Tram")).click()
        panel.get_by_role("button", name="Remove from the registry").click()
        panel.get_by_role("button", name="Remove it").click()
        expect(page.get_by_text("Tram removed from the registry.")).to_be_visible()
        check("an entry can be removed", True)
        panel.get_by_role("button", name="Close").click()
        expect(panel.get_by_role("button", name="Edit", exact=True)).to_be_visible()
        check("closing the registry brings the note back", True)

        # edit the note just added (title and text), then delete it
        panel.get_by_role("button", name="Edit", exact=True).click()
        expect(panel.get_by_role("heading", name="Edit the note")).to_be_visible()
        panel.get_by_role("textbox", name="Note").fill("Ce soir Noé a joué à un jeu de pirates. Elle veut le revoir demain.")
        expect(panel.get_by_text("The text changed")).to_be_visible()
        check("a new text must go through the model again", panel.get_by_role("button", name="Save changes").count() == 0)
        page.keyboard.press("Control+Enter")                                  # the model reads the new text and refills the card
        expect(panel.get_by_role("button", name="Save changes")).to_be_visible(timeout=15000)
        panel.get_by_label("Title").fill("Noé et les pirates")
        time.sleep(0.8)
        page.screenshot(path=str(SHOTS / "7_edit.png"))
        page.keyboard.press("Control+Enter")                                  # ... and the same shortcut saves
        expect(panel.locator("h2")).to_have_text("Noé et les pirates", timeout=10000)
        expect(panel.get_by_text("Elle veut le revoir demain.")).to_be_visible()
        check("a note can be edited", True)
        panel.get_by_role("button", name="Delete", exact=True).click()
        expect(panel.get_by_role("alertdialog")).to_be_visible()
        panel.get_by_role("button", name="Keep it").click()
        check("deleting asks for a confirmation", panel.get_by_role("alertdialog").count() == 0)
        panel.get_by_role("button", name="Delete", exact=True).click()
        panel.get_by_role("button", name="Delete the note").click()
        expect(page.get_by_role("status").filter(has_text="notes")).to_contain_text("85 notes", timeout=8000)
        check("a note can be deleted (85 notes) and the panel closes", page.locator("aside h2").count() == 0)
        time.sleep(2)
        page.screenshot(path=str(SHOTS / "6_after_add.png"))

        # design system showcase
        page.goto(BASE + "/design-system")
        expect(page.get_by_role("heading", name="Tokens")).to_be_visible()
        page.screenshot(path=str(SHOTS / "8_design_system.png"))
        check("design system page", True)

        # accounts: a second server with two accounts; one shares a note and an entry with the other, who can only read them
        sys.path.insert(0, str(BACKEND))
        import accounts as acc
        acc.ITERATIONS = 1000
        vault2 = pathlib.Path(tmp) / "vault2"
        subprocess.run([sys.executable, str(BACKEND / "make_demo_vault.py"), "--out", str(vault2)], check=True, capture_output=True)
        book = acc.Accounts(vault2)
        book.add("owner", "Owner", "owner-password-1", admin=True)
        book.add("alice", "Alice", "alice-password-1")
        base2 = f"http://127.0.0.1:{PORT + 1}"
        server2 = subprocess.Popen(
            [sys.executable, str(BACKEND / "graph_server.py"), "--vault", str(vault2), "--port", str(PORT + 1), "--web", str(DIST),
             "--ollama-url", f"http://127.0.0.1:{ollama.server_address[1]}"],
            env=env, cwd=BACKEND, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        time.sleep(1.5)

        def sign_in(pg, name, password):
            pg.goto(base2 + "/")
            pg.get_by_label("Name").fill(name)
            pg.get_by_label("Password").fill(password)
            pg.get_by_role("button", name="Sign in", exact=True).click()

        owner = browser.new_context(viewport={"width": 1280, "height": 800}).new_page()
        owner.goto(base2 + "/")
        expect(owner.get_by_role("heading", name="Sign in")).to_be_visible(timeout=8000)
        sign_in(owner, "owner", "wrong-password-0")
        expect(owner.get_by_role("alert")).to_contain_text("Wrong name or password", timeout=8000)
        sign_in(owner, "owner", "owner-password-1")
        expect(owner.get_by_role("status").filter(has_text="notes")).to_contain_text("85 notes", timeout=10000)
        check("an account signs in with a name and a password (the existing notes are its vault)", True)

        alice = browser.new_context(viewport={"width": 1280, "height": 800}).new_page()
        sign_in(alice, "alice", "alice-password-1")
        expect(alice.get_by_role("status").filter(has_text="notes")).to_contain_text("0 notes", timeout=10000)
        check("another account starts with an empty network", True)

        owner.goto(base2 + "/note/A01")
        o_panel = owner.locator("aside")
        expect(o_panel.locator("h2")).to_contain_text("forfait", timeout=8000)
        o_panel.get_by_role("button", name="Edit", exact=True).click()
        o_panel.get_by_role("group", name="Share with").get_by_role("button", name="Alice").click()
        o_panel.get_by_role("button", name="Save changes").click()
        expect(o_panel.get_by_text("Shared with Alice.")).to_be_visible(timeout=8000)
        check("a note can be shared with another account", True)

        alice.goto(base2 + "/note/owner:A01")
        a_panel = alice.locator("aside")
        expect(a_panel.get_by_test_id("shared-by")).to_contain_text("Shared with you by Owner", timeout=8000)
        check("the other account reads it, with the name of its owner", "forfait" in a_panel.locator("h2").inner_text().lower())
        check("... and cannot edit or delete it",
              a_panel.get_by_role("button", name="Edit", exact=True).count() == 0 and a_panel.get_by_role("button", name="Delete", exact=True).count() == 0)
        expect(alice.get_by_role("status").filter(has_text="notes")).to_contain_text("1 notes")
        alice.screenshot(path=str(SHOTS / "12_shared_note.png"))

        owner.get_by_role("button", name="People and things").click()
        o_panel.get_by_role("button", name="Add", exact=True).click()
        o_panel.get_by_label("Name", exact=True).fill("Tram")
        o_panel.get_by_label("Category").select_option("object")
        o_panel.get_by_label("Other ways to write it").fill("le tram")
        o_panel.get_by_label("Other ways to write it").press("Enter")
        o_panel.get_by_role("group", name="Share with").get_by_role("button", name="Alice").click()
        o_panel.get_by_role("button", name="Add to the registry").click()
        o_panel.get_by_role("button", name="Save and link").click()
        expect(o_panel.get_by_role("button", name=re.compile("^Tram.*shared"))).to_be_visible(timeout=8000)
        check("an entry of the registry can be shared", True)

        alice.get_by_role("button", name="People and things").click()
        a_panel.get_by_role("button", name=re.compile("^Tram.*shared by Owner")).click()
        expect(a_panel.get_by_test_id("shared-by")).to_contain_text("Shared with you by Owner")
        check("a shared entry is editable by the other account, who cannot delete it or change who sees it",
              a_panel.get_by_role("button", name="Save", exact=True).count() == 1
              and a_panel.get_by_role("button", name="Remove from the registry").count() == 0
              and a_panel.get_by_role("group", name="Share with").count() == 0)
        a_panel.get_by_label("Other ways to write it").fill("T1")
        a_panel.get_by_label("Other ways to write it").press("Enter")
        a_panel.get_by_role("button", name="Save", exact=True).click()
        alice.wait_for_timeout(800)
        if a_panel.get_by_role("button", name="Save and link").count():
            a_panel.get_by_role("button", name="Save and link").click()
        expect(alice.get_by_text("Saved.")).to_be_visible(timeout=8000)
        owner.get_by_role("button", name="Close").click()
        owner.get_by_role("button", name="People and things").click()
        expect(o_panel.get_by_role("button", name=re.compile("^Tram.*T1"))).to_be_visible(timeout=8000)
        check("... and the owner sees the change", True)
        alice.screenshot(path=str(SHOTS / "13_shared_entry.png"))

        # her own entry for the same thing: different category, so the two have to be settled
        alice.goto(base2 + "/")
        alice.get_by_role("button", name="People and things").click()
        a_panel.get_by_role("button", name="Add", exact=True).click()
        a_panel.get_by_label("Name", exact=True).fill("Tramway")
        a_panel.get_by_label("Category").select_option("place")
        a_panel.get_by_label("Other ways to write it").fill("le tram")
        a_panel.get_by_label("Other ways to write it").press("Enter")
        a_panel.get_by_role("button", name="Add to the registry").click()
        alice.wait_for_timeout(800)
        if a_panel.get_by_role("button", name="Save and link").count():
            a_panel.get_by_role("button", name="Save and link").click()
        expect(a_panel.locator("section[aria-label='To check']")).to_be_visible(timeout=8000)
        a_panel.locator("section[aria-label='To check']").get_by_role("button").first.click()
        expect(a_panel.get_by_role("heading", name="Same person or thing?")).to_be_visible()
        check("two entries with a real difference ask which one to keep", a_panel.get_by_test_id("merge-category").count() == 1)
        alice.screenshot(path=str(SHOTS / "14_merge.png"))
        a_panel.get_by_test_id("merge-category").get_by_text("Yours").click()
        a_panel.get_by_role("button", name="Merge into one").click()
        expect(a_panel.get_by_role("button", name=re.compile("^Tram.*merged with yours"))).to_be_visible(timeout=8000)
        check("... and merge into one entry", a_panel.locator("section[aria-label='To check']").count() == 0)

        # quick add: saved at once, the card comes afterwards and waits in the "To check" pile
        owner.goto(base2 + "/")
        owner.get_by_role("button", name="Add", exact=True).click()
        owner.get_by_role("textbox", name="Note").fill("Idée en vrac : appeler le garage mardi pour le pneu.")
        owner.keyboard.press("Control+Enter")
        expect(owner.get_by_text("Saved. The model is filling the card.")).to_be_visible(timeout=8000)
        expect(owner.get_by_role("button", name=re.compile(r"^To check \(1\)"))).to_be_visible(timeout=8000)
        check("a quick note is saved at once and waits in the To check pile", True)
        owner.get_by_role("button", name=re.compile(r"^To check")).click()
        expect(owner.get_by_role("heading", name="To check")).to_be_visible()
        owner.screenshot(path=str(SHOTS / "15_to_check.png"))
        o_panel.get_by_role("button").filter(has_text="card to check").first.click()
        expect(o_panel.get_by_test_id("card-review")).to_contain_text("The model filled this card", timeout=15000)
        o_panel.get_by_role("button", name="Looks good").click()
        expect(owner.get_by_text("Card confirmed.")).to_be_visible(timeout=8000)
        expect(o_panel.get_by_test_id("card-review")).to_have_count(0)
        check("confirming the card takes the note out of the pile", owner.get_by_role("button", name=re.compile(r"^To check")).count() == 0)

        alice.get_by_role("button", name="Sign out").click()
        expect(alice.get_by_role("heading", name="Sign in")).to_be_visible()
        check("an account can sign out", True)
        server2.terminate()

        # mobile
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True)
        ctx.add_init_script(f"localStorage.setItem('brain_token','{TOKEN}')")
        m = ctx.new_page()
        m.goto(BASE + "/")
        m.wait_for_selector("canvas", timeout=10000)
        time.sleep(4)
        m.screenshot(path=str(SHOTS / "9_mobile.png"))
        m.get_by_label("Question").fill("cadeaux faits en 2026")
        m.get_by_label("Question").press("Enter")
        expect(m.locator("aside h2")).to_be_visible(timeout=8000)
        time.sleep(1.5)
        m.screenshot(path=str(SHOTS / "10_mobile_results.png"))
        m.get_by_role("button", name="Clear the search").first.click()
        m.get_by_role("button", name="Add").click()
        m.get_by_role("textbox", name="Note").wait_for()
        m.screenshot(path=str(SHOTS / "11_mobile_add.png"))
        check("legend hidden on mobile", not m.get_by_role("navigation", name="Theme families").is_visible())
        browser.close()
finally:
    server.terminate()
    if "server2" in globals():
        server2.terminate()
    shutil.rmtree(tmp, ignore_errors=True)

check("no request outside the server", external == [] or all(u.startswith(("data:", "blob:")) for u in external))
check("no error in the console", not [x for x in problems if "GL Driver" not in x and "WebGL" not in x])
if problems:
    print("  details:", problems[:6])
print("\nFAILED" if check.failed else "\nAll OK", f"({check.failed} failure(s))" if check.failed else "")
sys.exit(1 if check.failed else 0)
