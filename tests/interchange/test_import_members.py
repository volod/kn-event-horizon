"""An import checks the members of a package of any contract version."""

import pytest

from kn.interchange.errors import InterchangeError
from kn.interchange.import_read import open_package
from kn.interchange.package_files import read_members
from tests.interchange.test_package_integrity import _contract, _manifest, _rezip, _sealed


def test_an_older_package_gets_the_same_member_checks() -> None:
    contract = _contract()
    members = read_members(_sealed(contract))
    manifest = _manifest(members)
    manifest["contract_version"] = "0.2.0"
    members["classes/extra.jsonl"] = b"{}\n"
    with pytest.raises(InterchangeError, match="list each package file once"):
        open_package(_rezip(members, manifest), contract)
