"""Runbook search: BM25 over runbook sections, so every suggestion cites its source."""
import math
import os
import re
from dataclasses import dataclass

_STOP = set("the a an and or of to in on at is are was were it its for with this that be been has have had i we you they our your from by as not no do does did can could will would please".split())


def tokenize(text):
    tokens = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in _STOP or len(w) < 2:
            continue
        for suffix in ("ing", "ed", "es", "s"):
            if w.endswith(suffix) and len(w) - len(suffix) >= 3:
                w = w[: -len(suffix)]
                break
        tokens.append(w)
    return tokens


@dataclass
class Section:
    doc: str
    title: str          # runbook title
    heading: str        # section heading
    text: str
    tokens: list

    @property
    def cite(self):
        return f"{self.doc}#{re.sub(r'[^a-z]+', '-', self.heading.lower()).strip('-')}"


def load_sections(directory):
    sections = []
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".md"):
            continue
        with open(os.path.join(directory, name), encoding="utf-8") as fh:
            body = fh.read()
        title = re.search(r"^#\s+(.+)$", body, re.M).group(1).strip()
        parts = re.split(r"^##\s+", body, flags=re.M)[1:]
        for part in parts:
            heading, _, text = part.partition("\n")
            text = text.strip()
            sections.append(Section(name, title, heading.strip(), text, tokenize(f"{title} {heading} {text}")))
    return sections


class KnowledgeBase:
    def __init__(self, directory, k1=1.5, b=0.75):
        self.sections = load_sections(directory)
        self.k1, self.b = k1, b
        n = len(self.sections)
        self.avg_len = sum(len(s.tokens) for s in self.sections) / max(n, 1)
        df = {}
        for s in self.sections:
            for t in set(s.tokens):
                df[t] = df.get(t, 0) + 1
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def _score(self, query_tokens, section):
        score, length = 0.0, len(section.tokens)
        for t in set(query_tokens):
            f = section.tokens.count(t)
            if not f:
                continue
            score += self.idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * length / self.avg_len))
        return score

    def search(self, query, top_k=3):
        q = tokenize(query)
        scored = [(self._score(q, s), s) for s in self.sections]
        scored = [(sc, s) for sc, s in scored if sc > 0]
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:top_k]

    def guidance_for(self, query):
        """Best runbook for the query: its safe checks and when to escalate."""
        hits = self.search(query, top_k=6)
        if not hits:
            return None
        best_score, best = hits[0]
        doc_sections = {s.heading.lower(): s for s in self.sections if s.doc == best.doc}
        steps = doc_sections.get("safe checks")
        escalate = doc_sections.get("escalate when")
        return {
            "runbook": best.title,
            "doc": best.doc,
            "score": round(best_score, 2),
            "steps": [re.sub(r"^\d+\.\s*", "", ln).strip() for ln in (steps.text.splitlines() if steps else []) if ln.strip()],
            "escalate_when": escalate.text if escalate else "",
            "citations": [x.cite for x in (steps, escalate) if x],
        }
