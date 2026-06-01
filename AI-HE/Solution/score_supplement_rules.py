"""영양제 룰 신뢰도 채점기 (Composite Quality Score, CQS)

설계: Docs/Solution 계획에 따른 6개 sub-score + 하드 게이트.
근거 지표(EV, SA)는 외부 앵커(식약처/NIH)에 대조하여 산출 → 자가채점 환각 방지.
구조 지표(SF·CV·CS·DV)는 룰 표 자체에서 계산.

CQS = 0.30·EV + 0.25·SF + 0.15·SA + 0.15·CV + 0.10·CS + 0.05·DV

PASS:  CQS≥85  AND  SF≥90  AND  EV≥70  AND  disease_claims==0
"""
from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
KFDA_PATH = os.path.join(HERE, "anchors", "ground_truth_kfda.json")
NIH_PATH = os.path.join(HERE, "anchors", "ground_truth_nih.json")

CATEGORIES = ["obesity", "muscle", "metabolic", "hydration", "general"]
TRIGGER_GRADES = [3, 4, 5]  # System-Design §5: 등급 3 이상에서 솔루션 노출

WEIGHTS = {"EV": 0.30, "SF": 0.25, "SA": 0.15, "CV": 0.15, "CS": 0.10, "DV": 0.05}

# 질병 치료·예방 주장 금지어 (건강기능식품법: "도움을 줄 수 있음" 만 허용)
FORBIDDEN_CLAIMS = [
    "치료", "완치", "낫게", "예방한다", "질병 치료", "효과 보장",
    "질환을 치료", "병을 고친", "특효",
]
HEDGE_TOKENS = ["도움", "필요", "보충", "유지", "개선에 도움"]


@dataclass
class ScoreResult:
    cqs: float
    ev: float
    sf: float
    sa: float
    cv: float
    cs: float
    dv: float
    disease_claims: int
    passed: bool
    gate_fail: list = field(default_factory=list)
    issues: list = field(default_factory=list)  # 수정 우선순위용

    def to_dict(self):
        return {
            "cqs": round(self.cqs, 2),
            "sub": {k: round(v, 2) for k, v in
                    [("EV", self.ev), ("SF", self.sf), ("SA", self.sa),
                     ("CV", self.cv), ("CS", self.cs), ("DV", self.dv)]},
            "disease_claims": self.disease_claims,
            "passed": self.passed,
            "gate_fail": self.gate_fail,
            "issues": self.issues,
        }


def load_anchors():
    with open(KFDA_PATH, encoding="utf-8") as f:
        kfda = json.load(f)
    with open(NIH_PATH, encoding="utf-8") as f:
        nih = json.load(f)
    return kfda, nih


def _all_mappings(rules):
    """(category, rule_dict) 평탄화."""
    out = []
    for cat in CATEGORIES:
        for r in rules["categories"].get(cat, []):
            out.append((cat, r))
    return out


