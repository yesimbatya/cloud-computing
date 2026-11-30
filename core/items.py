"""Plain-English names for common Form 8-K item codes."""

ITEM_NAMES = {
    "1.01": "Material agreement signed",
    "1.02": "Material agreement terminated",
    "1.03": "Bankruptcy or receivership",
    "1.05": "Material cybersecurity incident",
    "2.01": "Acquisition or sale of assets completed",
    "2.02": "Results of operations (earnings)",
    "2.03": "New material debt obligation",
    "2.05": "Exit or restructuring costs",
    "2.06": "Material impairment",
    "3.01": "Delisting notice",
    "3.02": "Unregistered equity sales",
    "4.01": "Auditor changed",
    "4.02": "Past financial statements no longer reliable",
    "5.02": "Director or officer change",
    "5.03": "Charter, bylaws or fiscal-year changes",
    "5.04": "Employee-plan trading suspension",
    "5.07": "Shareholder vote results",
    "7.01": "Regulation FD disclosure",
    "8.01": "Other events",
    "9.01": "Financial statements and exhibits",
}


def item_name(code: str) -> str:
    return ITEM_NAMES.get(str(code), "Other item")
