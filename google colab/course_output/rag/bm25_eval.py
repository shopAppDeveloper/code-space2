"""بازیابی واژگانی BM25 آفلاین روی رول‌بوک + ارزیابی با سؤال‌های طلایی.
اجرا:  python3 -I rag/bm25_eval.py   (از پوشه‌ی course_output)
نیاز: pip install rank_bm25
فقط بازیابی را می‌سنجد (آیا قاعده‌ی درست در top-k می‌آید)؛ پاسخ‌دهی LLM جداست."""
import re, sys, json, pathlib, unicodedata
from rank_bm25 import BM25Okapi

ROOT = pathlib.Path(__file__).resolve().parent.parent
VARIANTS = {  # املای large-v3/Taraneh -> نرمال (GLOSSARY_corrections.md)
    "استاب": "استاپ", "استاف": "استاپ", "ماجور": "ماژور", "ایتیار": "atr", "ای تی آر": "atr",
    "تیپی": "tp", "رینج": "رنج", "اینگلف": "اینگالف", "پیپت": "پیپ", "اردر بلاک": "ob",
}
def norm(s):
    s = unicodedata.normalize("NFKC", s).replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    s = re.sub(r"[\u064b-\u065f\u0640]", "", s).lower()
    s = s.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٫", "0123456789."))
    for a, b in VARIANTS.items(): s = s.replace(a, b)
    return s
SUF = ("ها", "های", "ای", "ی", "ان", "ات", "تر", "ین")
def toks(s):
    out = []
    for w in re.findall(r"[\w.]+", norm(s)):
        for suf in SUF:
            if len(w) > len(suf) + 2 and w.endswith(suf): w = w[: -len(suf)]; break
        out.append(w)
    return out + [a + "_" + b for a, b in zip(out, out[1:])]

def tags_for(fname, heading, line, section=""):
    tags = set(); m = re.match(r"\|\s*([A-E]-\d+)\s*\|", line)
    if m: tags.add(m.group(1))
    h = re.match(r"#+\s*([A-E]\d)\b", heading)
    if h: tags.add(h.group(1))
    if fname.endswith("D_conflicts_decisions.md"):
        m = re.match(r"\|\s*(\d+)\s*\|", line)
        if m: tags.add("D#" + m.group(1))
    if "RULEBOOK_E" in fname:
        m = re.match(r"\|\s*(\d+)\s*\|", line)
        if m and "E2" in heading: tags.add("E2#" + m.group(1))
        h2 = re.match(r"#+\s*(E[123])\b", section or heading)   # بخش E1/E2/E3 (نه زیرعنوان)
        if h2: tags.add(h2.group(1))
    return tags

def load_chunks():
    chunks = []
    for f in sorted((ROOT / "rulebook").glob("RULEBOOK_*.md")):
        heading = ""; section = ""
        for ln in f.read_text(encoding="utf-8").splitlines():
            if ln.startswith("#"): heading = ln
            if ln.startswith("## "): section = ln
            if len(ln.strip()) > 25 and (ln.startswith("|") or ln.lstrip().startswith(("-", "•", "+", "1", "2", "3"))) and not re.match(r"\|[-| ]+\|$", ln):
                chunks.append({"file": f.name, "heading": heading, "text": ln, "tags": tags_for(f.name, heading, ln, section)})
    return chunks

def load_questions():
    qs = []
    for ln in (ROOT / "tests" / "GOLDEN_QUESTIONS_v0.md").read_text(encoding="utf-8").splitlines():
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if len(c) == 6 and c[0].isdigit():
            src = set()
            for m in re.findall(r"[A-E]-\d+|\bB\d\b|\bA\d\b|E2#\d+|\bE1\b|\bD#\d+", c[5]): src.add(m)
            qs.append({"n": int(c[0]), "type": c[1], "q": c[2], "src": src, "expect": c[3]})
    return qs

if __name__ == "__main__":
    k = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    chunks = load_chunks(); bm = BM25Okapi([toks(c["text"] + " " + c["heading"]) for c in chunks])
    qs = [q for q in load_questions() if q["type"] != "G" or q["src"]]
    hit = miss = skip = 0; rows = []
    for q in qs:
        valid = {t for t in q["src"] if any(t in c["tags"] for c in chunks)}
        if not valid: skip += 1; rows.append((q["n"], "skip(no-tag)", sorted(q["src"]))); continue
        sc = bm.get_scores(toks(q["q"])); top = sorted(range(len(chunks)), key=lambda i: -sc[i])[:k]
        got = set().union(*[chunks[i]["tags"] for i in top])
        ok = bool(valid & got); hit += ok; miss += (not ok)
        rows.append((q["n"], "HIT" if ok else "MISS", sorted(q["src"])))
    n = hit + miss
    print(f"chunks={len(chunks)} questions={len(qs)} evaluated={n} skipped={skip} hit@{k}={hit}/{n}={hit/max(n,1):.0%}")
    for r in rows:
        if r[1] != "HIT": print(*r)
