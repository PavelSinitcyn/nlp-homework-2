"""Два независимых способа объяснить попадание статьи в ленту."""
import re
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
import snowballstemmer
from tokenizers import Tokenizer

ROOT = Path(__file__).parent
local = threading.local()


@lru_cache(maxsize=30000)
def stem(word):
    if not hasattr(local, "ru"):
        local.ru = snowballstemmer.stemmer("russian")
        local.en = snowballstemmer.stemmer("english")
    return (local.en if word.isascii() else local.ru).stemWord(word)


def tokens(text):
    return re.findall(r"[а-яa-z0-9]+", text.lower().replace("ё", "е"))


def evidence(rule, title, body):
    """Фразы должны занимать соседние позиции внутри одного поля."""
    terms = [t.strip() for t in rule["query"].split(",") if t.strip()]
    hits = []
    for term in terms:
        convert = stem if rule["mode"] == "stem" else str
        target = list(map(convert, tokens(term)))
        if not target:
            continue
        for field, text in [("заголовок", title), ("текст", body)]:
            words = tokens(text)
            keys = list(map(convert, words))
            n = len(target)
            pos = next((i for i in range(len(keys)-n+1) if keys[i:i+n] == target), None)
            if pos is not None:
                hits.append(f'«{" ".join(words[pos:pos+n])}» · {field}')
                break
    if hits and (not rule["require_all"] or len(hits) == len(terms)):
        return ("Словоформы" if rule["mode"] == "stem" else "Точное совпадение") + " · " + ", ".join(hits)


class Encoder:
    def __init__(self):
        self.lock = threading.Lock()
        self.session = None

    def encode(self, text):
        with self.lock:
            if self.session is None:
                self.tokenizer = Tokenizer.from_file(str(ROOT / "model/tokenizer.json"))
                self.tokenizer.enable_truncation(max_length=128)
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 2
                opts.inter_op_num_threads = 1
                self.session = ort.InferenceSession(str(ROOT / "model/model.onnx"), opts,
                                                    providers=["CPUExecutionProvider"])
            ids = np.array([self.tokenizer.encode("query: " + text).ids], dtype=np.int64)
            fields = {"input_ids": ids, "attention_mask": np.ones_like(ids),
                      "token_type_ids": np.zeros_like(ids)}
            result = self.session.run(None, {p.name: fields[p.name] for p in self.session.get_inputs()})
            vec = result[0][0].mean(axis=0)
            return (vec / np.linalg.norm(vec)).astype("float32").tobytes()


encoder = Encoder()


def cosine(a, b):
    return float(np.dot(np.frombuffer(a, np.float32), np.frombuffer(b, np.float32)))
