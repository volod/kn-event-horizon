"""Import book-ocr knowledge packages as reviewed book sources.

KN never runs recovery. It verifies an owner-supplied package against the pinned book-ocr
contract, keeps every document's evidence as a PDF page and character span, and stages the
book's ontology as classified proposals for KN review.
"""

from kn.books.importer import import_book_package

__all__ = ["import_book_package"]
