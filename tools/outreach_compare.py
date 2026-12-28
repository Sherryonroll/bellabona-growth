"""Two fixed synthetic briefs per local model. Never include contact data or raw model traces."""
import asyncio
import json
from time import perf_counter

from app.core import ROOT, Settings
from app.ollama import Ollama

MODELS = ("qwen3:4b", "qwen3:8b")
TASKS = (("Office Manager", "gemeinsame Bürotage bei eventuell wechselnder Anwesenheit"),
         ("Finance / CFO", "Budget und freiwilliger Arbeitgeberzuschuss bei unklarer Teilnahme"))
INSTRUCTION = """Schreiben Sie auf Deutsch eine individuelle B2B-E-Mail (60–90 Wörter, neutrale Anrede,
Sie-Form) und eine LinkedIn-Kontaktanfrage (max. 200 Zeichen) für Bella&Bona. Nur belegte Fakten
verwenden: Musterbogen GmbH, Standort Lindenweg 8, Nürnberg. Bella&Bona liefert Mittagessen ins Büro,
Mitarbeitende bestellen selbst. Ein Zuschuss ist optional. Alles andere ist unbekannt. Verwenden Sie
den Standort, eine offene Frage und eine unverbindliche Einladung. Keine Namen oder Signatur ergänzen."""
FIELDS = ["betreff", "email", "kontakt"]


async def compare():
    client = Ollama(Settings())
    results = []
    try:
        for model in MODELS:
            for role, angle in TASKS:
                payload = dict(model=model, stream=False, think=False, keep_alive="2m",
                               options=dict(num_ctx=4096, num_predict=512, temperature=0.1, seed=5),
                               messages=[dict(role="system", content=INSTRUCTION),
                                         dict(role="user", content=role + " · " + angle)],
                               format=dict(type="object", required=FIELDS, additionalProperties=False,
                                           properties={k: dict(type="string") for k in FIELDS}))
                row = dict(model=model, role=role)
                start = perf_counter()
                try:
                    async with asyncio.timeout(55):
                        answer = await client.request("/api/chat", payload)
                        row["seconds"] = round(perf_counter()-start, 2)
                        data = json.loads(answer["message"]["content"])
                        row["valid"] = (answer.get("done_reason") == "stop" and set(data) == set(FIELDS)
                                        and all(type(x) is str and 0 < len(x) < 1500 for x in data.values()))
                        if row["valid"]:
                            row.update(data, words=len(data["email"].split()), chars=len(data["kontakt"]))
                        ps = await client.request("/api/ps")
                        row["vram_mib"] = [round(m["size_vram"]/1048576) for m in ps["models"]
                                           if m.get("name") == model]
                except Exception as error:
                    row["error"] = type(error).__name__
                results.append(row)
                print(model, role, row.get("seconds"), row.get("error", row.get("valid")), flush=True)
    finally:
        await client.close()
    folder = ROOT.parent / "private/s5"
    folder.mkdir(exist_ok=True, parents=True)
    (folder/"comparison.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(compare())
