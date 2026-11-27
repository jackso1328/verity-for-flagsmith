import pytest

from verity.models import (
    CheckResult,
    HealthReport,
    VerificationReport,
    VerificationStatus,
    aggregate_status,
)

pytestmark = pytest.mark.unit

G, Y, R, U = (
    VerificationStatus.GREEN,
    VerificationStatus.YELLOW,
    VerificationStatus.RED,
    VerificationStatus.UNKNOWN,
)


def test_empty_is_unknown_never_green() -> None:
    assert aggregate_status([]) is U


def test_aggregate_precedence() -> None:
    assert aggregate_status([G, G]) is G
    assert aggregate_status([G, Y]) is Y
    assert aggregate_status([G, Y, U]) is U
    assert aggregate_status([G, Y, U, R]) is R


def test_unknown_check_prevents_green_report() -> None:
    report = VerificationReport.from_checks(
        [
            CheckResult(name="a", status=G, summary="ok"),
            CheckResult(name="b", status=U, summary="not checked"),
        ]
    )
    assert report.status is U


def test_optional_check_failure_only_warns() -> None:
    report = VerificationReport.from_checks(
        [
            CheckResult(name="a", status=G, summary="ok"),
            CheckResult(name="b", status=R, summary="bad", required=False),
            CheckResult(name="c", status=U, summary="?", required=False),
        ]
    )
    assert report.status is Y


def test_health_report_defaults() -> None:
    report = HealthReport.from_checks([CheckResult(name="a", status=G, summary="ok")])
    assert report.service == "verity"
    assert report.status is G
    assert report.generated_at.tzinfo is not None


def test_status_values_serialise_as_strings() -> None:
    report = HealthReport.from_checks([CheckResult(name="a", status=U, summary="x")])
    assert report.model_dump(mode="json")["status"] == "UNKNOWN"
