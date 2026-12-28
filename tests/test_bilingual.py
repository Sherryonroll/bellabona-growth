"""Cross-language controls use synthetic employers only."""
import asyncio
import csv
import io
import json

import pytest

from app.campaign import PERSONAS, Session
from app.core import Problem
from app.outreach import bilingual, exports, generate, studio
from tests.outreach_fixture import fixture
from tests.test_editorial import messages, example


def test_output_and_counts():
    row = example()
    seq = messages(row)
    for i, m in enumerate(seq):
        assert m["validation_status"] == "Consistent"
        if i < 3:
            assert m["subject"] == m["subject_de"]+" | "+m["subject_en"]
            assert m["body"] == "English version below\n\n"+m["body_de"]+"\n\n"+"-"*40+"\n\nEnglish\n\n"+m["body_en"]
        else:
            assert m["body"] == m["body_de"] and m["body_en"]
    assert len(seq) == 6 and not any(generate.quality(row, PERSONAS[0], seq))


@pytest.mark.parametrize("field", ["body", "subject", "body_en", "body_de", "subject_de",
                                    "subject_en", "combined_subject", "combined_body"])
def test_claims_in_any_field_fail(field):
    row = example()
    seq = messages(row)
    seq[0][field] += " You have 850 employees since 2024."
    assert generate.quality(row, PERSONAS[0], seq)[0]


def test_numerical_temporal_and_cross_company_edits_block_both_modes():
    row = example()
    seq = messages(row)
    other = messages(fixture()["records"][0])[0]
    m = seq[0]
    en = m["body_en"]
    for change in (en.replace("two days", "five days"), en+" Since last year.", other["body_en"]):
        m.update(body_en=change, language_mode="de")
        bilingual.finish(row, PERSONAS[0], 0, m)
        assert generate.quality(row, PERSONAS[0], seq)[0]
    m.update(body_en=en, body_de=m["body_de"].replace("zwei Tagen","drei Tagen"),language_mode="en")
    bilingual.finish(row, PERSONAS[0], 0, m)
    assert generate.quality(row, PERSONAS[0], seq)[0]


def test_realign_only_accepted_pairs_and_keep_edited_source():
    row = example()
    role = PERSONAS[0]
    old = messages(row)[0]
    def command(action, m, **kw):
        return studio.Command(action=action, version=2, revision="a"*32, key="b"*32, step=0,
                              source="c"*64, company=row["id"],translation_revision=m["translation_revision"],**kw)
    en = generate.render(row,role,0,[1]*6,True)
    edit = command("edit",old,language="en", subject=en[0],body=en[1])
    new = bilingual.revise(row,role,0,old,edit)
    assert new["stale"] == "de" and new["body_de"] == old["body_de"]
    with pytest.raises(Problem):
        bilingual.revise(row,role,0,new,command("validate",new))
    result = bilingual.revise(row,role,0,new,command("translate",new,language="en",replace_translation=True))
    assert result["body_en"] == en[1] and result["body_de"] != old["body_de"]
    assert result["validation_status"] == bilingual.OK


def test_partial_portfolio_and_all_structured_fields():
    data = studio.view(fixture(),Session(),[])
    assert len(exports.files(data)) == 5
    for row in data["records"]:
        seq = messages(row)
        row.update(messages=seq,issues=[[]]*6,reviewed_at=None,content_version=1,draft_id="test")
    out = exports.files(data)
    table = list(csv.DictReader(io.StringIO(out["Outreach_Sequences.csv"].decode("utf-8-sig"))))
    structured = json.loads(out["Outreach_Sequences.json"])
    assert structured["schema"]=="build2.outreach.v2" and not structured["send_allowed"]
    pairs = [m for r in structured["records"] for m in r["messages"]]
    assert len(table)==len(pairs)==60
    assert sum(bool(m["combined_body"]) for m in pairs)==30
    for line, m in zip(table,pairs,strict=True):
        assert line["Body"]==m["body"] and line["Complete bilingual email"]==m["combined_body"]
        assert line["German body"]==m["body_de"] and line["English body"]==m["body_en"]
        assert line["Combined subject"]==m["combined_subject"]


def test_legacy_record_is_retained_and_never_approved_as_a_pair():
    p = fixture()
    row = p["records"][0]
    old = dict(company=row["id"],persona=PERSONAS[0],source="archived",version=9,
               status=studio.APPROVED,messages=[{"body":"Legacy", "english":"Old preview"}])
    item = studio.view(p,Session(),[old])["records"][0]
    assert item["status"]=="Superseded" and item["messages"]==[] and item["version"]==9
    assert old["messages"][0]["body"]=="Legacy"


def test_position_sensitive_votes_are_not_credited_as_ai():
    class Biased:
        async def request(self,path,data):
            a,b = data["format"]["required"]
            return dict(done=True,done_reason="stop",message=dict(role="assistant",content=json.dumps({a:4,b:1})))
    row = example()
    seq,stats = asyncio.run(generate.compose(Biased(),row,PERSONAS[0],1))
    assert stats["requests"]==2 and seq[0]["origin"]==generate.FALLBACK
    assert [m["body"] for m in seq]==[m["body"] for m in messages(row)]
