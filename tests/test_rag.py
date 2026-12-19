"""Kiểm tra truy xuất chính sách, không cần API key."""

from eval.eval_retrieval import evaluate
from helpdesk.config import ROOT
from helpdesk.rag import PolicyIndex, citations, rrf
from helpdesk.tools import Toolbox

INDEX = PolicyIndex([ROOT / "data" / "policies"])


def test_recall_at_3_on_golden_set():
    r = evaluate()
    assert r["n"] == 8 and r["modes"]["hybrid"]["recall@3"] == 8


def test_superseded_document_is_never_returned():
    assert not any(c.doc_id == "doi_tra_2025" for c in INDEX.chunks)
    assert all(c.id != "doi_tra_2025#1" for c in INDEX.search("đổi trả trong 15 ngày phí 5%", k=10))


def test_chunk_ids_are_unique_and_found_without_diacritics():
    assert len({c.id for c in INDEX.chunks}) == len(INDEX.chunks)
    assert INDEX.search("tra gop 0% the tin dung")[0].id == "tra_gop#1"


def test_out_of_scope_query_returns_error_with_hint():
    r = Toolbox().execute("search_policy", {"query": "xyzzy qwerty"})
    assert not r["ok"] and r["hint"]


def test_rrf_prefers_items_both_lists_agree_on():
    assert rrf([[1, 2, 3], [4, 2, 5]])[0] == 2


def test_citation_parser():
    assert citations("Hoàn 100% [doi_tra#2]. Phí 1% [tra_gop#1, hoan_tien#2] [link]") == [
        "doi_tra#2", "tra_gop#1", "hoan_tien#2"]
