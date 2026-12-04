def calculate_risk(finding):
    """
    Assign risk based on the type of API change.
    """

    change_type = finding.get(
        "change_type",
        ""
    ).lower()

    # HIGH RISK: Potentially breaking API changes
    if change_type in [
        "removed",
        "class_removed",
        "signature_changed",
        "parameter_changed",
        "modifier_changed"
    ]:
        return "HIGH"

    # MEDIUM RISK: Potential compatibility concerns
    if change_type in [
        "deprecated",
        "behavior_changed",
        "throws_changed",
        "generic_signature_changed"
    ]:
        return "MEDIUM"

    # LOW RISK: Additions and other non-breaking changes
    return "LOW"


def analyze_risks(findings):
    """
    Add a risk level to every finding.
    """

    analyzed_findings = []

    for finding in findings:

        updated_finding = finding.copy()

        updated_finding["risk"] = calculate_risk(
            finding
        )

        analyzed_findings.append(
            updated_finding
        )

    return analyzed_findings