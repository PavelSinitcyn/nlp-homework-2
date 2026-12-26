"""Загрузка и проверка локальных данных multilingual-e5-small."""
from pathlib import Path
import hashlib
import urllib.request
import shutil
import ssl
import certifi

ROOT = Path(__file__).parent / "model"
ROOT.mkdir(exist_ok=True)
URL = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/main/"
FILES = {
    "model.onnx": ("onnx/model_quantized.onnx", "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193"),
    "tokenizer.json": ("tokenizer.json", "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"),
}

for name, (remote, digest) in FILES.items():
    path = ROOT / name
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
        continue
    print("Загрузка", name)
    tmp = path.with_suffix(".tmp")
    with urllib.request.urlopen(URL+remote, timeout=90, context=ssl.create_default_context(cafile=certifi.where())) as response:
        with tmp.open("wb") as file:
            shutil.copyfileobj(response, file)
    if hashlib.sha256(tmp.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Контрольная сумма {name} изменилась")
    tmp.replace(path)
