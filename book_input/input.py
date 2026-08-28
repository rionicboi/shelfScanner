import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen


def fetch_open_library_book(isbn):
    """Return selected Open Library metadata for a valid ISBN.

    Raises:
        ValueError: If the API returns an invalid JSON response.
        LookupError: If Open Library has no book record for the ISBN.
        RuntimeError: If the API request cannot be completed.
    """
    url = f"https://openlibrary.org/isbn/{quote(isbn)}.json"

    try:
        with urlopen(url, timeout=10) as response:
            book_data = json.load(response)
    except HTTPError as error:
        if error.code == 404:
            raise LookupError(f"No Open Library record found for ISBN {isbn}.") from error
        raise RuntimeError(
            f"Open Library request failed with HTTP status {error.code}."
        ) from error
    except URLError as error:
        raise RuntimeError("Could not connect to Open Library.") from error
    except json.JSONDecodeError as error:
        raise ValueError("Open Library returned an invalid JSON response.") from error

    if not book_data:
        raise LookupError(f"No Open Library record found for ISBN {isbn}.")

    return {
        "isbn": isbn,
        "title": book_data.get("title"),
        "subtitle": book_data.get("subtitle"),
        "authors": [author.get("name") for author in book_data.get("authors", [])
                    if author.get("name")],
        "publishers": [publisher.get("name") for publisher in book_data.get("publishers", [])
                       if publisher.get("name")],
        "publish_date": book_data.get("publish_date"),
        "number_of_pages": book_data.get("number_of_pages"),
        "cover_url": book_data.get("cover", {}).get("large")
        or book_data.get("cover", {}).get("medium")
        or book_data.get("cover", {}).get("small"),
    }


isbn = str(input("Enter ISBN: "))

remove_chars = " -"

for char in remove_chars:
    isbn = isbn.replace(char, "")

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
        book = fetch_open_library_book(isbn)
        print(book)
    except LookupError as error:
        print(error)
    except RuntimeError as error:
        print(error)
print(isbn)

print(is_valid_isbn13("9780141187884"))  # True
print(is_valid_isbn13("9780141187885"))  # False
