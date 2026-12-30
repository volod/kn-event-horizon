"""Annotations for the keys that KN's models hold: each accepts the text form of its kinds only."""

from typing import Annotated

from pydantic import StrictStr

from kn.keys.forms import KeyForm
from kn.keys.recipe import STAGED_FETCH

FETCH_FORM = KeyForm("archive_identity", (STAGED_FETCH,))
KN_ID_FORM = KeyForm("opaque_id")
CLAIM_FORM = KeyForm("content_key", ("claim",))
RECORD_FORM = KeyForm("content_key", ("srcrecord",))
REVIEW_FORM = KeyForm("content_key", ("reviewitem", "idreview"))
# What a reviewer chooses between in an evidence item.
CANDIDATE_FORM = KeyForm("content_key", ("claim", "bookproposal", "xcandidate"))
# What the exchange ledger cites: a claim, or a stand-in where no claim exists.
CITED_FORM = KeyForm("content_key", ("claim", "srcrecord", "xobject", "xplan"))

PROPOSAL_FORM = KeyForm("content_key", ("bookproposal",))
EXCHANGE_CANDIDATE_FORM = KeyForm("content_key", ("xcandidate",))
RECEIPT_FORM = KeyForm("content_key", ("xreceipt",))

ArchiveId = Annotated[StrictStr, KeyForm("archive_identity")]
FetchRef = Annotated[StrictStr, FETCH_FORM]
RecordKey = Annotated[StrictStr, RECORD_FORM]
SetItemKey = Annotated[StrictStr, KeyForm("content_key", ("setitem",))]
EvidenceKey = Annotated[StrictStr, KeyForm("content_key", ("evidence",))]
ClaimKey = Annotated[StrictStr, CLAIM_FORM]
AssertionKey = Annotated[StrictStr, KeyForm("content_key", ("assertion",))]
FactKey = Annotated[StrictStr, KeyForm("content_key", ("fact",))]
FactVersionKey = Annotated[StrictStr, KeyForm("content_key", ("factversion",))]
ReviewItemKey = Annotated[StrictStr, KeyForm("content_key", ("reviewitem",))]
CandidateKey = Annotated[StrictStr, CANDIDATE_FORM]
QueueItemKey = Annotated[StrictStr, REVIEW_FORM]
