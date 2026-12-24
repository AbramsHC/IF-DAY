#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据链共享判定 + 静默（EMCON）。

模型（简化版）：
  - 水面舰艇之间：链路通就能**直接互通**，不再按比例打折扣，
    区别只在链路距离、时延（CEC 30ms / 综合链路 120ms / 老舰 300ms）
  - 其它平台（飞机/直升机/潜艇/岸基/辅助舰）保留 share_ratio 折扣
  - 卫星链路（cn_sat_dl）是超视距备份，时延高，先占位
  - **静默**：单位 silent=True 时自己不发射，别人收不到它的数据；
    它仍然可以接收别人的数据（被动监听不改）

接口：
  share_from(sender, receiver, distance) -> 0..1   单向共享比例
  share_fraction(a, b, distance)         -> 0..1   双向（取较小值，任一静默则 0）
  link_delay_ms(a, b, distance)          -> ms
  set_silent(unit, on)                             手动进入/退出静默
"""

from __future__ import annotations

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load_datalinks():
    rows = json.loads((DATA / "datalinks.json").read_text(encoding="utf-8"))
    return {r["id"]: r for r in rows}


def _link_pair(unit_a, unit_b, datalinks):
    """返回 (链路A, 链路B)；任一方没有或未定义则 None。"""
    dl = datalinks or load_datalinks()
    a = unit_a.get("datalink")
    b = unit_b.get("datalink")
    if not a or not b:
        return None
    la, lb = dl.get(a), dl.get(b)
    if la is None or lb is None:
        return None
    return la, lb


def _in_range(la, lb, distance_m):
    return distance_m <= min(float(la["range_m"]), float(lb["range_m"]))


def share_from(sender: dict, receiver: dict, distance_m: float,
               datalinks: dict | None = None) -> float:
    """sender → receiver 能共享多少比例的数据。sender 静默时为 0。"""
    if sender.get("silent"):
        return 0.0
    pair = _link_pair(sender, receiver, datalinks)
    if pair is None:
        return 0.0
    la, lb = pair
    if not _in_range(la, lb, distance_m):
        return 0.0
    return min(float(la["share_ratio"]), float(lb["share_ratio"]))


def share_fraction(unit_a: dict, unit_b: dict, distance_m: float,
                   datalinks: dict | None = None) -> float:
    """双向共享比例：取两个方向的较小值（正常互通就是 1）。"""
    f1 = share_from(unit_a, unit_b, distance_m, datalinks)
    f2 = share_from(unit_b, unit_a, distance_m, datalinks)
    return min(f1, f2)


def link_delay_ms(unit_a: dict, unit_b: dict, distance_m: float,
                  datalinks: dict | None = None) -> float:
    pair = _link_pair(unit_a, unit_b, datalinks)
    if pair is None:
        return float("inf")
    la, lb = pair
    if not _in_range(la, lb, distance_m):
        return float("inf")
    return max(float(la["latency_ms"]), float(lb["latency_ms"]))


def can_share(unit_a: dict, unit_b: dict, distance_m: float,
              datalinks: dict | None = None) -> bool:
    return share_fraction(unit_a, unit_b, distance_m, datalinks) > 0.0


def set_silent(unit: dict, on: bool = True) -> None:
    """手动进入/退出静默。"""
    unit["silent"] = bool(on)


def main():
    dl = load_datalinks()
    ship_a = {"id": "055", "datalink": "cn_cec", "silent": False}
    ship_b = {"id": "052D", "datalink": "cn_navy_dl", "silent": False}
    sub = {"id": "039B", "datalink": "cn_sub_dl", "silent": False}

    print("== 水面舰艇：直接互通，只有时延差异 ==")
    for d in (50e3, 300e3, 450e3):
        print(f"  055↔052D {d/1000:.0f}km  共享 {share_fraction(ship_a, ship_b, d, dl):.2f}  "
              f"时延 {link_delay_ms(ship_a, ship_b, d, dl):.0f} ms")

    print("\n== 静默 ==")
    set_silent(ship_a, True)
    print(f"  055 静默后 055→052D {share_from(ship_a, ship_b, 100e3, dl):.2f}，"
          f"052D→055 {share_from(ship_b, ship_a, 100e3, dl):.2f}")
    set_silent(ship_a, False)
    print(f"  退出静默   055→052D {share_from(ship_a, ship_b, 100e3, dl):.2f}")

    print("\n== 潜艇（保留比例折扣） ==")
    print(f"  039B↔055 100km  共享 {share_fraction(sub, ship_a, 100e3, dl):.2f}  "
          f"时延 {link_delay_ms(sub, ship_a, 100e3, dl):.0f} ms")


if __name__ == "__main__":
    main()
