import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import urlopen


def _value_if_text(value):
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _first_text(value):
    if isinstance(value, list):
        for item in value:
            text = _value_if_text(item)
            if text:
                return text
        return None
    return _value_if_text(value)


def _text_list(value):
    """Normalize Open Library string-or-{'name': string} list fields."""
    if isinstance(value, (str, dict)):
        value = [value]
    if not isinstance(value, list):
        return []

    normalized = []
    for item in value:
        if isinstance(item, str):
            text = _value_if_text(item)
        elif isinstance(item, dict):
            text = _value_if_text(item.get("name"))
        else:
            text = None
        if text:
            normalized.append(text)
    return normalized


def _open_library_ids(value, prefix):
    """Normalize keys such as '/works/OL123W' to 'OL123W'."""
    if isinstance(value, (str, dict)):
        value = [value]
    if not isinstance(value, list):
        return []

    ids = []
    for item in value:
        if isinstance(item, str):
            key = item
        elif isinstance(item, dict):
            key = item.get("key")
        else:
            key = None
        if isinstance(key, str):
            identifier = key.rsplit("/", 1)[-1] if key.startswith(prefix) else key
            if identifier and identifier not in ids:
                ids.append(identifier)
    return ids


def _cover_url(value):
    if not isinstance(value, dict):
        return None
    for size in ("large", "medium", "small"):
        url = _value_if_text(value.get(size))
        if url:
            return url
    return None


def _isbn_values(value, length):
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []

    isbns = []
    for item in value:
        if not isinstance(item, str):
            continue
        normalized = item.replace("-", "").replace(" ", "")
        if len(normalized) == length and normalized.isdigit() and normalized not in isbns:
            isbns.append(normalized)
    return isbns


def _request_open_library_json(url, not_found_message=None):
    try:
        with urlopen(url, timeout=10) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code == 404 and not_found_message:
            raise LookupError(not_found_message) from error
        raise RuntimeError(f"Open Library request failed with HTTP status {error.code}.") from error
    except URLError as error:
        raise RuntimeError("Could not connect to Open Library.") from error
    except json.JSONDecodeError as error:
        raise ValueError("Open Library returned an invalid JSON response.") from error


def _parse_edition_metadata(isbn, book_data):
    """Return edition metadata without treating work data as edition data."""
    if not isinstance(book_data, dict):
        raise ValueError("Open Library returned an unexpected book response.")

    edition_ids = _open_library_ids(book_data.get("key"), "/books/")
    pages = book_data.get("number_of_pages")
    return {
        "isbn": isbn,
        "edition_id": edition_ids[0] if edition_ids else None,
        "work_ids": _open_library_ids(book_data.get("works"), "/works/"),
        "title": _value_if_text(book_data.get("title")),
        "subtitle": _value_if_text(book_data.get("subtitle")),
        "authors": _text_list(book_data.get("authors")),
        "publishers": _text_list(book_data.get("publishers")),
        "publish_date": _first_text(book_data.get("publish_date")),
        "number_of_pages": pages if isinstance(pages, int) else None,
        "cover_url": _cover_url(book_data.get("cover")),
    }


def fetch_open_library_book(isbn):
    """Look up an ISBN edition and return normalized edition-level metadata."""
    url = f"https://openlibrary.org/isbn/{quote(isbn)}.json"
    book_data = _request_open_library_json(
        url, f"No Open Library record found for ISBN {isbn}."
    )
    if not book_data or (isinstance(book_data, dict) and _value_if_text(book_data.get("error"))):
        raise LookupError(f"No Open Library record found for ISBN {isbn}.")
    return _parse_edition_metadata(isbn, book_data)


