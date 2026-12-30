"""Mô hình dự báo nhân sự có kiểm chứng (thuần toán, không chạm DB).

Phương pháp minh bạch để trình bày trước hội đồng:
- Xu hướng: hồi quy tuyến tính có trọng số suy giảm (tháng gần đây nặng hơn).
- Mùa vụ: chỉ áp dụng khi có >=13 tháng lịch sử (so cùng tháng năm trước),
  hệ số mùa vụ bị giảm chấn 50% để tránh phóng đại từ một năm dữ liệu.
- Khoảng dự báo 80%: từ độ lệch chuẩn phần dư của mô hình, nới theo horizon.
- Backtest rolling-origin: cắt chuỗi tại nhiều điểm quá khứ, dự báo tháng kế
  tiếp và đo MAE/MAPE thật — độ tin cậy công bố kèm kết quả, không nói miệng.
"""
from __future__ import annotations

import math

Z80 = 1.2816  # phân vị chuẩn cho khoảng tin cậy 80%


def _wls_trend(values: list[float], decay: float = 0.85):
    """Hồi quy tuyến tính có trọng số; trả (intercept, slope, residuals)."""
    n = len(values)
    if n == 0:
        return 0.0, 0.0, []
    if n == 1:
        return values[0], 0.0, [0.0]
    weights = [decay ** (n - 1 - i) for i in range(n)]
    sw = sum(weights)
    x_mean = sum(w * i for i, w in enumerate(weights)) / sw
    y_mean = sum(w * y for w, y in zip(weights, values)) / sw
    denom = sum(w * (i - x_mean) ** 2 for i, w in enumerate(weights))
    slope = (sum(w * (i - x_mean) * (y - y_mean)
                 for i, (w, y) in enumerate(zip(weights, values))) / denom
             if denom else 0.0)
    intercept = y_mean - slope * x_mean
    residuals = [y - (intercept + slope * i) for i, y in enumerate(values)]
    return intercept, slope, residuals


def _seasonal_offsets(values: list[float], months: list[int]) -> dict[int, float]:
    """Độ lệch mùa vụ theo tháng (1-12), chỉ khi đủ >=13 điểm lịch sử."""
    if len(values) < 13:
        return {}
    intercept, slope, residuals = _wls_trend(values)
    by_month: dict[int, list[float]] = {}
    for month, resid in zip(months, residuals):
        by_month.setdefault(month, []).append(resid)
    # Giảm chấn 50%: một năm dữ liệu chưa đủ để tin trọn hệ số mùa vụ.
    return {m: (sum(rs) / len(rs)) * 0.5 for m, rs in by_month.items()}


def forecast(values: list[float], months: list[int], horizon: int = 3,
             floor: float = 0.0, ceil: float | None = None) -> dict:
    """Dự báo `horizon` bước tới kèm khoảng 80% cho từng bước.

    months: số tháng (1-12) tương ứng từng điểm lịch sử, để tính mùa vụ.
    Trả dict: points [(mean, low, high)], slope, sigma, seasonal (bool).
    """
    n = len(values)
    if n == 0:
        return {"points": [], "slope": 0.0, "sigma": 0.0, "seasonal": False}
    intercept, slope, residuals = _wls_trend(values)
    seasonal = _seasonal_offsets(values, months)
    if seasonal:
        adj_resid = [r - seasonal.get(m, 0.0) for r, m in zip(residuals, months)]
    else:
        adj_resid = residuals
    dof = max(n - 2, 1)
    sigma = math.sqrt(sum(r * r for r in adj_resid) / dof) if n >= 3 else \
        (abs(values[-1]) * 0.25 + 0.5)
    last_month = months[-1] if months else 1
    points = []
    for h in range(1, horizon + 1):
        month = (last_month + h - 1) % 12 + 1
        mean = intercept + slope * (n - 1 + h) + seasonal.get(month, 0.0)
        # Khoảng nới theo horizon + bất định ước lượng tham số.
        half = Z80 * sigma * math.sqrt(1 + 1 / max(n, 1) + 0.15 * (h - 1))
        low, high = mean - half, mean + half
        mean = max(mean, floor)
        low = max(low, floor)
        high = max(high, low)
        if ceil is not None:
            mean, low, high = min(mean, ceil), min(low, ceil), min(high, ceil)
        points.append((mean, low, high))
    return {"points": points, "slope": slope, "sigma": sigma,
            "seasonal": bool(seasonal)}


def backtest(values: list[float], months: list[int], min_train: int = 4) -> dict:
    """Rolling-origin 1 bước: MAE/MAPE thật trên các điểm cắt quá khứ."""
    errors: list[float] = []
    pct_errors: list[float] = []
    for cut in range(min_train, len(values)):
        result = forecast(values[:cut], months[:cut], horizon=1)
        if not result["points"]:
            continue
        predicted = result["points"][0][0]
        actual = values[cut]
        errors.append(abs(predicted - actual))
        if actual:
            pct_errors.append(abs(predicted - actual) / abs(actual) * 100)
    if not errors:
        return {"n": 0, "mae": None, "mape": None}
    return {
        "n": len(errors),
        "mae": sum(errors) / len(errors),
        "mape": (sum(pct_errors) / len(pct_errors)) if pct_errors else None,
    }


def confidence_label(n_complete: int, mape: float | None) -> tuple[str, str]:
    """(mức, giải thích) — lịch sử ngắn hoặc sai số lớn thì nói thẳng thấp."""
    if n_complete < 4:
        return "thấp", f"chỉ có {n_complete} tháng dữ liệu hoàn chỉnh"
    if n_complete < 8 or (mape is not None and mape > 35):
        return "trung bình", (f"{n_complete} tháng hoàn chỉnh"
                              + (f", MAPE backtest {mape:.0f}%" if mape is not None else ""))
    return "khá", (f"{n_complete} tháng hoàn chỉnh"
                   + (f", MAPE backtest {mape:.0f}%" if mape is not None else ""))
