"""Resolve a new release from its verified artifact while pip's index is stale."""

import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "published_gui_resolver", ROOT / "scripts/resolve-qt-lock.py"
)
assert SPEC is not None and SPEC.loader is not None
RESOLVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RESOLVER)


class PublishedWheelTests(unittest.TestCase):
    def setUp(self):
        self.filename = "pycab_qt_nogpio-2.17.8-py3-none-any.whl"
        self.url = "https://files.pythonhosted.org/packages/fixture/" + self.filename
        self.digest = "ab" * 32
        # PyPI uses this exact spelling for the artifact type field.
        # noinspection SpellCheckingInspection
        self.artifact = {
            "filename": self.filename,
            "packagetype": "bdist_wheel",
            "yanked": False,
            "url": self.url,
            "digests": {"sha256": self.digest},
        }
        self.release = {"info": {"version": "2.17.8"}, "urls": [self.artifact]}

    def resolve(self):
        with patch.object(
            RESOLVER.urllib.request,
            "urlopen",
            return_value=io.BytesIO(json.dumps(self.release).encode()),
        ) as request:
            result = RESOLVER.published_gui_requirement("2.17.8")
        request.assert_called_once_with(
            "https://pypi.org/pypi/pycab-qt-nogpio/2.17.8/json", timeout=30
        )
        return result

    def test_direct_wheel_is_bound_to_the_published_hash_without_index_lookup(self):
        self.assertEqual(
            self.resolve(), f"pycab-qt-nogpio[voice] @ {self.url}#sha256={self.digest}"
        )

    def test_yanked_missing_or_duplicate_wheels_are_rejected(self):
        for artifacts in ([], [dict(self.artifact, yanked=True)], [self.artifact] * 2):
            with self.subTest(artifacts=artifacts):
                self.release["urls"] = artifacts
                with self.assertRaisesRegex(ValueError, "one usable"):
                    self.resolve()

    def test_incorrect_release_version_is_rejected(self):
        self.release["info"]["version"] = "2.17.7"
        with self.assertRaisesRegex(ValueError, "requested version"):
            self.resolve()

    def test_untrusted_or_ambiguous_artifact_urls_are_rejected(self):
        for url in (
            self.url.replace("https:", "http:"),
            self.url.replace("files.pythonhosted.org", "example.test"),
            self.url + "?other=1",
            self.url + "#other",
            self.url.replace("2.17.8", "2.17.7"),
        ):
            with self.subTest(url=url):
                self.artifact["url"] = url
                with self.assertRaisesRegex(ValueError, "URL or SHA-256"):
                    self.resolve()

    def test_missing_or_invalid_hash_is_rejected(self):
        for hashes in ({}, {"sha256": "abc"}, {"sha256": "z" * 64}):
            with self.subTest(hashes=hashes):
                self.artifact["digests"] = hashes
                with self.assertRaisesRegex(ValueError, "URL or SHA-256"):
                    self.resolve()