def _parse_search_candidate(candidate):
    if not isinstance(candidate, dict):
        return None

    publication_year = candidate.get("first_publish_year")
    if not isinstance(publication_year, int):
        years = candidate.get("publish_year")
        publication_year = next((year for year in years if isinstance(year, int)), None) \
            if isinstance(years, list) else None

    work_ids = _open_library_ids(candidate.get("key"), "/works/")
    editions = _open_library_ids(candidate.get("edition_key"), "/books/")
    count = candidate.get("edition_count")
    return {
        "work_id": work_ids[0] if work_ids else None,
        "title": _value_if_text(candidate.get("title")),
        "authors": _text_list(candidate.get("author_name")),
        "publication_year": publication_year,
        "publication_date": _first_text(candidate.get("publish_date")),
        "isbn_13": _isbn_values(candidate.get("isbn"), 13),
        "isbn_10": _isbn_values(candidate.get("isbn"), 10),
        "edition_count": count if isinstance(count, int) else None,
        "edition_ids": editions,
    }


def search_open_library(title=None, author=None, year=None):
    """Search Open Library works and return compact normalized candidates."""
    query = {}
    if _value_if_text(title):
        query["title"] = title.strip()
    if _value_if_text(author):
        query["author"] = author.strip()
    if _value_if_text(year):
        query["first_publish_year"] = year.strip()
    if not query:
        raise ValueError("Provide at least a title, author, or publication year to search.")

    search_data = _request_open_library_json(
        f"https://openlibrary.org/search.json?{urlencode(query)}"
    )
    if not isinstance(search_data, dict):
        raise ValueError("Open Library returned an unexpected search response.")

    docs = search_data.get("docs")
    if not isinstance(docs, list):
        return []
    return [parsed for item in docs if (parsed := _parse_search_candidate(item))]


def display_candidates(candidates):
    if not candidates:
        print("No matching books found.")
        return
    for index, candidate in enumerate(candidates, start=1):
        authors = ", ".join(candidate["authors"]) or "Unknown author"
        year = candidate["publication_year"] or "Unknown year"
        print(f"{index}. {candidate['title'] or 'Untitled'} — {authors} ({year})")
        print(
            f"   Work: {candidate['work_id'] or 'Unknown'} | "
            f"Editions: {candidate['edition_count'] or 'Unknown'} | "
            f"ISBN-13: {', '.join(candidate['isbn_13']) or 'None'} | "
            f"ISBN-10: {', '.join(candidate['isbn_10']) or 'None'}"
        )


def is_valid_isbn10(isbn):
    _sum = 0
    for i in range(9):
        if 0 <= int(isbn[i]) <= 9:
            _sum += int(isbn[i]) * (10 - i)
        else:
            return False
        
    # Checking last digit
    if(isbn[9] != 'X' and 
    0 <= int(isbn[9]) <= 9):
        return False
    
    _sum += 10 if isbn[9] == 'X' else int(isbn[9])
    
    return (_sum % 11 == 0)    


def is_valid_isbn13(isbn):
    if len(isbn) != 13 or not isbn.isdigit():
        return False

    total = 0

    for i in range(12):
        if i % 2 == 0:
            total += int(isbn[i])
        else:
            total += int(isbn[i]) * 3

    check_digit = (10 - (total % 10)) % 10

    return check_digit == int(isbn[12])


def run_program():
    isbn = str(input("Enter ISBN: "))

    remove_chars = " -"

    for char in remove_chars:
        isbn = isbn.replace(char, "")

    if len(isbn) == 10:
        valid = is_valid_isbn10(isbn)
    elif len(isbn) == 13:
        valid = is_valid_isbn13(isbn)
    else:
        valid = False

    if not valid:
        print("Invalid ISBN number!")
    else:
        try:
            print(fetch_open_library_book(isbn))
        except LookupError as error:
            print(error)
            if input("Search by title, author, and year instead? (y/N): ").strip().lower() in ("y", "yes"):
                title = input("Title: ")
                author = input("Author: ")
                year = input("Publication year (optional): ")
                try:
                    display_candidates(search_open_library(title, author, year))
                except (RuntimeError, ValueError) as search_error:
                    print(search_error)
        except (RuntimeError, ValueError) as error:
            print(error)
    print(isbn)


if __name__ == "__main__":
    run_program()
