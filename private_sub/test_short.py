import sqlite3
import unittest
from unittest.mock import patch
from cryptography.fernet import Fernet
import short


class ShortTests(unittest.TestCase):
    def setUp(self):
        self.key = "b" * 64
        self.query = "target=clash&url=https%3A%2F%2Fexample.org%2Fdemo"
        self.public = short.WEB + "/sub?" + self.query
        self.private = short.WEB + "/private/" + self.key + "/sub?" + self.query
        creds = {"key": self.key, "cipher": Fernet.generate_key()}
        mock = patch.object(short, "credential", side_effect=creds.__getitem__)
        mock.start()
        self.addCleanup(mock.stop)

    def test_backend_and_key(self):
        with self.assertRaises(PermissionError):
            short.parse_target(self.private.replace(self.key, "c" * 64))
        with self.assertRaises(PermissionError):
            short.save(None, {"url": self.public})
        for link in (self.public.replace(short.WEB, short.WEB + ".example.org"),
                     self.private + "&list=true", self.private + "&target=clash",
                     self.public + "&config=file:///tmp/invalid"):
            with self.assertRaises(ValueError):
                short.parse_target(link)

    def test_encryption_and_retarget(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE links (id,name,expires,private,data,created)")
        link = short.save(conn, {"url": self.private})
        row = conn.execute("SELECT * FROM links").fetchone()
        token = link["url"].split("/")[-1]
        self.assertTrue(short.TOKEN.fullmatch(token))
        self.assertNotIn(token.encode(), row["data"])
        self.assertNotIn(b"example.org", row["data"])
        self.assertEqual(short.decrypt(row), (token, self.query))
        self.assertEqual(short.save(conn, {"url": self.public}, row), link)
        self.assertFalse(conn.execute("SELECT private FROM links").fetchone()[0])

    def test_expiration(self):
        self.assertTrue(short.active(dict(enabled=1, expires=0)))
        self.assertFalse(short.active(dict(enabled=1, expires=1)))
        self.assertFalse(short.active(dict(enabled=0, expires=0)))
