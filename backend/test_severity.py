"""
Unit tests for severity and priority calculation — no DB required.
Tests the core business logic.
"""
import sys
import os
sys.path.insert(0, ".")
os.environ["DATABASE_URL"] = "postgresql://test:test@localhost:5432/test"
os.environ["SECRET_KEY"] = "test_secret"

from app.services.severity_service import (
    calculate_area_ratio,
    calculate_severity,
    calculate_priority,
)
from app.models.pothole_report import SeverityLevel, PriorityLevel


def test_area_ratio():
    # Normalized bbox: 0.2 * 0.3 = 0.06
    ratio = calculate_area_ratio(0.2, 0.3, 1000, 1000)
    assert abs(ratio - 0.06) < 0.001, f"Expected 0.06 got {ratio}"
    print(f"  area_ratio(0.2, 0.3) = {ratio:.4f}  ✓")


def test_severity_low():
    severity = calculate_severity(0.03)  # 3% < 5%
    assert severity == SeverityLevel.low, f"Expected low got {severity}"
    print(f"  severity(0.03) = {severity}  ✓")


def test_severity_medium():
    severity = calculate_severity(0.08)  # 8% between 5–15%
    assert severity == SeverityLevel.medium, f"Expected medium got {severity}"
    print(f"  severity(0.08) = {severity}  ✓")


def test_severity_high():
    severity = calculate_severity(0.20)  # 20% > 15%
    assert severity == SeverityLevel.high, f"Expected high got {severity}"
    print(f"  severity(0.20) = {severity}  ✓")


def test_priority_high():
    # High severity + high confidence + large area → high priority
    priority = calculate_priority(SeverityLevel.high, 0.95, 0.25)
    # score = (3*0.5) + (0.95*0.3) + (25*0.2) = 1.5 + 0.285 + 5.0 = 6.785 → HIGH
    assert priority == PriorityLevel.high, f"Expected high got {priority}"
    print(f"  priority(high, 0.95, 0.25) = {priority}  ✓")


def test_priority_low():
    # Low severity + low confidence + tiny area → low priority
    priority = calculate_priority(SeverityLevel.low, 0.5, 0.02)
    # score = (1*0.5) + (0.5*0.3) + (2*0.2) = 0.5 + 0.15 + 0.4 = 1.05 → LOW
    assert priority == PriorityLevel.low, f"Expected low got {priority}"
    print(f"  priority(low, 0.50, 0.02) = {priority}  ✓")


def test_confidence_does_not_determine_severity():
    """
    Key invariant: confidence alone cannot change severity.
    A high-confidence detection of a tiny pothole must still be LOW severity.
    """
    severity = calculate_severity(0.03)  # tiny pothole
    assert severity == SeverityLevel.low, "Tiny pothole must be LOW regardless of confidence"
    print(f"  confidence-independence check: tiny pothole = {severity}  ✓")


if __name__ == "__main__":
    tests = [
        test_area_ratio,
        test_severity_low,
        test_severity_medium,
        test_severity_high,
        test_priority_high,
        test_priority_low,
        test_confidence_does_not_determine_severity,
    ]
    passed = 0
    for t in tests:
        try:
            print(f"Running {t.__name__}...")
            t()
            passed += 1
        except AssertionError as e:
            print(f"  FAILED: {e}")
    
    print(f"\n{'='*40}")
    print(f"Results: {passed}/{len(tests)} tests passed")
    if passed == len(tests):
        print("ALL TESTS PASSED")
        sys.exit(0)
    else:
        sys.exit(1)
