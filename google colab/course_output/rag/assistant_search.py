"""لایه‌ی جست‌وجوی دستیار: اول رول‌بوک (اعتماد بالا)، سپس منابع مکمل (خلاصه/جزوه؛ اعتماد متوسط).
ایندکس از rag/index/<مدل>/ (ساخته‌شده با نوت‌بوک Colab) خوانده می‌شود؛ chunkها از meta.jsonl می‌آیند، نه از فایل‌های فعلی
(پس با ایندکس هم‌خوان است). بدون مدل embedding، خودکار BM25 تنها استفاده می‌شود.
استفاده (آفلاین، فقط BM25):  python3 -I rag/assistant_search.py "سؤال"
در دستیار: retrieve(query, embed_fn=lambda q: model.encode(['query: '+q], normalize_embeddings=True)[0])  # برای e5"""
import json, sys, pathlib
import numpy as np
from rank_bm25 import BM25Okapi
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hybrid as H   # noqa: E402

LABEL = {"rulebook": "قاعده‌نامه | اعتماد بالا", "summary": "خلاصه‌ی جلسه | اعتماد متوسط", "handout": "جزوه | اعتماد متوسط", "caption": "توضیح تصویر چارت | اعتماد پایین (فقط کمکی)"}

def load_index(model_dir=None):
    d = pathlib.Path(model_dir) if model_dir else sorted((HERE / "index").glob("*"))[0]
    chunks = []
    for ln in (d / "meta.jsonl").read_text(encoding="utf-8").splitlines():
        m = json.loads(ln); m["tags"] = set(m["tags"]); chunks.append(m)
    emb = np.load(d / "emb.npy").astype(np.float32)
    bm = BM25Okapi([H.toks(c["text"] + " " + c["heading"]) for c in chunks])
    return {"chunks": chunks, "emb": emb, "bm": bm, "dir": str(d)}

def retrieve(query, idx, embed_fn=None, k_primary=4, k_support=3):
    """خروجی: {'primary': [...رول‌بوک...], 'support': [...خلاصه/جزوه...], 'mode': 'hybrid'|'bm25'}"""
    ch, bm, emb = idx["chunks"], idx["bm"], idx["emb"]
    mode = "hybrid" if embed_fn else "bm25"
    qv = embed_fn(query) if embed_fn else np.zeros(emb.shape[1], dtype=np.float32)
    out = {"mode": mode}
    for key, srcs, k in (("primary", {"rulebook"}, k_primary), ("support", {"summary", "handout", "caption"}, k_support)):
        top = H.search(ch, bm, emb, query, qv, k, mode=mode, sources=srcs)
        out[key] = [{"source": ch[i]["source"], "trust": ch[i]["trust"], "file": ch[i]["file"], "heading": ch[i]["heading"],
                     "tags": sorted(ch[i]["tags"]), "text": ch[i]["text"]} for i in top]
    return out

def format_context(res):
    """بلوک متنی برای پرامپت LLM؛ قاعده‌نامه همیشه اول و برنده‌ی تضاد است."""
    def blk(items):
        return "\n".join(f"- [{LABEL[x['source']]} | {x['file']}{' | ' + ','.join(x['tags']) if x['tags'] else ''}] {x['text']}" for x in items)
    return ("## منبع اصلی (قاعده‌نامه) — در تضاد، همین برنده است\n" + blk(res["primary"]) +
            "\n\n## منابع مکمل — فقط برای توضیح/مثال؛ اگر با بالا نمی‌خواند، به تضاد اشاره کن و از قاعده‌نامه پیروی کن\n" + blk(res["support"]))

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "پین‌بار معتبر چیست؟"
    r = retrieve(q, load_index()); print("mode:", r["mode"]); print(format_context(r)[:3500])
