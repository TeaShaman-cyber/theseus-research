"""Concurrent report publication uses a single existing coordination issue."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
import unittest

from tools.registry_doctor import ensure_drift_issue
from test_registry_issue import drift_report


class ConcurrentTransport:
    def __init__(self):
        self.barrier = Barrier(2, timeout=5)
        self.lock = Lock()
        self.created = {}
        self.comments = {}
        self.target = {
            "number": 7,
            "state": "open",
            "title": "Implement GitHub metadata and research-line registry synchronization",
            "html_url": "https://github.com/TeaShaman-cyber/theseus-research/issues/7",
        }

    def request(self, method, path, body=None):
        base = "/repos/TeaShaman-cyber/theseus-research/issues"
        if method == "GET" and path in (base + "?state=open&per_page=100", base + "/7"):
            self.barrier.wait()
            return [] if "?" in path else dict(self.target)
        with self.lock:
            if method == "POST" and path == base:
                number = 100 + len(self.created)
                self.created[number] = {"number": number, **body}
                return {"number": number}
            if method == "POST" and path == base + "/7/comments":
                number = 200 + len(self.comments)
                self.comments[number] = {"id": number, **body}
                return {"id": number}
            if method == "GET" and path.startswith(base + "/comments/"):
                return dict(self.comments[int(path.rsplit("/", 1)[1])])
            if method == "GET" and path.startswith(base + "/"):
                return dict(self.created[int(path.rsplit("/", 1)[1])])
        raise AssertionError((method, path))


class ConcurrentRegistryPublicationTests(unittest.TestCase):
    def test_overlapping_reports_never_create_issues(self):
        transport = ConcurrentTransport()
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(ensure_drift_issue,
                                   "TeaShaman-cyber/theseus-research",
                                   drift_report(), transport) for _ in range(2)]
            results = [f.result(timeout=10) for f in futures]
        self.assertEqual({}, transport.created)
        self.assertEqual(2, len(transport.comments))
        self.assertEqual([7, 7], [r["issue_number"] for r in results])
        self.assertEqual(["commented", "commented"], [r["action"] for r in results])
