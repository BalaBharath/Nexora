from apps.api.app.services.paper_recovery import recovery_status_for_issues


def test_recovery_requires_review_when_any_issue_exists():
    assert recovery_status_for_issues([]) == "CONSISTENT"
    assert recovery_status_for_issues([{"severity": "CRITICAL", "code": "MISSING_PROTECTION"}]) == "REVIEW_REQUIRED"
