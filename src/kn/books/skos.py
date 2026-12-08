"""The package's SKOS copy of the book scheme, checked against the package records."""

from rdflib import Graph, URIRef
from rdflib import Literal as RdfLiteral
from rdflib.namespace import DCTERMS, RDF, SKOS

from kn.books.contract import SKOS as SKOS_MEMBER
from kn.books.package import BookPackage
from kn.engine.packages.files import PackageError


def skos_concept_ids(package: BookPackage) -> set[str]:
    """The book's concept IDs in `ontology/book.ttl`, whose one scheme carries the class."""
    graph = Graph()
    try:
        graph.parse(data=package.decoded(SKOS_MEMBER), format="turtle")
    except (SyntaxError, ValueError):
        raise PackageError("member_shape", SKOS_MEMBER) from None
    schemes = list(graph.subjects(RDF.type, SKOS.ConceptScheme))
    rights = {graph.value(scheme, DCTERMS.accessRights) for scheme in schemes}
    if len(schemes) != 1 or rights != {RdfLiteral(package.licence)}:
        raise PackageError("member_licence", SKOS_MEMBER)
    prefix = f"urn:book-ocr:ontology:{package.source_sha256}:"
    return {
        str(subject).removeprefix(prefix)
        for subject in graph.subjects(RDF.type, SKOS.Concept)
        if isinstance(subject, URIRef) and str(subject).startswith(prefix)
    }
