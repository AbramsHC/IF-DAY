#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""行为脚本引擎：巡航 / 绕飞 / 自动交战 / 返航。

单位运行时字段（不是数据文件里的）：
    pos          [x, y]（米，平面坐标；真实游戏里换经纬度）
    speed_mps    当前速度
    heading_deg  航向
    alt_m        高度
    script       {"orders": [ {...}, ... ], "index": 0, ...}

每条 order 的格式：
    {"mode": "cruise", "waypoints": [[x, y], ...], "loop": true, "speed_mps": 250}
    {"mode": "orbit", "center": [x, y], "radius_m": 30000, "direction": 1,
     "speed_mps": 250, "turns": 3}
    {"mode": "auto_engage", "max_range_m": 100000, "cooldown_s": 5}
    {"mode": "rtb", "home": [x, y]}
    {"mode": "hold"}

tick(unit, dt, contacts=()) 返回事件列表：
    {"type": "fire", "unit": id, "weapon": wid, "target": tid, "range_m": r}
    {"type": "order_complete", "mode": mode}
    {"type": "script_done"}
"""

from __future__ import annotations

import math

from sim import engagement, geo

ARRIVE_M = 1500.0


def _load_weapons():
    return engagement.weapon_catalog()


def _dist(a, b):
    return math.hypot(geo.wrap_pos_dx(b[0] - a[0]), b[1] - a[1])


def _move_to(unit, target, speed, dt):
    """向目标移动，返回剩余距离。"""
    pos = unit["pos"]
    dx = geo.wrap_pos_dx(target[0] - pos[0])
    dy = target[1] - pos[1]
    d = math.hypot(dx, dy)
    if d < 1e-9:
        return 0.0
    unit["heading_deg"] = math.degrees(math.atan2(dx, dy)) % 360.0
    step = min(speed * dt, d)
    unit["pos"] = [pos[0] + dx / d * step, pos[1] + dy / d * step]
    return d - step


def _advance(unit):
    sc = unit["script"]
    sc["index"] += 1
    for k in ("wp_index", "orbit_angle", "cooldown_s", "auto_batch_target"):
        sc.pop(k, None)


def _mode_speed(unit, order, default=200.0):
    return float(order.get("speed_mps", unit.get("speed_mps", default)))


AIR_CATS = {"fighter", "bomber", "aew", "ew", "transport", "tanker",
            "trainer", "uav", "helicopter"}
SHIP_CATS = {"carrier", "cruiser", "destroyer", "frigate", "corvette",
             "missile_boat", "amphibious", "submarine", "auxiliary_supply",
             "hospital", "salvage", "submarine_support", "minesweeper",
             "training"}

# 自动攻击（auto_engage / patrol / follow / 自动防空）对同一目标的最大攻击次数。
# 一次“批次”最多 4 发；打满后优先把剩余自动攻击弹药分配给下一个目标。
# 手动攻击（武器分配、attack 指令）不受此限制。
AUTO_ATTACK_BATCH_SIZE = 4
AUTO_ATTACK_LIMIT_AIR = AUTO_ATTACK_BATCH_SIZE
AUTO_ATTACK_LIMIT_SURFACE_GROUND = AUTO_ATTACK_BATCH_SIZE


def auto_attack_limit(unit, target=None):
    """单个自动攻击目标的自动攻击批次上限。

    默认每目标 4 发；WRA-lite 的 salvo 可按目标域覆盖。
    """
    if target is not None:
        try:
            return int(engagement.wra_for(unit, target).get(
                "salvo", AUTO_ATTACK_BATCH_SIZE))
        except (TypeError, ValueError):
            pass
    return AUTO_ATTACK_BATCH_SIZE


def auto_attack_counts(unit):
    """返回该单位对每个目标的自动攻击次数表；字段随单位存档。"""
    counts = (unit or {}).get("auto_attack_targets")
    if not isinstance(counts, dict):
        counts = {}
        if isinstance(unit, dict):
            unit["auto_attack_targets"] = counts
    return counts


def auto_attack_allowed(unit, target_id, target=None):
    if not target_id:
        return True
    counts = auto_attack_counts(unit)
    return (int(counts.get(str(target_id), 0) or 0)
            < auto_attack_limit(unit, target))


def record_auto_attack(unit, target_id):
    if not target_id:
        return
    tid = str(target_id)
    counts = auto_attack_counts(unit)
    counts[tid] = int(counts.get(tid, 0) or 0) + 1


def _auto_engage_step(unit, contacts, max_range, sc, dt, cooldown_s, events,
                      target_categories=None, priority_target=None):
    """自动交战：按 ROE/WCS/武器包线选目标并开火（供 patrol/auto_engage/follow 共用）。

    目标顺序：显式优先目标 > 正在攻击我方的单位 > 明确敌对 > 不明，再按距离。
    批次进行中优先保持当前目标；找不到“目标 + 可用武器”的组合时不跨域兜底。
    """
    if sc.get("cooldown_s", 0.0) > 0.0:
        sc["cooldown_s"] = max(0.0, sc["cooldown_s"] - dt)
        return

    def usable(c):
        if c is None or c.get("dead") or c.get("is_base"):
            return False
        if c.get("detected", True) is False:
            return False
        if target_categories and c.get("category") not in target_categories:
            return False
        if not auto_attack_allowed(unit, c.get("id"), c):
            return False
        if not engagement.engage_allowed(unit, c):
            return False
        return _dist(unit["pos"], c["pos"]) <= max_range

    # 一个目标累计打满一批（4 发）后，优先切换到下一个目标。
    # 在批次进行中锁定当前目标，避免因为另一个目标更近而半途转移。
    best = None
    best_d = 1e18
    chosen = None
    batch_id = sc.get("auto_batch_target")
    if batch_id:
        for c in contacts:
            if c.get("id") != batch_id or not usable(c):
                continue
            d = _dist(unit["pos"], c["pos"])
            chosen = engagement.choose_weapon(unit, c, d)
            if chosen is not None:
                best, best_d = c, d
            break
        if best is None:
            sc.pop("auto_batch_target", None)

    if best is None:
        candidates = [c for c in contacts if usable(c)]
        candidates.sort(key=lambda c: (
            engagement.target_priority_rank(c, priority_target),
            _dist(unit["pos"], c["pos"]),
        ))
        for c in candidates:
            d = _dist(unit["pos"], c["pos"])
            chosen = engagement.choose_weapon(unit, c, d)
            if chosen is not None:
                best, best_d = c, d
                break
    if best is None or chosen is None:
        sc.pop("auto_batch_target", None)
        return

    sc["auto_batch_target"] = best.get("id")
    unit["target"] = best.get("id")
    dx = geo.wrap_pos_dx(best["pos"][0] - unit["pos"][0])
    dy = best["pos"][1] - unit["pos"][1]
    unit["heading_deg"] = math.degrees(math.atan2(dx, dy)) % 360.0
    events.append({"type": "fire", "unit": unit.get("uid") or unit.get("id"),
                   "weapon": chosen[0], "target": best.get("id"),
                   "range_m": best_d, "auto": True})
    record_auto_attack(unit, best.get("id"))
    if not auto_attack_allowed(unit, best.get("id"), best):
        sc.pop("auto_batch_target", None)
    sc["cooldown_s"] = float(cooldown_s)


def tick(unit, dt, contacts=()):
    """执行当前指令，返回事件列表。"""
    events = []
    sc = unit.get("script")
    if not sc:
        return events
    orders = sc.get("orders", [])
    idx = sc.get("index", 0)
    if idx >= len(orders):
        events.append({"type": "script_done"})
        unit["state"] = "idle"
        return events

    order = orders[idx]
    mode = order.get("mode", "hold")

    if mode == "hold":
        unit["state"] = "idle"
        return events

    if mode == "cruise":
        unit["state"] = "cruise"
        wps = order.get("waypoints") or []
        if not wps:
            _advance(unit)
            return events
        wi = sc.get("wp_index", 0)
        if wi >= len(wps):
            wi = 0
        remain = _move_to(unit, wps[wi], _mode_speed(unit, order), dt)
        if remain <= ARRIVE_M:
            wi += 1
            if wi >= len(wps):
                if order.get("loop", True):
                    wi = 0
                else:
                    events.append({"type": "order_complete", "mode": mode})
                    _advance(unit)
                    return events
            sc["wp_index"] = wi
        if order.get("auto_engage"):
            _auto_engage_step(unit, contacts,
                              float(order.get("max_range_m", 100000.0)),
                              sc, dt, float(order.get("cooldown_s", 5.0)),
                              events,
                              target_categories=order.get("target_categories"),
                              priority_target=(order.get("priority_target")
                                               or order.get("target")))
        return events

    if mode in ("orbit", "patrol"):
        unit["state"] = "orbit"
        cx, cy = order["center"]
        radius = float(order.get("radius_m", 30000.0))
        direction = float(order.get("direction", 1.0))
        speed = _mode_speed(unit, order)
        pos = unit["pos"]
        dx = geo.wrap_pos_dx(pos[0] - cx)
        dy = pos[1] - cy
        ang = math.atan2(dy, dx)
        r_now = math.hypot(dx, dy)
        if abs(r_now - radius) > 500.0:
            # 先收到圆周上
            _move_to(unit, [cx + radius * math.cos(ang), cy + radius * math.sin(ang)], speed, dt)
            return events
        ang2 = ang + direction * speed * dt / radius
        unit["pos"] = [cx + radius * math.cos(ang2), cy + radius * math.sin(ang2)]
        unit["heading_deg"] = (math.degrees(ang2) + direction * 90.0) % 360.0
        acc = sc.get("orbit_angle", 0.0) + abs(ang2 - ang)
        sc["orbit_angle"] = acc
        turns = order.get("turns")
        if turns and acc >= float(turns) * 2.0 * math.pi:
            events.append({"type": "order_complete", "mode": mode})
            _advance(unit)
            return events
        if mode == "patrol":
            _auto_engage_step(unit, contacts,
                              float(order.get("max_range_m", 100000.0)),
                              sc, dt, float(order.get("cooldown_s", 5.0)),
                              events,
                              target_categories=order.get("target_categories"),
                              priority_target=(order.get("priority_target")
                                               or order.get("target")))
        return events

    if mode == "follow":
        unit["state"] = "follow"
        leader_id = order.get("leader")
        leader = next((c for c in contacts if c.get("id") == leader_id), None)
        if leader is None:
            events.append({"type": "order_complete", "mode": mode})
            _advance(unit)
            return events
        standoff = float(order.get("standoff_m", 3000.0))
        d = _dist(unit["pos"], leader["pos"])
        if d > standoff:
            _move_to(unit, leader["pos"], _mode_speed(unit, order), dt)
        elif d < standoff * 0.5 and d > 1e-6:
            ux = geo.wrap_pos_dx(unit["pos"][0] - leader["pos"][0])
            uy = unit["pos"][1] - leader["pos"][1]
            step = min(_mode_speed(unit, order) * dt, standoff * 0.5 - d)
            unit["pos"] = [unit["pos"][0] + ux / d * step,
                           unit["pos"][1] + uy / d * step]
        _auto_engage_step(unit, contacts,
                          float(order.get("max_range_m", 100000.0)),
                          sc, dt, float(order.get("cooldown_s", 5.0)),
                          events,
                          target_categories=order.get("target_categories"),
                          priority_target=(order.get("priority_target")
                                           or order.get("target")))
        return events

    if mode == "auto_engage":
        unit["state"] = "auto_engage"
        _auto_engage_step(unit, contacts,
                          float(order.get("max_range_m", 100000.0)),
                          sc, dt,
                          cooldown_s=float(order.get("cooldown_s", 5.0)),
                          events=events,
                          target_categories=order.get("target_categories"),
                          priority_target=(order.get("priority_target")
                                           or order.get("target")))
        return events

    if mode == "attack":
        unit["state"] = "engage"
        tid = order.get("target")
        auto_limit = bool(order.get("auto_limit", False))
        target = None
        for c in contacts:
            if c.get("id") == tid and not c.get("dead"):
                target = c
                break
        if target is None:
            events.append({"type": "order_complete", "mode": mode})
            _advance(unit)
            return events
        if auto_limit and not auto_attack_allowed(unit, tid, target):
            events.append({"type": "order_complete", "mode": mode})
            _advance(unit)
            return events
        wid = order.get("weapon")
        wdata = _load_weapons().get(wid)
        if not wdata:
            _advance(unit)
            return events
        have = 0
        for w in unit.get("weapons", []):
            if w.get("weapon") == wid:
                have += int(w.get("count", 0))
        if have <= 0:
            events.append({"type": "order_complete", "mode": mode})
            _advance(unit)
            return events
        wrange = float(wdata.get("range_max_m", 0.0))
        d = _dist(unit["pos"], target["pos"])
        ground_unit = unit.get("category") not in (AIR_CATS | SHIP_CATS)
        if d > wrange:
            if not ground_unit:
                _move_to(unit, target["pos"], _mode_speed(unit, order), dt)
                return events
            # 地面单位不自动开车追击：超出射程时取消该攻击指令，
            # 由玩家用航线/机动进入射程后再重新分配攻击。
            unit["speed_mps"] = 0.0
            events.append({
                "type": "attack_out_of_range",
                "unit": unit.get("uid") or unit.get("id"),
                "mode": mode, "weapon": wid, "target": tid,
                "range_m": d, "weapon_range_m": wrange,
            })
            events.append({"type": "order_complete", "mode": mode})
            _advance(unit)
            unit["state"] = "idle"
            return events
        if ground_unit:
            unit["speed_mps"] = 0.0
        dx = geo.wrap_pos_dx(target["pos"][0] - unit["pos"][0])
        dy = target["pos"][1] - unit["pos"][1]
        unit["heading_deg"] = math.degrees(math.atan2(dx, dy)) % 360.0
        cooldown = float(sc.get("cooldown_s", 0.0))
        if cooldown > 0.0:
            sc["cooldown_s"] = max(0.0, cooldown - dt)
            return events
        count = int(order.get("count", 1))
        if auto_limit:
            used = int(auto_attack_counts(unit).get(str(tid), 0) or 0)
            count = min(count, max(0, auto_attack_limit(unit, target) - used))
            if count <= 0:
                events.append({"type": "order_complete", "mode": mode})
                _advance(unit)
                return events
            order["count"] = count
        if count <= 0:
            _advance(unit)
            return events
        event = {"type": "fire", "unit": unit.get("uid") or unit.get("id"),
                 "weapon": wid, "target": tid, "range_m": d}
        if auto_limit:
            event["auto"] = True
        events.append(event)
        if auto_limit:
            record_auto_attack(unit, tid)
        order["count"] = count - 1
        sc["cooldown_s"] = float(order.get("cooldown_s", 5.0))
        if count - 1 <= 0:
            events.append({"type": "order_complete", "mode": mode})
            _advance(unit)
        return events

    if mode == "rtb":
        unit["state"] = "rtb"
        home = order.get("home") or unit.get("home")
        if not home:
            _advance(unit)
            return events
        remain = _move_to(unit, home, _mode_speed(unit, order), dt)
        if remain <= ARRIVE_M:
            events.append({"type": "order_complete", "mode": mode})
            _advance(unit)
        return events

    # 未知模式
    _advance(unit)
    return events


def main():
    unit = {
        "id": "j16", "type_hint": "fighter",
        "pos": [0.0, 0.0], "speed_mps": 250.0, "heading_deg": 0.0, "alt_m": 8000.0,
        "state": "idle",
        "weapons": [{"weapon": "pl_15", "count": 4}],
        "script": {"orders": [
            {"mode": "cruise", "waypoints": [[0, 30000], [30000, 30000]], "loop": False},
            {"mode": "orbit", "center": [30000, 30000], "radius_m": 15000, "direction": 1, "turns": 0.25},
            {"mode": "auto_engage", "max_range_m": 150000},
        ], "index": 0},
    }
    contacts = [{"id": "bandit", "pos": [50000.0, 30000.0], "hostile": True}]

    for i in range(60):
        ev = tick(unit, 100.0, contacts)
        for e in ev:
            print(f"t={i*100:5.0f}s  {e}")
    print("最终:", unit["state"], [round(v) for v in unit["pos"]])


if __name__ == "__main__":
    main()
