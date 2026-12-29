"""RAG هیبریدی: BM25 (واژگانی) + embedding (معنایی) با ادغام RRF.
منطق خالص (بدون دانلود مدل)؛ مدل embedding از بیرون (نوت‌بوک Colab) داده می‌شود تا قابل‌تست محلی باشد.
نیاز: rank_bm25, numpy"""
import re, json, pathlib, sys
import numpy as np
from rank_bm25 import BM25Okapi

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bm25_eval import ROOT, toks, norm, load_chunks as load_rulebook_chunks, load_questions   # noqa: E402

TRUST = {"rulebook": "high", "summary": "medium", "handout": "medium", "caption": "low"}

def _para_chunks(path, source, min_chars=350, max_chars=900):
    heading, buf, out = "", [], []
    def flush():
        if buf:
            out.append({"file": path.name, "source": source, "heading": heading, "text": " ".join(buf).strip(), "tags": set(), "trust": TRUST[source]})
            buf.clear()
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.startswith("#"): flush(); heading = ln; continue
        if not ln.strip() or re.match(r"\|[-| :]+\|$", ln): 
            if sum(len(x) for x in buf) >= min_chars: flush()
            continue
        buf.append(ln.strip())
        if sum(len(x) for x in buf) >= max_chars: flush()
    flush(); return out

def _caption_chunks(path):
    """کپشن فریم‌ها: هر صحنه (## زمان) یک تکه؛ منبع پشتیبان با اعتماد پایین (توضیح تصویر + تفسیر)."""
    sess = path.stem; out = []; head = None; buf = []
    def flush():
        if head and buf:
            out.append({"file": path.name, "source": "caption", "heading": f"جلسه {sess} — {head}", "text": " ".join(buf).strip(), "tags": set(), "trust": TRUST["caption"]})
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.startswith("## "): flush(); head = ln[3:].strip(); buf = []
        elif ln.startswith("#"): flush(); head = None; buf = []
        elif head and ln.strip(): buf.append(ln.strip())
    flush(); return out

def load_corpus(root=ROOT, captions=True):
    """رول‌بوک (با برچسب مرجع) + خلاصه‌ی جلسه‌ها + یادداشت‌های جزوه + کپشن فریم‌ها."""
    chunks = []
    for c in load_rulebook_chunks(): c.update(source="rulebook", trust="high"); chunks.append(c)
    for p in sorted((root / "summaries").glob("*.md")): chunks += _para_chunks(p, "summary")
    for p in sorted((root / "handouts" / "notes_book2").glob("p*.md")): chunks += _para_chunks(p, "handout")
    if captions:
        for p in sorted((root / "frames_dense" / "captions").glob("[0-9][0-9].md")): chunks += _caption_chunks(p)
    return chunks

def bm25_scores(chunks, query):
    bm = BM25Okapi([toks(c["text"] + " " + c["heading"]) for c in chunks])
    return bm

def cosine_scores(emb, qv):
    emb = np.asarray(emb, dtype=np.float32); q = np.asarray(qv, dtype=np.float32)
    return (emb / (np.linalg.norm(emb, axis=1, keepdims=True) + 1e-9)) @ (q / (np.linalg.norm(q) + 1e-9))

def rrf(score_lists, weights=None, k=60, top=None):
    """Reciprocal Rank Fusion روی چند آرایه‌ی امتیاز هم‌اندازه؛ خروجی: اندیس‌ها به ترتیب نزولی."""
    n = len(score_lists[0]); weights = weights or [1.0] * len(score_lists); fused = np.zeros(n)
    for w, s in zip(weights, score_lists):
        order = np.argsort(-np.asarray(s)); ranks = np.empty(n); ranks[order] = np.arange(1, n + 1)
        fused += w / (k + ranks)
    idx = np.argsort(-fused); return list(idx[:top] if top else idx)

def search(chunks, bm, emb, qtext, qvec, k=5, w_bm25=1.0, w_emb=1.0, mode="hybrid", sources=None):
    mask = np.array([(sources is None or c["source"] in sources) for c in chunks])
    s_bm = np.asarray(bm.get_scores(toks(qtext))); s_em = cosine_scores(emb, qvec)
    s_bm = np.where(mask, s_bm, -1e9); s_em = np.where(mask, s_em, -1e9)
    if mode == "bm25": order = list(np.argsort(-s_bm))
    elif mode == "embedding": order = list(np.argsort(-s_em))
    else: order = rrf([s_bm, s_em], [w_bm25, w_emb])
    return [i for i in order if mask[i]][:k]

def evaluate(chunks, emb, qvecs, questions, ks=(3, 5, 10), sources=("rulebook",), w_bm25=1.0, w_emb=1.0):
    """hit@k برای هر حالت؛ فقط سؤال‌هایی که مرجع برچسب‌دار در رول‌بوک دارند. qvecs: {شماره‌ی سؤال: بردار}"""
    bm = BM25Okapi([toks(c["text"] + " " + c["heading"]) for c in chunks])
    res = {m: {k: 0 for k in ks} for m in ("bm25", "embedding", "hybrid")}; n = 0; miss = {m: [] for m in res}
    for q in questions:
        valid = {t for t in q["src"] if any(t in c["tags"] for c in chunks)}
        if not valid or q["n"] not in qvecs: continue
        n += 1
        for m in res:
            top = search(chunks, bm, emb, q["q"], qvecs[q["n"]], max(ks), w_bm25, w_emb, m, sources)
            for k in ks:
                got = set().union(*[chunks[i]["tags"] for i in top[:k]])
                if valid & got: res[m][k] += 1
                elif k == max(ks): miss[m].append(q["n"])
    return n, res, miss
