import json
import unittest
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch

from book_input import input as book_input


class FakeResponse(BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def fake_response(payload):
    return FakeResponse(json.dumps(payload).encode("utf-8"))


class IsbnValidationTests(unittest.TestCase):
    def test_valid_isbn10(self):
        self.assertTrue(book_input.is_valid_isbn10("080442957X"))

    def test_valid_isbn13(self):
        self.assertTrue(book_input.is_valid_isbn13("9780141187884"))

    def test_invalid_isbn13(self):
        self.assertFalse(book_input.is_valid_isbn13("9780141187885"))


class OpenLibraryLookupTests(unittest.TestCase):
    def test_isbn_lookup_normalizes_edition_and_dictionary_publishers(self):
        payload = {
            "key": "/books/OL123M",
            "works": [{"key": "/works/OL456W"}],
            "title": "Example edition",
            "authors": [{"name": "Author One"}],
            "publishers": [{"name": "Publisher One"}],
            "publish_date": "2020",
            "number_of_pages": 200,
            "cover": {"medium": "https://example.test/cover.jpg"},
        }
        with patch.object(book_input, "urlopen", return_value=fake_response(payload)):
            metadata = book_input.fetch_open_library_book("9780141187884")

        self.assertEqual(metadata["edition_id"], "OL123M")
        self.assertEqual(metadata["work_ids"], ["OL456W"])
        self.assertEqual(metadata["publishers"], ["Publisher One"])

    def test_string_publishers_and_missing_optional_metadata(self):
        metadata = book_input._parse_edition_metadata(
            "9780141187884", {"publishers": ["Publisher One", "Publisher Two"]}
        )

        self.assertEqual(metadata["publishers"], ["Publisher One", "Publisher Two"])
        self.assertEqual(metadata["authors"], [])
        self.assertIsNone(metadata["subtitle"])
        self.assertIsNone(metadata["cover_url"])

    def test_unknown_isbn_raises_lookup_error(self):
        error = HTTPError("https://openlibrary.org/isbn/unknown.json", 404, "Not found", None, None)
        with patch.object(book_input, "urlopen", side_effect=error):
            with self.assertRaises(LookupError):
                book_input.fetch_open_library_book("9780141187884")


class OpenLibrarySearchTests(unittest.TestCase):
    def test_search_with_no_results_returns_empty_list(self):
        with patch.object(book_input, "urlopen", return_value=fake_response({"docs": []})):
            self.assertEqual(book_input.search_open_library(title="No such book"), [])

    def test_search_returns_multiple_normalized_candidates(self):
        payload = {
            "docs": [
                {
                    "key": "/works/OL1W",
                    "title": "Example Book",
                    "author_name": ["Author One"],
                    "first_publish_year": 1999,
                    "isbn": ["978-0-1411-8788-4", "0141187887"],
                    "edition_count": 3,
                    "edition_key": ["OL1M"],
                },
                {
                    "key": "/works/OL2W",
                    "title": "Example Book: Revised",
                    "author_name": "Author Two",
                    "publish_year": [2001],
                    "isbn": ["9780306406157"],
                },
            ]
        }
        with patch.object(book_input, "urlopen", return_value=fake_response(payload)):
            candidates = book_input.search_open_library(title="Example Book")

        self.assertEqual(len(candidates), 2)
        self.assertEqual(candidates[0]["work_id"], "OL1W")
        self.assertEqual(candidates[0]["isbn_13"], ["9780141187884"])
        self.assertEqual(candidates[0]["isbn_10"], ["0141187887"])
        self.assertEqual(candidates[1]["authors"], ["Author Two"])


if __name__ == "__main__":
    unittest.main()
