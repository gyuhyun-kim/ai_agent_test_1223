"""문제 3 재현 테스트 — 휴무 요일(C1)과 하루 한도(C2). 고치기 전에는 실패가 정상, 고친 뒤 통과해야 한다.

정답은 업무 규칙(docs/rules-3.md RP1 · RP6)으로 정한 결과다. 지금 = 2026-12-01(화) 14:00.
통과 조건(harness/CONTRACT-3.md 「재현 테스트」)의 경우 하나가 subTest 한 행이고, 행마다 예약을 비우고 시작한다.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"  # 화요일
DONE = "예약 완료"
MSG_CLOSED = "선택한 날(월요일)은 본점 휴무일입니다."
MSG_CLOSED_SUNDAY = "선택한 날(일요일)은 강남점 휴무일입니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


class PickupProblemTestCase(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        category = make_category("식빵·하드빵", "bread", display_order=2)
        self.product = make_product("호두 깜빠뉴", category, slug="walnut-campagne")


class ClosedWeekdayTest(PickupProblemTestCase):
    # 기능: 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다 (C1) · F-PICKUP-008 · T-PICKUP-008-REG-001
    # 경우: 본점(월요일 휴무) 12-07(월) 11:00 · 12-06(일) 11:00 · 일요일 휴무 강남점 12-06(일) · 강남점 12-05(토) · 본점 12-07(월) 19:45 → 월요일 휴무 안내, 저장 0건 · 예약 완료 · 일요일 휴무 안내 · 예약 완료 · 월요일 휴무 안내(영업시간 안내보다 먼저)
    def test_c1_closed_weekday(self):
        gangnam = make_pickup_store("강남점", opens=8, closes=20, closed_weekday=6)
        for case, store, date, time, shown, added in [
            ("본점 12-07(월) 11:00", self.store, "2026-12-07", "11:00", MSG_CLOSED, 0),
            ("본점 12-06(일) 11:00", self.store, "2026-12-06", "11:00", DONE, 1),
            ("강남점 12-06(일) 11:00", gangnam, "2026-12-06", "11:00", MSG_CLOSED_SUNDAY, 0),
            ("강남점 12-05(토) 11:00", gangnam, "2026-12-05", "11:00", DONE, 1),
            ("본점 12-07(월) 19:45", self.store, "2026-12-07", "19:45", MSG_CLOSED, 0),
        ]:
            with self.subTest(case=case):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):  # When
                    result = reserve(self.client, store, "walnut-campagne", 2, date, time)
                seen = DONE if result["ok"] else result["message"]  # Then
                self.assertEqual(seen, shown, f"{case} 2개의 화면 안내")
                self.assertEqual(saved_counts(), {"reservations": added, "notifications": added}, f"{case}의 저장 건수")


class DailyTotalTest(PickupProblemTestCase):
    # 기능: 하루 한도는 시각이 달라도 그날 합계로 센다 (C2) · F-PICKUP-009 · T-PICKUP-009-REG-001
    # 경우: 한도 12개에 12-02 11:00 10개가 있을 때 12:00에 3개 · 같은 때 12:00에 2개 · 12-02 08:30 10개와 12-03 08:00 10개가 있을 때 12-02 12:00에 3개 · 같은 때 2개 → 「남은 수량 2개」 안내로 거절 · 예약 완료 · 「남은 수량 2개」 안내로 거절 · 예약 완료
    def test_c2_daily_total(self):
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)
        eleven = [("2026-12-02 11:00", 10)]
        # 08시대 서울 시각은 UTC로 전날이다. UTC 날짜로 더하면 두 예약의 날짜가 하루씩 밀린다.
        early = [("2026-12-02 08:30", 10), ("2026-12-03 08:00", 10)]
        for case, existing, quantity, shown, added in [
            ("11:00의 10개 + 12:00의 3개", eleven, 3, MSG_OVER, 0),
            ("11:00의 10개 + 12:00의 2개", eleven, 2, DONE, 1),
            ("08:30의 10개 + 12:00의 3개", early, 3, MSG_OVER, 0),
            ("08:30의 10개 + 12:00의 2개", early, 2, DONE, 1),
        ]:
            with self.subTest(case=case):
                Reservation.objects.all().delete()  # Given
                for when, count in existing:
                    Reservation.objects.create(
                        store=self.store, product=self.product, quantity=count, pickup_at=at(when), created_at=at(NOW)
                    )
                with frozen_now(NOW):  # When
                    result = reserve(self.client, self.store, "walnut-campagne", quantity, "2026-12-02", "12:00")
                seen = DONE if result["ok"] else result["message"]  # Then
                self.assertEqual(seen, shown, f"{case}의 화면 안내")
                self.assertEqual(
                    saved_counts(), {"reservations": len(existing) + added, "notifications": added}, f"{case}의 저장 건수"
                )
