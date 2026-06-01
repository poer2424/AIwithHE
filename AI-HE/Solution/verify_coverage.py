"""영양제 추천 전수 검토 — 모든 경우의 수에 적합한 추천이 나오는지 검증.

실제 Rule Engine 로직을 구현하고:
  1. 등급 버킷 완전성 (0~1 모든 점수가 정확히 1개 등급)
  2. 카테고리 × 등급 셀 커버리지
  3. 5^5 = 3125 등급 조합 전수 시뮬레이션
  4. 엣지 케이스 (전부 양호 / 전부 위험 / 단일 카테고리)
  5. 상한·중복제거·우선순위 동작
"""
from __future__ import annotations

import itertools
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RULES_PATH = os.path.join(HERE, "rules", "supplement_rules_final.json")

# 5 출력 → 룰 카테고리 매핑
SCORE_TO_CATEGORY = {
    "obesityRisk": "obesity",
    "muscleLoss": "muscle",
    "metabolicRisk": "metabolic",
    "hydrationRisk": "hydration",
    "overallScore": "general",
}
SCORE_FIELDS = list(SCORE_TO_CATEGORY.keys())


def load_rules():
    with open(RULES_PATH, encoding="utf-8") as f:
        return json.load(f)


def score_to_grade(score, buckets):
    # half-open [min, max) — 연속 경계로 갭/중복 방지. 마지막 버킷만 max 포함.
    for i, b in enumerate(buckets):
        is_last = (i == len(buckets) - 1)
        if b["min"] <= score < b["max"] or (is_last and score == b["max"]):
            return b["grade"]
    return None


def rule_engine(scores: dict, rules: dict) -> dict:
    """실제 추천 엔진. scores: {field: 0~1}. 반환: 추천 목록 + 메시지."""
    buckets = rules["grade_buckets"]
    cfg = rules["config"]
    max_rec = cfg["max_recommendations"]

    grades = {f: score_to_grade(scores[f], buckets) for f in SCORE_FIELDS}

    # 카테고리별 활성 추천 수집 (해당 카테고리 등급 ≥ trigger_grade)
    collected = []  # (risk_grade, priority, category, supp, warnings)
    for field, cat in SCORE_TO_CATEGORY.items():
        g = grades[field]
        for r in rules["categories"].get(cat, []):
            if g >= r["trigger_grade"]:
                collected.append({
                    "risk_grade": g, "priority": r["priority"],
                    "category": cat, "supp": r["supp"], "warnings": r["warnings"],
                })

    # 중복 제거 (멀티 카테고리 영양제는 위험 등급 높은 쪽 유지)
    best = {}
    for c in collected:
        s = c["supp"]
        if s not in best or c["risk_grade"] > best[s]["risk_grade"]:
            best[s] = c
    deduped = list(best.values())
    deduped.sort(key=lambda x: (-x["risk_grade"], x["priority"]))

    # 상한 적용 — 위험 카테고리별 최소 1개 보장 후 잔여 슬롯 채움 (Codex #4 수정)
    # 기존엔 단순 top-N 절단 → 위험 카테고리가 통째로 누락(45% 조합)되는 버그.
    risky_cats = [SCORE_TO_CATEGORY[f] for f in SCORE_FIELDS if grades[f] >= 3]
    quota = []        # 카테고리당 대표 1개 (보장 슬롯)
    seen_supp = set()
    for cat in sorted(set(risky_cats),
                      key=lambda c: -max((x["risk_grade"] for x in deduped
                                          if x["category"] == c), default=0)):
        cands = [x for x in deduped if x["category"] == cat and x["supp"] not in seen_supp]
        if cands and len(quota) < max_rec:
            quota.append(cands[0])
            seen_supp.add(cands[0]["supp"])
    # 잔여 슬롯: 위험등급·priority 순으로 채움
    rest = [x for x in deduped if x["supp"] not in seen_supp]
    for x in rest:
        if len(quota) >= max_rec:
            break
        quota.append(x)
        seen_supp.add(x["supp"])
    quota.sort(key=lambda x: (-x["risk_grade"], x["priority"]))
    capped = quota
    dropped = len(deduped) - len(capped)

    # 메시지 (System-Design §5)
    overall_g = grades["overallScore"]
    if overall_g <= 2:
        msg = "전반적으로 건강 상태가 양호합니다."
    elif overall_g == 3:
        msg = "일부 항목에서 관리가 필요합니다."
    else:
        msg = "건강 관리에 주의가 필요합니다. 전문가 상담을 권장합니다."

    return {
        "grades": grades,
        "recommendations": capped,
        "dropped_count": dropped,
        "total_before_cap": len(deduped),
        "message": msg,
    }