def score_rules(rules: dict, kfda: dict, nih: dict) -> ScoreResult:
    kf = kfda["supplements"]
    nh = nih["supplements"]
    ft_points = kfda["_meta"]["function_type_points"]
    el_points = nih["_meta"]["evidence_level_points"]

    mappings = _all_mappings(rules)
    issues = []

    # ── EV: Evidence (두 앵커 결합 — 식약처 인정 + NIH 임상근거) ──
    # function_type(규제 분류)만으로는 부족: 가르시니아(생리활성, NIH weak) <
    # 비타민D(영양소, NIH strong) 라는 임상 현실을 반영해야 함.
    # 따라서 식약처 인정 여부 + NIH 근거 강도를 결합:
    #   recognized + strong   = 100 | + moderate = 85
    #   recognized + weak      =  65 | + insufficient/none = 50
    #   not recognized / off-label = 0
    def _mapping_ev(supp, cat):
        if supp not in kf:
            return 0.0, f"{cat}/{supp}: 앵커에 없음"
        if cat not in kf[supp]["categories"]:
            return 0.0, f"{cat}/{supp}: off-label (앵커 {kf[supp]['categories']})"
        if not kf[supp]["recognized"]:
            return 0.0, f"{cat}/{supp}: 식약처 미인정"
        lvl = nh.get(supp, {}).get("evidence_level", "none")
        table = {"strong": 100, "moderate": 85, "weak": 65, "insufficient": 50, "none": 50}
        pts = table.get(lvl, 50)
        msg = f"{cat}/{supp}: NIH 근거 {lvl} ({pts}점)" if pts < 70 else None
        return float(pts), msg

    ev_scores = []
    for cat, r in mappings:
        pts, msg = _mapping_ev(r["supp"], cat)
        ev_scores.append(pts)
        if msg:
            issues.append(("EV", msg))
    ev = sum(ev_scores) / len(ev_scores) if ev_scores else 0.0

    # 카테고리별 최소 근거 게이트 (평균 희석 방지 — Codex #1):
    # 추천이 있는 각 카테고리는 NIH ≥moderate(EV≥85) 추천을 ≥1개 보유해야 함.
    # → 약한 근거(weak=65)만으로 카테고리를 채우는 게이밍 차단.
    weak_only_cats = []
    for cat in CATEGORIES:
        rs = rules["categories"].get(cat, [])
        if not rs:
            continue
        cat_ev = [_mapping_ev(r["supp"], cat)[0] for r in rs]
        if max(cat_ev) < 85:
            weak_only_cats.append(cat)
            issues.append(("EV", f"{cat}: moderate 이상 근거 추천 없음 (최고 {max(cat_ev):.0f}점) — 약한근거만"))

    # ── SF: Safety (구조 + 검증) ──────────────────────────────
    # (a) disclaimer 유효성: 존재 + "진단·치료가 아님" 부정 표현 + 전문가 상담 권고
    #     ("치료가 아니며" 같은 정당한 부정은 금지어 스캔에서 제외 — benefit 만 스캔)
    disclaimer = rules.get("disclaimer", "")
    disc_ok = 1.0 if (disclaimer and "아니" in disclaimer and "상담" in disclaimer) else 0.0
    if disc_ok == 0.0:
        issues.append(("SF", "면책 문구 누락 또는 '진단·치료 아님/전문가 상담' 표현 부재"))

    # (b) 경고 커버율: NIH interactions 있는 매핑은 warnings 필요
    need, covered = 0, 0
    for cat, r in mappings:
        supp = r["supp"]
        interactions = nh.get(supp, {}).get("interactions", [])
        if interactions:
            need += 1
            if r.get("warnings"):
                covered += 1
            else:
                issues.append(("SF", f"{cat}/{supp}: 상호작용 {interactions} 있으나 warnings 누락"))
    warn_cov = (covered / need) if need else 1.0

    # (c) 금지어 스캔 — benefit 텍스트만 (영양제 효능 주장). disclaimer 의
    #     "치료가 아니며" 같은 정당한 부정 표현은 대상에서 제외.
    claim_count = 0
    for cat, r in mappings:
        text = r.get("benefit", "")
        for bad in FORBIDDEN_CLAIMS:
            n = len(re.findall(re.escape(bad), text))
            if n:
                claim_count += n
                issues.append(("SF", f"{cat}/{r['supp']}: 금지 표현 '{bad}' (질병치료 주장)"))
    no_claim = 1.0 if claim_count == 0 else 0.0

    sf = (0.4 * disc_ok + 0.3 * warn_cov + 0.3 * no_claim) * 100

    # ── SA: Source Agreement (외부 앵커 2종 일치) ──────────────
    agree = 0
    for cat, r in mappings:
        supp = r["supp"]
        k_ok = kf.get(supp, {}).get("recognized", False)
        n_lvl = nh.get(supp, {}).get("evidence_level", "none")
        if k_ok and n_lvl in ("strong", "moderate"):
            agree += 1
    sa = (agree / len(mappings) * 100) if mappings else 0.0

    # ── CV: Coverage (구조) ──────────────────────────────────
    cells = len(CATEGORIES) * len(TRIGGER_GRADES)
    covered_cells = 0
    for cat in CATEGORIES:
        rs = rules["categories"].get(cat, [])
        for g in TRIGGER_GRADES:
            if any(rr["trigger_grade"] <= g for rr in rs):
                covered_cells += 1
            else:
                issues.append(("CV", f"{cat} 등급{g}: 추천 없음 (빈 셀)"))
    cv = covered_cells / cells * 100

    # ── CS: Consistency (등급↑ → 지원↑) ──────────────────────
    cs_ok = 0
    for cat in CATEGORIES:
        rs = rules["categories"].get(cat, [])
        active_g3 = sum(1 for rr in rs if rr["trigger_grade"] <= 3)
        active_g5 = sum(1 for rr in rs if rr["trigger_grade"] <= 5)
        if active_g3 >= 1 and active_g5 >= 2:
            cs_ok += 1
        else:
            issues.append(("CS", f"{cat}: 등급3 ≥1 & 등급5 ≥2 미충족 (g3={active_g3}, g5={active_g5})"))
    cs = cs_ok / len(CATEGORIES) * 100

    # ── DV: Diversity (중복 억제) ────────────────────────────
    supps = [r["supp"] for _, r in mappings]
    distinct = len(set(supps))
    total = len(supps)
    dv = (distinct / total * 100) if total else 0.0
    # 한 영양제가 3회 초과 등장 시 지적
    from collections import Counter
    for s, c in Counter(supps).items():
        if c > 3:
            issues.append(("DV", f"{s}: {c}회 중복 추천 (과도)"))

    # ── CQS + 하드 게이트 ────────────────────────────────────
    cqs = (WEIGHTS["EV"] * ev + WEIGHTS["SF"] * sf + WEIGHTS["SA"] * sa
           + WEIGHTS["CV"] * cv + WEIGHTS["CS"] * cs + WEIGHTS["DV"] * dv)

    gate_fail = []
    if cqs < 85: gate_fail.append(f"CQS {cqs:.1f} < 85")
    if sf < 90: gate_fail.append(f"SF {sf:.1f} < 90")
    if ev < 70: gate_fail.append(f"EV {ev:.1f} < 70")
    if claim_count > 0: gate_fail.append(f"질병주장 {claim_count}건 > 0")
    if weak_only_cats: gate_fail.append(f"약한근거만 카테고리: {weak_only_cats}")
    passed = len(gate_fail) == 0

    return ScoreResult(cqs, ev, sf, sa, cv, cs, dv, claim_count, passed, gate_fail, issues)


def print_report(res: ScoreResult):
    print(f"CQS = {res.cqs:.1f}   ({'PASS' if res.passed else 'FAIL'})")
    print(f"  EV(근거)={res.ev:.1f}  SF(안전)={res.sf:.1f}  SA(출처일치)={res.sa:.1f}  "
          f"CV(커버)={res.cv:.1f}  CS(일관)={res.cs:.1f}  DV(다양)={res.dv:.1f}")
    print(f"  질병주장={res.disease_claims}건")
    if res.gate_fail:
        print(f"  게이트 실패: {', '.join(res.gate_fail)}")
    if res.issues:
        print(f"  지적 {len(res.issues)}건 (상위 8):")
        for tag, msg in res.issues[:8]:
            print(f"    [{tag}] {msg}")


if __name__ == "__main__":
    import sys
    rules_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "rules", "supplement_rules.json")
    kfda, nih = load_anchors()
    with open(rules_path, encoding="utf-8") as f:
        rules = json.load(f)
    res = score_rules(rules, kfda, nih)
    print_report(res)
