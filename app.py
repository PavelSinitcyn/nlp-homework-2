import os
import sqlite3
import time
import secrets
import hashlib
import threading
import hmac
from html import escape
from pathlib import Path
from contextlib import contextmanager, asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from search import encoder, evidence, cosine, tokens
from sources import fetch, parse, rss

ROOT = Path(__file__).parent
DB = os.getenv("SPEKTR_DB", str(ROOT / "spektr.db"))
wake = threading.Event()
stop = threading.Event()
update_lock = threading.Lock()
model_error = ""


@contextmanager
def db():
    conn = sqlite3.connect(DB, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def setup():
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT UNIQUE, password TEXT);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user INTEGER REFERENCES users, expires INTEGER);
        CREATE TABLE IF NOT EXISTS sources(id INTEGER PRIMARY KEY, url TEXT UNIQUE, name TEXT, checked INTEGER DEFAULT 0, error TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS subs(user INTEGER REFERENCES users, source INTEGER REFERENCES sources, PRIMARY KEY(user,source));
        CREATE TABLE IF NOT EXISTS rules(id INTEGER PRIMARY KEY, user INTEGER REFERENCES users, name TEXT, mode TEXT,
            query TEXT, require_all INTEGER, threshold REAL, enabled INTEGER DEFAULT 1, vec BLOB);
        CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY, title TEXT, body TEXT, ts INTEGER);
        CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY AUTOINCREMENT, source INTEGER REFERENCES sources,
            guid TEXT, title TEXT, body TEXT, url TEXT, ts INTEGER, vec BLOB, UNIQUE(source,guid));
        CREATE TABLE IF NOT EXISTS saved(user INTEGER REFERENCES users, item INTEGER REFERENCES items ON DELETE CASCADE,
            PRIMARY KEY(user,item));
        """)
        if not c.execute("SELECT id FROM users WHERE id=1").fetchone():
            c.execute("INSERT INTO users VALUES(1,'Демо',NULL)")
            c.execute("INSERT INTO sources(id,url,name) VALUES(1,'/rss.xml','Редакция Спектра')")
            c.execute("INSERT INTO subs VALUES(1,1)")
            for name, mode, query in [
                ("Технологии", "stem", "нейросеть, робот, процессор, искусственный интеллект"),
                ("Космос", "stem", "орбита, спутник, космос"),
                ("Экология", "stem", "ветропарк, энергия, переработка"),
                ("Наука", "semantic", "Научные открытия и исследования ученых")]:
                c.execute("INSERT INTO rules(user,name,mode,query,require_all,threshold) VALUES(1,?,?,?,0,0.81)",
                          (name, mode, query))
            posts = [
                ("Нейросеть научилась предсказывать погоду на неделю вперёд", "Исследователи обучили модель на архиве метеонаблюдений. Она строит прогноз температуры и осадков за несколько секунд."),
                ("Телескоп на орбите передал первые снимки далёких галактик", "Новый спутник начал обзор неба. Астрономы изучат, как формировались звёзды в ранней Вселенной."),
                ("На побережье открылся первый морской ветропарк", "Ветровые турбины обеспечат чистой энергией несколько прибрежных посёлков. Излишки поступят в городскую сеть."),
                ("Робот помогает биологам изучать морское дно", "Подводный аппарат снимает рифы и собирает образцы воды на глубине до тысячи метров."),
                ("Город открыл пункты переработки электроники", "Теперь жители могут сдать старые устройства в районных библиотеках."),
                ("В театре состоялась премьера нового спектакля", "Зрители встретили актёров продолжительными аплодисментами.")]
            for i, (title, body) in enumerate(posts):
                c.execute("INSERT INTO posts(title,body,ts) VALUES(?,?,?)",
                          (title, body, int(time.time()) - 420 - i*1860))
    update(1)


def channel(base="/"):
    with db() as c:
        return rss(c.execute("SELECT * FROM posts ORDER BY id DESC LIMIT 80"), base)


def update(sid, supplied=None):
    with update_lock, db() as c:
        url = c.execute("SELECT url FROM sources WHERE id=?", (sid,)).fetchone()[0]
        try:
            name, items = supplied or parse(channel() if sid == 1 else fetch(url), url)
            for item in reversed(items):
                c.execute("""INSERT INTO items(source,guid,title,body,url,ts) VALUES(?,?,?,?,?,?)
                    ON CONFLICT(source,guid) DO UPDATE SET title=excluded.title,body=excluded.body,
                    url=excluded.url,vec=NULL WHERE items.title!=excluded.title OR items.body!=excluded.body
                    OR items.url!=excluded.url""", (sid, *item))
            c.execute("""DELETE FROM items WHERE source=? AND id NOT IN
                (SELECT id FROM items WHERE source=? ORDER BY ts DESC,id DESC LIMIT 250)
                AND id NOT IN (SELECT item FROM saved)""", (sid, sid))
            error = ""
        except Exception as exc:
            name = None
            error = str(exc)[:180]
        c.execute("UPDATE sources SET name=coalesce(?,name),checked=?,error=? WHERE id=?",
                  (name, int(time.time()), error, sid))
    wake.set()


def poll():
    while not stop.is_set():
        with db() as c:
            ids = c.execute("""SELECT DISTINCT source FROM subs JOIN sources ON sources.id=subs.source
                               WHERE source!=1 AND checked<?""", (time.time()-120,)).fetchall()
        for row in ids:
            if stop.is_set():
                return
            update(row[0])
        stop.wait(5)


def embeddings():
    global model_error
    while not stop.is_set():
        wake.clear()
        with db() as c:
            row = c.execute("""SELECT i.id,i.title,i.body FROM items i WHERE i.vec IS NULL
                AND EXISTS (SELECT 1 FROM subs s JOIN rules r ON s.user=r.user
                WHERE s.source=i.source AND r.mode='semantic' AND r.enabled=1)
                ORDER BY i.ts DESC,i.id DESC LIMIT 1""").fetchone()
        if not row:
            wake.wait(10)
            continue
        try:
            vec = encoder.encode(row["title"] + ". " + row["body"])
            with db() as c:
                c.execute("UPDATE items SET vec=? WHERE id=? AND title=? AND body=?", (vec, *row))
            model_error = ""
        except Exception as exc:
            model_error = f"Ошибка модели E5: {str(exc)[:140]}"
            stop.wait(15)


@asynccontextmanager
async def lifespan(app):
    setup()
    stop.clear()
    threads = [threading.Thread(target=f, daemon=True) for f in (poll, embeddings)]
    for thread in threads:
        thread.start()
    yield
    stop.set()
    wake.set()
    for thread in threads:
        thread.join(timeout=3)


app = FastAPI(title="Спектр RSS", lifespan=lifespan)


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.method != "GET" and (request.headers.get("sec-fetch-site") == "cross-site"
                                    or request.headers.get("x-spektr") != "1"):
        return Response(status_code=403)
    result = await call_next(request)
    result.headers["X-Content-Type-Options"] = "nosniff"
    result.headers["Cache-Control"] = "no-store"
    return result


def user(req, c):
    token = req.cookies.get("sid")
    if not token:
        return 1
    row = c.execute("SELECT user FROM sessions WHERE token=? AND expires>?", (token, time.time())).fetchone()
    return row[0] if row else 1


class Login(BaseModel):
    name: str = Field(max_length=40)
    password: str = Field(min_length=6, max_length=128)
    sign_up: bool = Field(False, alias="register")


@app.post("/api/login")
def login(data: Login, response: Response):
    name = data.name.strip().casefold()
    if not name or name == "демо":
        raise HTTPException(400, "Выберите другое имя")
    with db() as c:
        row = c.execute("SELECT * FROM users WHERE name=?", (name,)).fetchone()
        if data.sign_up and row:
            raise HTTPException(409, "Это имя уже занято")
        if not data.sign_up and not row:
            raise HTTPException(403, "Проверьте имя и пароль")
        salt = secrets.token_hex(16) if data.sign_up else row["password"].split(":")[0]
        pwd = salt + ":" + hashlib.pbkdf2_hmac("sha256", data.password.encode(), salt.encode(), 600000).hex()
        if data.sign_up:
            uid = c.execute("INSERT INTO users(name,password) VALUES(?,?)", (name,pwd)).lastrowid
            c.execute("INSERT INTO subs VALUES(?,1)", (uid,))
        elif hmac.compare_digest(pwd, row["password"]):
            uid = row["id"]
        else:
            raise HTTPException(403, "Проверьте имя и пароль")
        token = secrets.token_urlsafe(32)
        c.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
        c.execute("INSERT INTO sessions VALUES(?,?,?)", (token,uid,int(time.time())+604800))
        response.set_cookie("sid", token, httponly=True, samesite="strict", max_age=604800)


@app.post("/api/logout")
def logout(req: Request, response: Response):
    with db() as c:
        c.execute("DELETE FROM sessions WHERE token=?", (req.cookies.get("sid"),))
    response.delete_cookie("sid")


class Rule(BaseModel):
    name: str = Field(max_length=50)
    query: str = Field(min_length=1, max_length=300)
    mode: Literal["exact","stem","semantic"]
    require_all: bool = False
    threshold: float = Field(default=0.82, ge=0, le=1)
    id: int = 0


@app.post("/api/rules")
def save_rule(data: Rule, req: Request):
    if not tokens(data.query):
        raise HTTPException(400, "Введите слова или описание темы")
    args = (data.name.strip() or data.query.strip()[:50], data.mode, data.query.strip(),
            data.require_all, data.threshold, encoder.encode(data.query.strip()) if data.mode=="semantic" else None)
    with db() as c:
        uid = user(req,c)
        if data.id:
            c.execute("""UPDATE rules SET name=?,mode=?,query=?,require_all=?,threshold=?,vec=?
                         WHERE user=? AND id=?""", (*args,uid,data.id))
        else:
            c.execute("INSERT INTO rules(name,mode,query,require_all,threshold,vec,user) VALUES(?,?,?,?,?,?,?)", (*args,uid))
    wake.set()


@app.post("/api/{action}/{idx:int}")
def change(action: str, idx: int, req: Request):
    with db() as c:
        uid = user(req,c)
        if action == "toggle":
            c.execute("UPDATE rules SET enabled=1-enabled WHERE id=? AND user=?", (idx,uid))
        elif action == "delete":
            c.execute("DELETE FROM rules WHERE id=? AND user=?", (idx,uid))
        elif action == "unsubscribe":
            c.execute("DELETE FROM subs WHERE source=? AND user=?", (idx,uid))
        elif action == "save":
            if not c.execute("DELETE FROM saved WHERE item=? AND user=?", (idx,uid)).rowcount:
                c.execute("""INSERT OR IGNORE INTO saved SELECT ?,id FROM items
                          WHERE id=? AND source IN (SELECT source FROM subs WHERE user=?)""",(uid,idx,uid))
        elif action == "refresh":
            c.execute("UPDATE sources SET checked=0 WHERE id IN (SELECT source FROM subs WHERE user=?) AND id!=1", (uid,))
        else:
            raise HTTPException(404)
    wake.set()


class Source(BaseModel):
    url: str = Field(max_length=1600)


@app.post("/api/subscribe")
def subscribe(data: Source, req: Request):
    url = data.url.strip()
    if url in ("/rss.xml", str(req.base_url)+"rss.xml"):
        sid = 1
    else:
        try:
            parsed = parse(fetch(url), url)
        except Exception as exc:
            raise HTTPException(400, "Не удалось подключить канал. " + str(exc)[:160])
        with db() as c:
            c.execute("INSERT OR IGNORE INTO sources(url,name) VALUES(?,?)", (url,parsed[0]))
            sid = c.execute("SELECT id FROM sources WHERE url=?", (url,)).fetchone()[0]
        update(sid, parsed)
    with db() as c:
        c.execute("INSERT OR IGNORE INTO subs VALUES(?,?)", (user(req,c),sid))
    wake.set()
    return {"id":sid}


class Post(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)


@app.post("/api/publish")
def publish(post: Post):
    if not post.title.strip() or not post.body.strip() or any(ord(x)<32 and x not in "\r\n\t" for x in post.title+post.body):
        raise HTTPException(400,"Заполните заголовок и текст")
    with db() as c:
        pid = c.execute("INSERT INTO posts(title,body,ts) VALUES(?,?,?)",
                        (post.title.strip(),post.body.strip(),int(time.time()))).lastrowid
    update(1)
    return {"id":pid}


@app.get("/rss.xml")
def xml(req: Request):
    return Response(channel(str(req.base_url)), media_type="application/rss+xml; charset=utf-8")


@app.get("/posts/{pid}", response_class=HTMLResponse)
def read_post(pid: int):
    with db() as c:
        post = c.execute("SELECT * FROM posts WHERE id=?", (pid,)).fetchone()
    if not post:
        raise HTTPException(404)
    return f"""<!doctype html><meta charset=utf-8><title>{escape(post['title'])}</title>
    <body style="max-width:680px;margin:10vh auto;font:20px/1.6 system-ui;padding:20px">
    <a href="/">← Спектр</a><h1>{escape(post['title'])}</h1><p style="white-space:pre-wrap">{escape(post['body'])}</p>"""


@app.get("/api/state")
def state(req: Request):
    with db() as c:
        uid = user(req,c)
        name = c.execute("SELECT name FROM users WHERE id=?", (uid,)).fetchone()[0]
        sources = list(map(dict,c.execute("""SELECT s.*,count(i.id) AS total FROM sources s JOIN subs u
            ON u.source=s.id LEFT JOIN items i ON i.source=s.id WHERE u.user=? GROUP BY s.id""",(uid,))))
        rules = list(map(dict,c.execute("SELECT * FROM rules WHERE user=? ORDER BY id",(uid,))))
        rows = c.execute("""SELECT i.*,s.item IS NOT NULL AS saved FROM items i JOIN subs u ON u.source=i.source
            LEFT JOIN saved s ON s.item=i.id AND s.user=u.user WHERE u.user=? ORDER BY i.ts DESC,i.id DESC""",(uid,)).fetchall()
    active = [r for r in rules if r["enabled"]]
    semantic = [r for r in active if r["mode"]=="semantic"]
    for r in semantic:
        if not r["vec"] and not model_error and any(row["vec"] for row in rows):
            r["vec"] = encoder.encode(r["query"])
            with db() as c:
                c.execute("UPDATE rules SET vec=? WHERE id=? AND query=?",(r["vec"],r["id"],r["query"]))
    items = []
    for row in rows:
        reasons = []
        for r in active:
            if r["mode"]=="semantic":
                if not row["vec"] or not r["vec"]:
                    continue
                sim = cosine(r["vec"],row["vec"])
                reason = f"E5 · косинус {sim:.4f} ≥ {r['threshold']:.2f}" if sim>=r["threshold"] else None
            else:
                reason = evidence(r,row["title"],row["body"])
            if reason:
                reasons.append(dict(id=r["id"],name=r["name"],detail=reason))
        if reasons:
            item = dict(row)
            for k in ("vec","guid"):
                del item[k]
            item["reasons"] = reasons
            items.append(item)
    for r in rules:
        del r["vec"]
    return dict(name=name,demo=uid==1,rules=rules,sources=sources,items=items,
                pending=sum(row["vec"] is None for row in rows) if semantic else 0,
                error=model_error if semantic else "")


app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="ui")
