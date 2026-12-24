# CMO 类仿真 · 数据模型

## 设计原则

CMO 的"难"几乎都在数据上：数据准了，剩下的都是公式。
所以这个数据模型按**"仿真需要什么"**倒推，而不是按"图鉴好看"来设计。

三条原则：

1. **只读进公式的量** —— 不在数据里放"战斗力 100"这种一拍脑袋的评分
2. **单位统一 SI** —— 米 / 秒 / 千克 / 平方米；界面层再换算成节、公里
3. **每个数带出处** —— `confidence` 三档：`reported`（公开报道/手册）、`estimate`
   （由公开量推算）、`placeholder`（暂填，待核）

## 单位约定

| 量 | 单位 |
|---|---|
| 长度 / 距离 / 高度 | m |
| 速度 | m/s |
| 时间 | s |
| 质量 / 战斗部 | kg |
| 角度 | degree（方位真北、俯仰）|
| 雷达反射面积 RCS | m² |
| 声学 | dB re 1 µPa @ 1 m |
| 坐标 | WGS84 纬度/经度 |

## 实体

### 1. sensor（传感器）

```json
{
  "id": "an_spy_1d",
  "name": "AN/SPY-1D",
  "kind": "radar",                 // radar | sonar | esm | irst | visual
  "roles": ["air_search", "fire_control"],
  "band": "S",
  "reference_rcs_m2": 5.0,          // 参考目标的 RCS
  "reference_range_m": 320000.0,    // 对参考目标的最大探测距离
  "scan_period_s": 2.0,             // 扫描/刷新周期
  "track_capacity": 200,
  "min_range_m": 1000.0,
  "confidence": "estimate",
  "source": "公开资料估计"
}
```

**公式**（探测距离）：

```
R_det = R_ref * (σ / σ_ref)^(1/4) * f_alt
```

`f_alt` 处理雷达地平线：`R_horizon = 4.12 * (√h_radar + √h_target)` km，
取 `min(R_det, R_horizon)`。

### 2. weapon（武器）

```json
{
  "id": "sm_2mr",
  "name": "RIM-66M SM-2MR Block IIIB",
  "kind": "sam",                    // sam | aam | asm | torpedo | gun | ciws
  "guidance": ["command_midcourse", "sarh_terminal"],
  "range_min_m": 5000.0,
  "range_max_m": 167000.0,
  "speed_mps": 1000.0,              // 均匀速度近似；后续可换成剖面
  "warhead_kg": 62.0,
  "warhead": "blast_frag",
  "pk": 0.75,
  "target_alt_max_m": 24000.0,      // 可选：SAM 交战高度上限
  "target_alt_min_m": null,         // 可选：目标高度下限
  "target_speed_max_mps": null,     // 可选：目标速度上限
  "launch_alt_min_m": null,         // 可选：发射平台高度下限
  "launch_alt_max_m": null,         // 可选：发射平台高度上限
  "confidence": "reported",
  "source": "公开报道"
}
```

- `target_alt_max_m` 已为 25 型 SAM 填入游戏化估计值；其余可选字段缺失时不做限制。
- SAM 自动开火使用 `range_min_m` / `range_max_m`、雷达探测与高度上限；DP 伤害用
  `warhead_kg × pk`，基地子目标另有 `max_dp` / `dp`。

**公式**（命中）：

```
飞行时间 t = R / v
命中概率 P_hit = pk * min(1, 1 / (1 + (R/R_max)^2))
```

（后续替换为真实 Pk 曲线、拦截概率、干扰对抗。）

### 3. platform（平台）

```json
{
  "id": "ddg_51_f2a",
  "name": "Arleigh Burke Flight IIA",
  "category": "surface",            // surface | air | sub | ground
  "class": "Arleigh Burke-class",
  "nation": "US",
  "entered_service": 2000,
  "dimensions_m": {"length": 155.3, "beam": 20.1, "draft": 9.4},
  "displacement_kg": 9200000,
  "speed_mps": {"max": 15.4, "cruise": 10.3},
  "range_m": 8150000,
  "signatures": {"rcs_m2": 12000.0, "acoustic_db": null, "ir": null},
  "sensors": [{"sensor": "an_spy_1d", "count": 1}],
  "weapons": [{"weapon": "sm_2mr", "count": 32, "launcher": "mk41_vls"}],
  "confidence": "reported",
  "source": "公开报道"
}
```

## 目录

```
data/
  sensors.json    传感器库（可被平台引用）
  weapons.json    武器库
  platforms.json  平台库
  sources.md      来源清单
tools/
  validate.py     校验：id 唯一、引用有效、字段齐全、数值合理
```

## 待补的模型

- 声呐：被动探测距离 vs 声源级；主动回声
- 电子战：干扰功率、诱饵、ECM 的对抗概率
- 毁伤：子系统损伤（动力/武备/传感器），而不是单一"血量"
- 导弹飞行剖面：巡航高度、末端俯冲、掠海高度


### 空中目标的命中与毁伤（2026-12-15）

真实飞机损伤特性开启时，空中目标额外使用隐身未命中概率：

```
miss_stealth = clamp(0.08 + 0.10 * log10(10 / RCS_m2), 0.05, 0.75)
P_hit        = pk * (1 - miss_stealth)
```

- RCS 越低（隐身越好），`miss_stealth` 越高。
- 小型战斗机（`category=fighter`）命中即损毁 100%。
- 其他空中目标命中后按 `clamp(warhead_kg / 60, 0.15, 1.0)` 累计损伤。
- 该模型只作用于空中单位；水面、潜艇、地面目标和基地仍按原占位公式。
- 当前没有区分雷达/红外制导和电子战；属于演示级模型。

### 弹丸高度与来袭导弹拦截（2026-12-16）

- 弹丸 `projectiles[]` 增加 `alt_m`、`is_projectile`；`alt_m` 按弹种取简化剖面
  （`PROJECTILE_ALT_M`），用于雷达地平线和 SAM 高度上限。
- 拦截弹是额外生成的 `projectiles[]` 条目：
  - `intercept = True`；
  - `target_uid` 指被拦截的来袭弹 id；
  - `intercept_pk` 为拦截成功率。
- 拦截弹抵达目标后按 `intercept_pk` 掷骰；成功移除来袭弹，失败只移除拦截弹。
- CIWS 的 `count` 视为挂载数，拦截时维护 `ciws_bursts`（每挂载 5 个 burst），
  不再把挂载数当单发弹药；SAM 仍消耗 `count` 导弹数。
- `stats.intercepts = {launched, success, failure}`；飞行中的拦截弹随存档保存。
- 仍不做 CIWS 弹幕密度、多目标通道、诱饵/干扰、多弹头与末端机动。

### 基地下属火力（2026-12-16）

- `sim/base.py::base_firepower_units()` 从 `stationing` 取每个基地的
  `sam` / `coastal_battery` / `ground_vehicle` 编制单位，只保留带武器的单位。
- `base_firepower_weapons()` 按武器型号汇总这些单位的模板武器数量，写入
  `base["weapons"]`；`base["firepower_oob"]=True` 表示已按编制配置。
- 飞机的 AAM/ASM、舰艇/潜艇武器不计入基地武器；编制记录的 `count` 不作为
  武器倍数。旧存档缺标记时按 OOB 迁移补算。
