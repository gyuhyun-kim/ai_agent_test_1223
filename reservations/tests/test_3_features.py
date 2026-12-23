"""문제 3 회귀 테스트 — 픽업 예약의 지킬 기능(harness/CONTRACT-3.md). 고치기 전후 모두 통과해야 한다.

정답은 업무 규칙(docs/rules-3.md)으로 정한 결과다. 지금 = 2026-12-01(화) 14:00, 본점 08:00~20:00 월요일 휴무.
픽업 날짜는 화~토로 잡는다 — 월요일 · 일요일의 휴무 판단은 재현 테스트(C1)가 맡는다
(어제 11-30(월)만 예외다. 날짜 범위 안내가 휴무 안내보다 먼저라서 결과가 갈리지 않는다).
정답 데이터셋 한 줄이 subTest 한 행이고, 행마다 예약을 비우고 시작한다.
"""

import re

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"  # 화요일

DONE = "예약 완료"
MSG_QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."
MSG_DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."
MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."
MSG_INPUT = "입력을 확인해 주세요(매장, 상품, 수량, 날짜, 시각)."


class PickupTestCase(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        self.bread = make_category("식빵·하드빵", "bread", display_order=2)
        self.product = make_product("호두 깜빠뉴", self.bread, slug="walnut-campagne")


class AcceptTest(PickupTestCase):
    # 기능: 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다 (OK) · F-PICKUP-001 · T-PICKUP-001-FUNC-001
    # 경우: 12-02(수) 11:00에 2개, 한도 12개 → 「예약 완료: 확인 번호 P00001」 꼴, 예약 1건 · 알림 1건
    def test_ok_saves_one_reservation_and_notification(self):
        for date, time, quantity, limit in [("2026-12-02", "11:00", 2, 12)]:
            with self.subTest(date=date, time=time, quantity=quantity):
                DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=limit)  # Given
                with frozen_now(NOW):  # When
                    result = reserve(self.client, self.store, "walnut-campagne", quantity, date, time)
                self.assertRegex(result["message"], r"^예약 완료: 확인 번호 P\d{5}$")  # Then
                self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})


class HoursTest(PickupTestCase):
    # 기능: 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다 (RP2) · F-PICKUP-002 · T-PICKUP-002-FUNC-001
    # 경우: 12-02(수) 19:30 · 19:31 · 08:00 · 07:59 → 예약 완료 · 「픽업 시각은 08:00~19:30 사이여야 합니다.」 · 예약 완료 · 같은 안내
    def test_rp2_open_and_last_pickup_boundaries(self):
        for time, shown, added in [("19:30", DONE, 1), ("19:31", MSG_HOURS, 0), ("08:00", DONE, 1), ("07:59", MSG_HOURS, 0)]:
            with self.subTest(time=time):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):  # When
                    result = reserve(self.client, self.store, "walnut-campagne", 1, "2026-12-02", time)
                seen = DONE if result["ok"] else result["message"]  # Then
                self.assertEqual(seen, shown, f"12-02 {time}의 화면 안내")
                self.assertEqual(saved_counts(), {"reservations": added, "notifications": added}, f"12-02 {time}의 저장 건수")


class LeadTimeTest(PickupTestCase):
    # 기능: 픽업은 지금부터 2시간 뒤부터 받는다 (RP3) · F-PICKUP-003 · T-PICKUP-003-FUNC-001
    # 경우: 당일 16:00 · 당일 15:59 → 예약 완료 · 「픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다.」
    def test_rp3_two_hour_boundary(self):
        for time, shown, added in [("16:00", DONE, 1), ("15:59", MSG_LEAD, 0)]:
            with self.subTest(time=time):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):  # When
                    result = reserve(self.client, self.store, "walnut-campagne", 1, "2026-12-01", time)
                seen = DONE if result["ok"] else result["message"]  # Then
                self.assertEqual(seen, shown, f"당일 {time}의 화면 안내")
                self.assertEqual(saved_counts(), {"reservations": added, "notifications": added}, f"당일 {time}의 저장 건수")


