"""5개 출력 각각에 대해 Linear/Ridge/Poly2+Ridge 실측."""
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import PolynomialFeatures

from data import OUTPUT_FIELDS, load_dataset, grade

ds = load_dataset()
print(f"\n{'Task':<18} {'Linear MAE':>11} {'Ridge MAE':>11} {'Poly2+R MAE':>12} {'GradeAcc(L)':>12} {'GradeAcc(P2)':>13}")
print("-" * 80)

per_task_mae_linear = []
per_task_mae_poly = []

for i, field in enumerate(OUTPUT_FIELDS):
    y_tr = ds.Y_train[:, i]
    y_va = ds.Y_val[:, i]

    # Linear (Ridge α=0.01)
    lr = Ridge(alpha=0.01).fit(ds.X_train, y_tr)
    p_lr = np.clip(lr.predict(ds.X_val), 0, 1)
    mae_lr = float(np.mean(np.abs(y_va - p_lr)) * 100)

    # Ridge with grid
    best_r = np.inf
    for a in [0.01, 0.1, 1.0, 10.0]:
        r = Ridge(alpha=a).fit(ds.X_train, y_tr)
        m = float(np.mean(np.abs(y_va - np.clip(r.predict(ds.X_val), 0, 1))) * 100)
        if m < best_r:
            best_r = m

    # Poly2+Ridge
    poly = PolynomialFeatures(degree=2, include_bias=False)
    X_tr_p = poly.fit_transform(ds.X_train)
    X_va_p = poly.transform(ds.X_val)
    best_p = np.inf
    best_pred_p = None
    for a in [0.1, 1.0, 10.0, 100.0]:
        r = Ridge(alpha=a).fit(X_tr_p, y_tr)
        pp = np.clip(r.predict(X_va_p), 0, 1)
        m = float(np.mean(np.abs(y_va - pp)) * 100)
        if m < best_p:
            best_p = m
            best_pred_p = pp

    per_task_mae_linear.append(mae_lr)
    per_task_mae_poly.append(best_p)

    # Grade accuracy (overallScore에서만 의미)
    if field == "overallScore":
        g_t = grade(y_va)
        g_l = grade(p_lr)
        g_p = grade(best_pred_p)
        grade_l = float(np.mean(g_t == g_l))
        grade_p = float(np.mean(g_t == g_p))
        grade_l_str = f"{grade_l:.3f}"
        grade_p_str = f"{grade_p:.3f}"
    else:
        grade_l_str = "-"
        grade_p_str = "-"

    print(f"{field:<18} {mae_lr:>11.3f} {best_r:>11.3f} {best_p:>12.3f} {grade_l_str:>12} {grade_p_str:>13}")

print("-" * 80)
print(f"{'평균':<18} {np.mean(per_task_mae_linear):>11.3f} {'':>11} {np.mean(per_task_mae_poly):>12.3f}")

# 현재 모델 비교
print("\n현재 자체 모델 (multi-output quadratic, H=8) Test 결과 (참고):")
print(f"  overallScore Test MAE: 0.350")
print(f"  per_task MSE: obesity 0.0004, muscle 0.0058, metabolic 0.0666, hydration 0.0013, overall 3e-5")

# 5 분리 모델의 종합 추정
print(f"\n분리 5 모델 (Ridge) 평균 MAE = {np.mean(per_task_mae_linear):.3f}")
print(f"분리 5 모델 (Poly2+Ridge) 평균 MAE = {np.mean(per_task_mae_poly):.3f}")
