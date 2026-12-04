from pathlib import Path

from app.services.breaking_change_detector import (
    detect_breaking_changes
)


REPO_PATH = (
    Path(__file__).resolve().parent
    / "test_fixtures"
    / "breaking_changes"
)


def get_findings():

    return detect_breaking_changes(
        str(REPO_PATH),
        "example-library",
        "1.0.0",
        "2.0.0"
    )


def test_detects_matching_method_call():

    findings = get_findings()

    matching_findings = [

        finding for finding in findings

        if finding["method"] == "getName"

    ]

    assert len(matching_findings) >= 1


def test_finding_contains_required_fields():

    findings = get_findings()

    assert len(findings) > 0

    finding = findings[0]

    required_fields = {

        "file",
        "line",
        "method",
        "replacement",
        "change_type",
        "description",
        "risk"

    }

    assert required_fields.issubset(finding.keys())


def test_detected_finding_has_high_risk():

    findings = get_findings()

    matching_findings = [

        finding for finding in findings

        if finding["method"] == "getName"

    ]

    assert matching_findings

    assert matching_findings[0]["risk"] == "HIGH"


def test_no_findings_for_unmatched_version():

    findings = detect_breaking_changes(

        str(REPO_PATH),

        "example-library",

        "1.0.0",

        "9.0.0"

    )

    assert findings == []


def test_method_declaration_is_not_detected():

    findings = get_findings()

    matching_findings = [

        finding for finding in findings

        if finding["method"] == "getName"

    ]

    assert len(matching_findings) == 1

    assert matching_findings[0]["line"] == 15