class DateRangeTest(PickupTestCase):
    # 기능: 픽업 날짜는 오늘부터 7일 이내만 받는다 (RP4) · F-PICKUP-004 · T-PICKUP-004-FUNC-001
    # 경우: 12-08(화) 11:00 · 12-09(수) 11:00 · 어제 11-30(월) 19:00 → 예약 완료 · 「픽업은 오늘부터 7일 이내로만 예약할 수 있습니다.」 · 같은 안내
    def test_rp4_date_range(self):
        for date, time, shown, added in [
            ("2026-12-08", "11:00", DONE, 1),
            ("2026-12-09", "11:00", MSG_DAYS, 0),
            ("2026-11-30", "19:00", MSG_DAYS, 0),
        ]:
            with self.subTest(date=date, time=time):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):  # When
                    result = reserve(self.client, self.store, "walnut-campagne", 1, date, time)
                seen = DONE if result["ok"] else result["message"]  # Then
                self.assertEqual(seen, shown, f"{date} {time}의 화면 안내")
                self.assertEqual(saved_counts(), {"reservations": added, "notifications": added}, f"{date}의 저장 건수")


class QuantityTest(PickupTestCase):
    # 기능: 한 번에 1~10개만 받는다 (RP5) · F-PICKUP-005 · T-PICKUP-005-FUNC-001
    # 경우: 1개 · 10개 · 0개 · 11개 → 예약 완료 · 예약 완료 · 「한 번에 1~10개까지 예약할 수 있습니다.」 · 같은 안내
    def test_rp5_one_to_ten_boundaries(self):
        for quantity, shown, added in [(1, DONE, 1), (10, DONE, 1), (0, MSG_QUANTITY, 0), (11, MSG_QUANTITY, 0)]:
            with self.subTest(quantity=quantity):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):  # When
                    result = reserve(self.client, self.store, "walnut-campagne", quantity, "2026-12-02", "11:00")
                seen = DONE if result["ok"] else result["message"]  # Then
                self.assertEqual(seen, shown, f"{quantity}개의 화면 안내")
                self.assertEqual(saved_counts(), {"reservations": added, "notifications": added}, f"{quantity}개의 저장 건수")


class CapacityTest(PickupTestCase):
    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-001
    # 경우: 한도 12개에 11:00 10개가 있을 때 11:00에 3개 · 같은 때 2개 · 한도 미지정(20개)에 18개가 있을 때 3개 · 같은 때 2개 · 다른 매장, 다른 상품, 다른 날에 10개씩 있을 때 10개 → 「남은 수량 2개」 안내로 거절 · 예약 완료 · 「남은 수량 2개」 안내로 거절 · 예약 완료 · 예약 완료
    def test_rp6_same_time_limit(self):
        other_store = make_pickup_store("강남점", opens=8, closes=20, closed_weekday=6)
        other_product = make_product("우유 식빵", self.bread, slug="milk-bread")
        same_time = [(self.store, self.product, "2026-12-02 11:00", 10)]
        eighteen = [(self.store, self.product, "2026-12-02 11:00", 18)]
        elsewhere = [
            (other_store, self.product, "2026-12-02 11:00", 10),
            (self.store, other_product, "2026-12-02 11:00", 10),
            (self.store, self.product, "2026-12-03 11:00", 10),
        ]
        for case, limit, existing, quantity, shown, added in [
            ("10 + 3 > 12", 12, same_time, 3, MSG_OVER, 0),
            ("10 + 2 = 12", 12, same_time, 2, DONE, 1),
            ("18 + 3 > 20", None, eighteen, 3, MSG_OVER, 0),
            ("18 + 2 = 20", None, eighteen, 2, DONE, 1),
            ("다른 매장 · 상품 · 날짜", 12, elsewhere, 10, DONE, 1),
        ]:
            with self.subTest(case=case):
                Reservation.objects.all().delete()  # Given
                DailyCapacity.objects.all().delete()
                if limit:
                    DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=limit)
                for store, product, when, count in existing:
                    Reservation.objects.create(store=store, product=product, quantity=count, pickup_at=at(when), created_at=at(NOW))
                with frozen_now(NOW):  # When
                    result = reserve(self.client, self.store, "walnut-campagne", quantity, "2026-12-02", "11:00")
                seen = DONE if result["ok"] else result["message"]  # Then
                self.assertEqual(seen, shown, f"{case}의 화면 안내")
                self.assertEqual(
                    saved_counts(), {"reservations": len(existing) + added, "notifications": added}, f"{case}의 저장 건수"
                )


