"""Official annual medical-college and physician-degree matching rules."""
import re

COLLEGE_ONLY = "의과대학 (단과대만 확인)"
OFFICIAL = re.compile(
    r"^(?:의과대학|원주의과대학|의대|의학전문대학원|college of medicine|school of medicine|medical school|medical college)$",
    re.I,
)
CORE = re.compile(r"^(?:의학과|의예과|의학부|의학전공)(?:\([^)]*\))?$")
UNSPECIFIED = {"", "단과대구분없음", "미분류", "미상"}
OTHER_MED = re.compile(r"간호|치의|치위생|한의|수의|약학|의용|의료공학|의생명|작업치료|병리|구조학")


def medical_basis(college, department):
    name = re.sub(r"\s+", "", department)
    if OFFICIAL.fullmatch(college):
        return (
            "official_college_other_program"
            if OTHER_MED.search(name)
            else "official_college"
        )
    if CORE.fullmatch(name) and college in UNSPECIFIED:
        return "physician_degree_unspecified_college"
    return None