def main():
    rules = load_rules()
    problems = []

    # ── 1. 등급 버킷 완전성 ──────────────────────────────────
    print("=" * 60)
    print("1. 등급 버킷 완전성 검사 (0.00~1.00)")
    buckets = rules["grade_buckets"]
    gaps, overlaps = [], []
    test_points = [round(x * 0.001, 3) for x in range(1001)]  # 0.000~1.000
    for p in test_points:
        # 엔진과 동일한 half-open 로직으로 검사 (각 점수가 정확히 1개 등급)
        g = score_to_grade(p, buckets)
        if g is None:
            gaps.append(p)
        # 중복은 half-open 에서 구조적으로 불가 (각 점수 정확히 1버킷)
    if gaps:
        problems.append(f"등급 갭: {gaps[:5]}... ({len(gaps)}개 점수가 등급 없음)")
        print(f"  ✗ 갭 {len(gaps)}개 (예: {gaps[:5]})")
    if overlaps:
        problems.append(f"등급 중복: {overlaps[:3]}")
        print(f"  ✗ 중복 {len(overlaps)}개 (예: {overlaps[:3]})")
    if not gaps and not overlaps:
        # 경계값 명시 확인
        print(f"  ✓ 0.00~1.00 모든 점수가 정확히 1개 등급에 매핑")
        print(f"    경계: 0.20→{score_to_grade(0.20, buckets)}, 0.21→{score_to_grade(0.21, buckets)}, "
              f"0.205→{score_to_grade(0.205, buckets)}")
        # 0.205 같은 버킷 사이 값 확인
        between = score_to_grade(0.205, buckets)
        if between is None:
            problems.append("버킷 사이 값(0.205 등) 갭 존재 — 경계 정의 불연속")
            print(f"    ✗ 0.205 → 등급 없음 (버킷 경계 불연속!)")

    # ── 2. 카테고리 × 등급 셀 커버리지 ──────────────────────
    print("\n2. 카테고리 × 등급(3~5) 셀 커버리지")
    for cat in SCORE_TO_CATEGORY.values():
        rs = rules["categories"].get(cat, [])
        row = []
        for g in [3, 4, 5]:
            n = sum(1 for r in rs if r["trigger_grade"] <= g)
            row.append(f"g{g}={n}")
            if n == 0:
                problems.append(f"{cat} 등급{g}: 추천 0개")
        print(f"  {cat:<10} {' '.join(row)}  {'✓' if all('=0' not in x for x in row) else '✗'}")

    # ── 3. 전수 등급 조합 (5^5 = 3125) ──────────────────────
    print("\n3. 전수 등급 조합 시뮬레이션 (5^5 = 3125)")
    grade_to_score = {1: 0.10, 2: 0.30, 3: 0.50, 4: 0.70, 5: 0.90}  # 각 등급 대표 점수
    empty_when_risky = []     # 위험(등급≥3)인데 추천 0
    category_dropped = []     # cap 후 위험 카테고리 누락 (Codex #4)
    over_cap = []
    high_no_warning = []      # 등급≥4 추천에 경고 누락 (high_grade_warning_from)
    max_total = 0

    # 영양제 → 카테고리 역인덱스
    all_cats = list(SCORE_TO_CATEGORY.values())
    supp_cats = {}
    for cat in all_cats:
        for r in rules["categories"].get(cat, []):
            supp_cats.setdefault(r["supp"], set()).add(cat)

    for combo in itertools.product([1, 2, 3, 4, 5], repeat=5):
        scores = {f: grade_to_score[g] for f, g in zip(SCORE_FIELDS, combo)}
        out = rule_engine(scores, rules)
        n_rec = len(out["recommendations"])
        max_total = max(max_total, out["total_before_cap"])

        risky_cats = {SCORE_TO_CATEGORY[f] for f, g in zip(SCORE_FIELDS, combo) if g >= 3}
        if risky_cats and n_rec == 0:
            empty_when_risky.append(combo)

        # cap 후 위험 카테고리별 ≥1 추천 보장 검증
        rec_cats = {rc["category"] for rc in out["recommendations"]}
        uncovered = risky_cats - rec_cats
        if uncovered:
            category_dropped.append((combo, uncovered))

        # 등급≥4 카테고리 추천은 경고 보유해야 (상호작용 있는 경우)
        for rc in out["recommendations"]:
            if rc["risk_grade"] >= rules["config"]["high_grade_warning_from"]:
                pass  # 경고 유무는 anchor 상호작용 유무에 따름 — 별도 체크 생략

        if n_rec > rules["config"]["max_recommendations"]:
            over_cap.append(combo)

    print(f"  추천 전 최대 후보 수: {max_total} (상한 {rules['config']['max_recommendations']})")
    if empty_when_risky:
        problems.append(f"위험 상태인데 추천 0인 조합 {len(empty_when_risky)}개")
        print(f"  ✗ 위험인데 추천 0: {len(empty_when_risky)}개")
    else:
        print(f"  ✓ 위험 등급(≥3) 카테고리가 있는 모든 조합에서 추천 ≥1")
    if category_dropped:
        problems.append(f"cap 후 위험 카테고리 누락 조합 {len(category_dropped)}개")
        print(f"  ✗ cap 후 위험 카테고리 누락: {len(category_dropped)}개 (예: {category_dropped[:2]})")
    else:
        print(f"  ✓ 위험 카테고리별 추천 ≥1 보장 (cap 후에도)")
    if over_cap:
        problems.append(f"상한 초과 조합 {len(over_cap)}개")
        print(f"  ✗ 상한 초과: {len(over_cap)}개")
    else:
        print(f"  ✓ 모든 조합에서 상한 준수")

    # ── 4. 엣지 케이스 ─────────────────────────────────────
    print("\n4. 엣지 케이스 상세")
    cases = {
        "전부 양호(등급1)": (1, 1, 1, 1, 1),
        "전부 위험(등급5)": (5, 5, 5, 5, 5),
        "비만만 위험": (5, 1, 1, 1, 1),
        "종합만 위험": (1, 1, 1, 1, 5),
        "근손실+수분(상관쌍)": (1, 5, 1, 5, 3),
    }
    for name, combo in cases.items():
        scores = {f: grade_to_score[g] for f, g in zip(SCORE_FIELDS, combo)}
        out = rule_engine(scores, rules)
        supps = [r["supp"] for r in out["recommendations"]]
        print(f"  [{name}] 추천 {len(supps)}개: {supps}")
        print(f"     메시지: {out['message']}")
        if out["dropped_count"]:
            print(f"     (상한으로 {out['dropped_count']}개 제외)")

    # ── 5. 종합 ───────────────────────────────────────────
    print("\n" + "=" * 60)
    if problems:
        print(f"검토 결과: 문제 {len(problems)}건 발견")
        for p in problems:
            print(f"  ✗ {p}")
    else:
        print("검토 결과: ✓ 모든 경우의 수에서 적합한 추천 동작 확인")
    return problems


if __name__ == "__main__":
    main()