class PriorityTest(PickupTestCase):
    # 기능: 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다 (PRIO) · F-PICKUP-007 · T-PICKUP-007-FUNC-001
    # 경우: 11개 + 날짜 범위 · 11개 + 휴무 · 11개 + 영업시간, 2시간 · 11개 + 한도 · 7일 밖 + 휴무, 영업시간 밖, 한도 초과 · 당일 07:00(영업시간, 2시간, 한도) · 당일 15:00(2시간, 한도) → 수량 안내 · 수량 안내 · 수량 안내 · 수량 안내 · 7일 안내 · 영업시간 안내 · 2시간 안내
    def test_prio_first_notice_only(self):
        wednesday_off = make_pickup_store("판교점", opens=8, closes=20, closed_weekday=2)
        for store in (self.store, wednesday_off):
            DailyCapacity.objects.create(store=store, product=self.product, daily_limit=12)
        for case, store, quantity, date, time, full_at, shown in [
            ("11개 + 날짜 범위", self.store, 11, "2026-12-09", "07:00", None, MSG_QUANTITY),
            ("11개 + 휴무", wednesday_off, 11, "2026-12-02", "11:00", None, MSG_QUANTITY),
            ("11개 + 영업시간 · 2시간", self.store, 11, "2026-12-01", "07:00", None, MSG_QUANTITY),
            ("11개 + 한도", self.store, 11, "2026-12-02", "11:00", "2026-12-02 11:00", MSG_QUANTITY),
            ("7일 밖 + 휴무 · 영업시간 밖 · 한도", wednesday_off, 2, "2026-12-09", "19:45", "2026-12-09 19:45", MSG_DAYS),
            ("당일 07:00", self.store, 2, "2026-12-01", "07:00", "2026-12-01 07:00", MSG_HOURS),
            ("당일 15:00", self.store, 2, "2026-12-01", "15:00", "2026-12-01 15:00", MSG_LEAD),
        ]:
            with self.subTest(case=case):
                Reservation.objects.all().delete()  # Given
                if full_at:
                    Reservation.objects.create(store=store, product=self.product, quantity=12, pickup_at=at(full_at), created_at=at(NOW))
                before = saved_counts()
                with frozen_now(NOW):  # When
                    result = reserve(self.client, store, "walnut-campagne", quantity, date, time)
                self.assertEqual(result["message"], shown, f"{case}의 화면 안내")  # Then
                self.assertEqual(saved_counts(), before, f"{case}: 거절했는데 저장 건수가 바뀌었다")


class StatusTableTest(PickupTestCase):
    def table(self, html):
        body = re.search(r'id="reservation-status">(.*?)</table>', html, re.S).group(1)
        rows = []
        for tr in re.findall(r"<tr>(.*?)</tr>", body, re.S):
            cells = re.findall(r"<td[^>]*data-col=[^>]*>(.*?)</td>", tr, re.S)
            if cells:
                rows.append(tuple(" ".join(re.sub(r"<[^>]+>", "", c).split()) for c in cells))
        return rows

    # 기능: 예약 현황 표는 픽업 날짜 · 매장 · 상품별 합계와 하루 한도, 한도 초과를 보여 준다 (N1) · F-PICKUP-010 · T-PICKUP-010-FUNC-001
    # 경우: 12-02 08:00 5개 + 12:00 7개(한도 12) · 12-03 13개(한도 12) · 12-04 한도 미지정 상품 20개 · 12-02 12:00 7개가 있을 때 12-05에 2개 예약 → 12개 / 12개 「정상」 · 13개 / 12개 「한도 초과」 · 20개 / 20개 「정상」 · 7개 행 뒤에 2개 / 12개 「정상」 행 추가
    def test_n1_pickup_status_table(self):
        bread = make_product("우유 식빵", self.bread, slug="milk-bread")
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)
        store = "본점 (08:00~20:00, 월요일 휴무)"
        new_booking = {"store": self.store.pk, "product": "walnut-campagne", "quantity": 2,
                       "pickup_date": "2026-12-05", "pickup_time": "11:00"}
        for case, existing, booking, rows in [
            # 08:00 서울 시각은 UTC로 12-01이다 — 서울 날짜 12-02로 더해야 한다
            ("12-02 합계 12개", [(self.product, "2026-12-02 08:00", 5), (self.product, "2026-12-02 12:00", 7)], None,
             [("12-02(수)", store, "호두 깜빠뉴", "12개", "12개", "정상")]),
            ("12-03 13개", [(self.product, "2026-12-03 11:00", 13)], None,
             [("12-03(목)", store, "호두 깜빠뉴", "13개", "12개", "한도 초과")]),
            ("12-04 한도 미지정 20개", [(bread, "2026-12-04 11:00", 20)], None,
             [("12-04(금)", store, "우유 식빵", "20개", "20개", "정상")]),
            ("12-05 새 예약 2개", [(self.product, "2026-12-02 12:00", 7)], new_booking,
             [("12-02(수)", store, "호두 깜빠뉴", "7개", "12개", "정상"),
              ("12-05(토)", store, "호두 깜빠뉴", "2개", "12개", "정상")]),
        ]:
            with self.subTest(case=case):
                Reservation.objects.all().delete()  # Given
                for product, when, count in existing:
                    Reservation.objects.create(store=self.store, product=product, quantity=count, pickup_at=at(when), created_at=at(NOW))
                with frozen_now(NOW):  # When
                    if booking:
                        response = self.client.post("/reservations/new/", booking)
                    else:
                        response = self.client.get("/reservations/new/")
                self.assertEqual(self.table(response.content.decode("utf-8")), rows, f"{case}: 예약 현황 표")  # Then


