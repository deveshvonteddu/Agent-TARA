"""Display assurance separately from historical workflow labels."""
METADATA_RULE = "Deterministic Metadata Verification Rule"
METADATA_VERIFICATION = "TARA inventory metadata recheck"


def assurance_for(finding):
    supports = finding.detection_method == METADATA_RULE
    historical_cve = finding.category == "Vulnerability Intelligence" and finding.status == "Confirmed"
    verified = supports and finding.remediation_status == "Verified resolved" and any(
        result.passed and result.finding_id == finding.id
        and result.verification_method == METADATA_VERIFICATION
        for action in finding.remediations
        for result in action.verification_results
    )
    remediation = finding.remediation_status
    if remediation == "Verified resolved" and not verified:
        remediation = "Recorded complete (unverified)"
    return {
        "status": "Suspected" if historical_cve else finding.status,
        "remediation_status": remediation,
        "verification_supported": supports,
        "assurance_status": "Verified" if verified else ("Pending evidence" if supports else "Unsupported"),
        "historical_confirmation_unverified": historical_cve,
        "recorded_status": finding.status,
        "recorded_remediation_status": finding.remediation_status,
    }
