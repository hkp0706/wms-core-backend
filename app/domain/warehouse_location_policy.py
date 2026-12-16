from types import MappingProxyType

from app.models.wms import BookCategory, ConditionGrade

SHELF_COUNT_PER_RACK = 10
SHELF_CAPACITY = 9999

CATEGORY_RACK_MAP = MappingProxyType(
    {
        BookCategory.COMIC: "1",
        BookCategory.STUDY_GUIDE: "2",
        BookCategory.NOVEL: "3",
        BookCategory.HUMANITIES: "4",
        BookCategory.SOCIAL_SCIENCE: "5",
        BookCategory.BUSINESS_ECONOMICS: "6",
        BookCategory.SCIENCE_TECHNOLOGY: "7",
        BookCategory.CHILDREN: "8",
        BookCategory.LANGUAGE: "9",
        BookCategory.ART_LIFESTYLE: "10",
    }
)

# 검수에서 확정한 등급이 곧 보관 구역이 된다. (A 구역은 신품 전용)
# 등급이 한 구역에 섞여 있으면 출고할 때 등급을 다시 확인해야 하고 가격대가 다른 책이 뒤섞인다.
USED_GRADE_ZONE_MAP = MappingProxyType(
    {
        ConditionGrade.MINT: "B",
        ConditionGrade.EXCELLENT: "C",
        ConditionGrade.NORMAL: "D",
        ConditionGrade.REJECT: "E",
    }
)

# 반려·폐기 대상을 판매 재고와 분리해 두는 격리 구역
REJECT_ZONE = USED_GRADE_ZONE_MAP[ConditionGrade.REJECT]


def rack_for_category(category: BookCategory) -> str:
    return CATEGORY_RACK_MAP[category]


def zone_for_used_grade(grade: ConditionGrade) -> str:
    return USED_GRADE_ZONE_MAP[grade]


def build_location_barcode(zone: str, rack: str, shelf: str) -> str:
    return f"{zone}-{rack}-{shelf}"