class BadInputTest(PickupTestCase):
    # 기능: 잘못된 입력에는 입력 확인 안내를 보여 주고 저장하지 않는다 (N2) · F-PICKUP-011 · T-PICKUP-011-FUNC-001
    # 경우: 수량 글자 · 빈 날짜 · 시각 25:00 · 휴업 매장 · 판매 중지 상품 · 시각 빠짐 → 400 「입력을 확인해 주세요(매장, 상품, 수량, 날짜, 시각).」, 저장 0건(여섯 행 모두)
    def test_n2_bad_input_notice(self):
        closed = make_pickup_store("수원점")
        closed.is_open = False
        closed.save()
        make_product("단종 빵", self.bread, slug="old-bread", is_active=False)
        good = {"store": self.store.pk, "product": "walnut-campagne", "quantity": "2",
                "pickup_date": "2026-12-02", "pickup_time": "11:00"}
        for case, data in [
            ("수량 글자", {**good, "quantity": "두 개"}),
            ("빈 날짜", {**good, "pickup_date": ""}),
            ("시각 25:00", {**good, "pickup_time": "25:00"}),
            ("휴업 매장", {**good, "store": closed.pk}),
            ("판매 중지 상품", {**good, "product": "old-bread"}),
            ("시각 빠짐", {key: value for key, value in good.items() if key != "pickup_time"}),
        ]:
            with self.subTest(case=case):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):  # When
                    response = self.client.post("/reservations/new/", data)
                self.assertContains(  # Then
                    response, f'id="result-message">{MSG_INPUT}</p>', status_code=400, msg_prefix=case
                )
                self.assertEqual(saved_counts(), {"reservations": 0, "notifications": 0}, f"{case}의 저장 건수")


class ScreenTest(PickupTestCase):
    def options(self, html, name):
        select = re.search(rf'<select name="{name}".*?</select>', html, re.S).group(0)
        return [" ".join(text.split()) for text in re.findall(r"<option[^>]*>(.*?)</option>", select, re.S)]

    def value(self, html, name):
        return re.search(rf'<input[^>]*name="{name}"[^>]*value="([^"]*)"', html).group(1)

    # 기능: 예약 화면이 열리고 매장 · 상품 목록과 기본 입력값이 보인다 (N3) · F-COMMON-004 · T-COMMON-004-FUNC-001
    # 경우: 영업 매장 2곳 + 휴업 1곳 · 판매 중 상품 2개 + 중지 1개 · 12-01에 화면 열기 → 영업 매장만 이름순 · 판매 중만 종류 순서, 이름순 · 2026-12-02, 11:00, 1개
    def test_n3_pickup_screen_lists_and_defaults(self):
        make_pickup_store("강남점", opens=9, closes=21, closed_weekday=6)
        closed = make_pickup_store("수원점")
        closed.is_open = False
        closed.save()
        cake = make_category("케이크", "cake", display_order=1)
        make_product("녹차 롤", cake)
        make_product("단종 롤", cake, is_active=False)
        for case, expected in [
            ("매장 목록", ["강남점 (09:00~21:00, 일요일 휴무)", "본점 (08:00~20:00, 월요일 휴무)"]),
            ("상품 목록", ["케이크 · 녹차 롤", "식빵·하드빵 · 호두 깜빠뉴"]),
            ("기본 입력값", ["2026-12-02", "11:00", "1"]),
        ]:
            with self.subTest(case=case):
                with frozen_now(NOW):  # Given
                    response = self.client.get("/reservations/new/")  # When
                html = response.content.decode("utf-8")  # Then
                seen = {
                    "매장 목록": self.options(html, "store"),
                    "상품 목록": self.options(html, "product"),
                    "기본 입력값": [self.value(html, name) for name in ("pickup_date", "pickup_time", "quantity")],
                }
                self.assertEqual((response.status_code, seen[case]), (200, expected), case)
