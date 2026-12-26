import os
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
import requests
from search import cosine, encoder, evidence
from sources import parse, fetch
import app


class Tests(unittest.TestCase):
    def test_keywords(self):
        r = dict(mode="stem", query="ракета, космическая станция", require_all=True)
        self.assertIn("ракеты", evidence(r, "Запуск ракеты", "На космической станции"))
        self.assertIsNone(evidence(r, "Запуск ракеты", ""))
        r.update(mode="exact", query="кот")
        self.assertIsNone(evidence(r, "бойкот", ""))
        self.assertIn("заголовок", evidence(r, "Кот!", ""))

    def test_semantics(self):
        query = encoder.encode("Освоение космоса")
        good = cosine(query, encoder.encode("Астронавты отправились на орбитальную станцию"))
        bad = cosine(query, encoder.encode("На рынке подорожали помидоры"))
        self.assertGreater(good, bad)

    def test_local_addresses(self):
        for url in ["http://127.0.0.1", "http://[::1]", "file:///etc/hosts"]:
            with self.assertRaises(ValueError):
                fetch(url)

    def test_atom(self):
        name, rows = parse(b'<feed xmlns="http://www.w3.org/2005/Atom"><title>A</title><entry><title>B</title><id>uid</id><link href="/story"/></entry></feed>', "https://example.org/a")
        self.assertEqual((name, rows[0][3]), ("A","https://example.org/story"))

    def test_restart(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app, "DB", os.path.join(tmp,"test.db")):
            app.setup()
            with app.db() as c:
                c.execute("INSERT INTO sources VALUES (2,'https://example.org/feed','Пример',0,'')")
                c.execute("INSERT INTO subs VALUES (1,2)")
            feed = b'<rss version="2.0"><channel><title>Channel</title><item><guid>X</guid><title>Test</title></item></channel></rss>'
            with patch.object(app,"fetch",return_value=feed):
                app.update(2)
                app.setup()
                app.update(2)
            with app.db() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM items JOIN subs USING(source) WHERE source=2 AND user=1").fetchone()[0],1)
