"""Полная репетиция на временной БД. С --live проверяет внешний канал."""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from xml.etree import ElementTree as ET
import requests


def run():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    a, b = requests.Session(), requests.Session()

    def post(session, path, **data):
        response = session.post(url+"api/"+path, json=data, headers={"X-Spektr":"1"}, timeout=120)
        assert response.ok, response.text
        return response.json()

    def state(session):
        return session.get(url+"api/state", timeout=60).json()

    def start():
        process = subprocess.Popen([sys.executable,"-m","uvicorn","app:app","--port",str(port),"--no-access-log"])
        for _ in range(160):
            if process.poll() is not None:
                raise RuntimeError("Ошибка запуска")
            try:
                if requests.get(url,timeout=2).ok:
                    return process
            except requests.RequestException:
                time.sleep(1)
        process.terminate()
        raise TimeoutError()

    with tempfile.TemporaryDirectory() as tmp:
        os.environ["SPEKTR_DB"] = str(Path(tmp) / "test.db")
        process = start()
        try:
            for name, session in [("alpha",a),("beta",b)]:
                post(session, "login", name=name, password="example-pass", register=True)
                assert state(session)["items"] == []
            post(a,"rules",name="Запуски",query="Астронавты",mode="exact")
            post(b,"rules",name="Еда",query="помидор",mode="stem")
            post(a,"publish", title="Астронавты отправились на орбитальную станцию",
                 body="Экипаж проведёт на борту полгода.")
            post(b,"publish", title="На рынке подорожали помидоры", body="Цены выросли.")
            assert len(ET.fromstring(a.get(url+"rss.xml").content).findall("./channel/item")) == 8
            first, second = state(a),state(b)
            assert len(first["items"]) == len(second["items"]) == 1
            assert first["items"][0]["id"] != second["items"][0]["id"]
            post(b,"delete/"+str(first["rules"][0]["id"]))
            assert len(state(a)["rules"]) == 1
            print("Два пользователя, изоляция, публикация в RSS и фильтрация: OK",flush=True)
            post(b,"rules",name="Тема",query="Освоение космоса",mode="semantic",threshold=0.82)
            for _ in range(100):
                info = state(b)
                if info["pending"] == 0:
                    break
                time.sleep(1)
            assert not info["pending"] and not info["error"], info["error"]
            item = next(i for i in info["items"] if i["title"].startswith("Астронавты"))
            print(item["reasons"],flush=True)
            assert all(r["name"]!="Тема" for i in info["items"] if "помидоры" in i["title"] for r in i["reasons"])
            post(b,"unsubscribe/1")
            assert state(b)["items"]==[] and state(a)["items"]
            if "--live" in sys.argv:
                post(a,"subscribe",url="https://habr.com/ru/rss/articles/?fl=ru")
                post(a,"rules",name="Пример",mode="exact",query="в, на, и, для")
                assert any(i["source"]!=1 for i in state(a)["items"])
            process.terminate()
            process.wait(timeout=45)
            process=start()
            assert state(a)["name"]=="alpha" and state(b)["sources"]==[]
            assert len(state(a)["sources"])==(2 if "--live" in sys.argv else 1)
            assert state(a)["items"]
            print("Перезапуск и сохранение подписок: OK",flush=True)
        finally:
            process.terminate()
            process.wait(timeout=45)


if __name__=="__main__":
    run()
