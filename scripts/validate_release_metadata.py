from __future__ import annotations

import ast
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE_VERSION = "2.0.0-rc4"
PACKAGE_VERSION = "2.0.0rc4"
CANDIDATE_TAG = "v2.0.0-rc4"
CANDIDATE_TITLE = "memoria.ia: Resolutive Memory — v2.0.0 Release Candidate 4"
CFF_TITLE = "memoria.ia: Resolutive Memory — v2.0 Release Candidate 4"
RC1_DOI = "10.5281/zenodo.22908785"
RC2_DOI = "10.5281/zenodo.22949633"
BDR_RC4_DOI = "10.5281/zenodo.22948288"
RC1_FREEZE = "bd33b9cfcfa78f0e3850fb5e298cbf4cbdc360b9"
RC1_BDR = "d09914b85646353d8fd004ccf99e96a94fab9eef"
RC2_FREEZE = "e240bf2197000f955d65edec5dba47045d9f237e"
RC2_BDR = "317882a00f041fc1568ff986af8016b09453f21a"
RC3_BASE = "e50ac89acdf45cf6b21db2135180e46aedd6b3d1"
LICENSE_TITLE = "Resolutive Research and Non-Commercial License (RRNCL) v1.0"
ORCID = "0009-0003-6075-4680"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"metadata gate: FAIL: {message}")


def main() -> int:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    require(pyproject["project"]["version"] == PACKAGE_VERSION, "RC4 package version mismatch")
    require(pyproject["project"]["license"] == "LicenseRef-RRNCL-1.0", "package license mismatch")
    require("LICENSE" in pyproject["project"]["license-files"], "package omits the license text")
    require((ROOT / "LICENSE").read_text("utf-8").splitlines()[0] == LICENSE_TITLE, "license mismatch")
    init = ast.parse((ROOT / "src/memoria_resolutiva/__init__.py").read_text("utf-8"))
    runtime_versions = [
        ast.literal_eval(node.value)
        for node in init.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets)
    ]
    require(runtime_versions == [PACKAGE_VERSION], "imported version mismatch")
    limitations = (ROOT / "KNOWN_LIMITATIONS.md").read_text("utf-8")
    require(CANDIDATE_TAG in limitations.splitlines()[0], "known limitations version mismatch")

    zenodo = json.loads((ROOT / ".zenodo.json").read_text("utf-8"))
    require(zenodo.get("upload_type") == "software", "Zenodo upload_type mismatch")
    require(zenodo.get("version") == CANDIDATE_VERSION, "Zenodo RC4 version mismatch")
    require(zenodo.get("title") == CANDIDATE_TITLE, "Zenodo RC4 title mismatch")
    require(zenodo.get("access_right") == "open", "Zenodo access_right mismatch")
    require(zenodo.get("language") == "eng", "Zenodo language mismatch")
    require("doi" not in zenodo, "RC4 DOI must be assigned by Zenodo")
    require("license" not in zenodo, "custom RRNCL must not be sent as a Zenodo license identifier")
    creators = zenodo.get("creators")
    require(isinstance(creators, list) and len(creators) == 1, "Zenodo creator count mismatch")
    require(creators[0].get("name") == "Matos, Marcelo Roldão", "Zenodo creator mismatch")
    require(creators[0].get("orcid") == ORCID, "Zenodo ORCID mismatch")
    require(bool(re.fullmatch(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", ORCID)), "ORCID shape invalid")
    related = zenodo.get("related_identifiers", [])
    require(any(i.get("identifier", "").endswith("/tree/v2.0.0-rc3") and i.get("relation") == "isNewVersionOf" for i in related if isinstance(i, dict)), "RC3 lineage missing")
    require(any(i.get("identifier") == f"https://doi.org/{RC2_DOI}" and i.get("relation") == "references" for i in related if isinstance(i, dict)), "RC2 archive reference missing")
    require(any(i.get("identifier", "").endswith(f"/releases/tag/{CANDIDATE_TAG}") and i.get("relation") == "isSupplementTo" for i in related if isinstance(i, dict)), "RC4 GitHub tag relation missing")
    require(not any(i.get("relation") == "isIdenticalTo" for i in related if isinstance(i, dict)), "unassigned RC4 identity relation present")

    cff = (ROOT / "CITATION.cff").read_text("utf-8")
    require(f'title: "{CFF_TITLE}"' in cff, "CITATION RC4 title mismatch")
    require('version: "2.0.0-rc.4"' in cff, "CITATION RC4 version mismatch")
    require(f"https://orcid.org/{ORCID}" in cff, "CITATION ORCID mismatch")
    require(not re.search(r"^doi:", cff, re.MULTILINE), "CITATION has an unassigned RC4 DOI")

    readme = (ROOT / "README.md").read_text("utf-8")
    require(CANDIDATE_TAG in readme and PACKAGE_VERSION in readme, "README RC4 identity missing")
    require(RC2_FREEZE in readme and RC2_BDR in readme, "README RC2 freeze/BDR missing")
    require(RC2_DOI in readme and BDR_RC4_DOI in readme, "README RC2/BDR DOI missing")
    require(RC1_FREEZE in readme and RC1_DOI in readme and RC1_BDR in readme, "README RC1 history missing")
    require(RC2_BDR in (ROOT / "Dockerfile").read_text("utf-8"), "Dockerfile BDR pin mismatch")
    for workflow in ("android-mobile-abi.yml", "native-shared-bdr-reopen.yml"):
        require(RC2_BDR in (ROOT / ".github" / "workflows" / workflow).read_text("utf-8"), f"{workflow} BDR pin mismatch")

    old_notes = (ROOT / "RELEASE_NOTES_v2.0.0-rc1.md").read_text("utf-8")
    require(RC1_FREEZE in old_notes and RC1_BDR in old_notes and RC1_DOI in old_notes, "RC1 archived notes changed")
    notes = (ROOT / "RELEASE_NOTES_v2.0.0-rc2.md").read_text("utf-8")
    record = (ROOT / "docs/V2_RC2_FREEZE_RECORD.md").read_text("utf-8")
    require("GitHub pre-release published" in notes, "RC2 publication status missing")
    require("e38f27b639bec1cfcb83694c1418a4d01f250ffd" in notes and "e38f27b639bec1cfcb83694c1418a4d01f250ffd" in record, "RC2 published commit missing")
    require(RC2_FREEZE in notes and RC2_FREEZE in record, "RC2 functional freeze missing")
    require(RC2_BDR in notes and RC2_BDR in record, "RC2 BDR provenance missing")
    require(RC2_DOI in notes and RC2_DOI in record, "RC2 DOI evidence missing")
    require(BDR_RC4_DOI in notes and BDR_RC4_DOI in record, "BDR RC4 DOI evidence missing")
    require("36077501782" in record and "36077501751" in record, "cross-repository CI evidence missing")

    rc4_notes = (ROOT / f"RELEASE_NOTES_{CANDIDATE_TAG}.md").read_text("utf-8")
    require(CANDIDATE_TAG in rc4_notes and PACKAGE_VERSION in rc4_notes, "RC4 release identity missing")
    require(RC3_BASE in rc4_notes and RC2_BDR in rc4_notes, "RC4 source or BDR provenance missing")
    require(BDR_RC4_DOI in rc4_notes, "RC4 dependency DOI missing")

    print("metadata gate: PASS")
    print(f"candidate={CANDIDATE_TAG}")
    print(f"package={PACKAGE_VERSION}")
    print(f"functional_base={RC3_BASE}")
    print(f"bdr_pin={RC2_BDR}")
    print(f"previous_archived_doi={RC2_DOI}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
