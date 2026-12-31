# 单位参数模型（图标 + 参数）

原则：**不做模型，只有图标 + 参数**。每个单位 = 一个图标 + 一组数值，
数值决定它在仿真里的行为（速度、探测、射程、毁伤），图标只负责认得出是什么。

## 图标

不画美术：用 **APP-6A 风格符号**（矩形框 + 兵种符号），程序生成。

```
矩形框 + 域符号 + 兵种徽记 + 文字标签 + 阵营颜色
  域：地面(—)、空中(∧)、水面(⌒)、水下(⌓)
  兵种：装甲、步兵、炮兵、防空、雷达、航空、导弹…
  颜色：红/蓝（敌我）或国别配色
```

每个单位在数据里只需要一个 `icon` 字段（类别枚举），图标由渲染层按
`domain + function` 绘制。想换成剪影也只需要替换一个图标表。

## 城市设施防护属性

防护值只用于城市内设施/重点区域（`kind=facility/key_area`），
不用于军事基地、基地下属设施、城市/区域容器或地面战斗单位。
深圳城市数据在生成时写入该字段：

```json
"protection": [0, 0, 0],
"protection_type": "ground"
```

格式为 `[本体设计防护%, 外部附加防护%, 冲击波防护%]`。设计防护按单位类型默认，
外部附加防护默认 0、后续手动加固；冲击波防护地面 0、地下 100。
`protection_type` 是 `ground`（地上）/ `underground`（地下）标签，装备或设备转移时用
`set_protection_type()` 切换。
详见 [城市设施防护.md](城市设施防护.md) 和
[城市设施防护类型表.md](城市设施防护类型表.md)。当前只加属性，尚未接入伤害公式。

## 各类参数（按 roster 里的「主战装备」分类）

### 战斗机 / 轰炸机 / 运输机 / 预警机 / 加油机 / 教练机 / 无人机 / 直升机

```json
{
  "id": "j20",
  "name": "歼-20",
  "category": "fighter",          // fighter | bomber | transport | aew | tanker | trainer | uav | helicopter | ew
  "branch": "PLA Air Force",
  "dimensions_m": {"length": 20.4, "wingspan": 13.0, "height": 4.45},
  "mass_kg": {"empty": 17000, "max_takeoff": 37000},
  "performance": {
    "max_speed_mach": 2.0, "cruise_speed_mach": 0.9,
    "ceiling_m": 18000, "combat_radius_m": 1100000, "ferry_range_m": 5500000,
    "climb_rate_mps": 250
  },
  "signatures": {"rcs_m2": 0.01, "ir": null},
  "sensors": [{"sensor": "j20_aesa", "count": 1}, {"sensor": "j20_eots", "count": 1}],
  "weapons": [{"weapon": "pl_15", "count": 4}, {"weapon": "pl_10", "count": 2}],
  "crew": 1,
  "confidence": "estimate",
  "source": "公开资料估计"
}
```

### 地空导弹 / 雷达 / 电子对抗

```json
{
  "id": "hq_9b",
  "name": "红旗-9B",
  "category": "sam",
  "subroles": ["long_range_sam"],
  "dimensions_m": {"length": 9.0, "width": 2.5, "height": 4.0},
  "performance": {"max_speed_kmh": 60, "deploy_time_s": 300},
  "sensors": [{"sensor": "hq_9_radar", "count": 1}],
  "weapons": [{"weapon": "hq_9_missile", "count": 8}],
  "confidence": "estimate",
  "source": "公开资料估计"
}
```

### 主战坦克 / 步战车 / 装甲输送车 / 火炮 / 火箭炮

```json
{
  "id": "ztz_99a",
  "name": "99A式主战坦克",
  "category": "tank",             // tank | ifv | apc | spg | towed_artillery | mlrs | atgm | air_defense
  "dimensions_m": {"length": 7.6, "width": 3.5, "height": 2.37},
  "mass_kg": 55000,
  "performance": {"max_speed_kmh": 70, "range_km": 600},
  "armor": {"front_mm": 700, "side_mm": 100},   // RHA 等效，估算
  "weapons": [{"weapon": "zpt_98a_125", "count": 1}],
  "crew": 3,
  "confidence": "estimate",
  "source": "公开资料估计"
}
```

### 水面舰艇（航母 / 驱逐舰 / 护卫舰 / 两栖舰）

```json
{
  "id": "type_055",
  "name": "055型驱逐舰",
  "category": "destroyer",        // carrier | destroyer | frigate | corvette | amphibious
  "dimensions_m": {"length": 180.0, "beam": 20.0, "draft": 6.6},
  "displacement_kg": 13000000,
  "performance": {"max_speed_mps": 15.4, "range_m": 9300000, "crew": 300},
  "signatures": {"rcs_m2": 10000, "acoustic_db": 180},
  "sensors": [{"sensor": "type_346b", "count": 1}],
  "weapons": [{"weapon": "hhq_9b", "count": 48, "launcher": "vls"}],
  "aircraft": ["z_20f"],
  "confidence": "estimate",
  "source": "公开资料估计"
}
```

### 潜艇

```json
{
  "id": "type_093b",
  "name": "093B型攻击核潜艇",
  "category": "submarine",
  "dimensions_m": {"length": 110.0, "beam": 11.0, "draft": 8.0},
  "displacement_kg": 7000000,
  "performance": {"max_speed_kt": 30, "submerged_speed_kt": 30, "immersion_m": 400, "endurance_days": 90},
  "signatures": {"acoustic_db": 110},
  "sensors": [{"sensor": "sonar_hull", "count": 1}, {"sensor": "sonar_towed", "count": 1}],
  "weapons": [{"weapon": "yu_10", "count": 12}],
  "confidence": "estimate",
  "source": "公开资料估计"
}
```

### 弹道导弹 / 巡航导弹

```json
{
  "id": "df_17",
  "name": "东风-17",
  "category": "ballistic_missile", // srbm | mrbm | irbm | icbm | cruise_missile
  "range_min_m": 800000, "range_max_m": 2500000,
  "speed_mps": 3000,
  "warhead_kg": 1200,
  "guidance": ["ins", "beidou", "terminal_maneuver"],
  "cep_m": 30,
  "confidence": "estimate",
  "source": "公开资料估计"
}
```

## 数据粒度

- 型号级（歼-20 → 歼-20A 单独一行）按 roster 的叶子节点建单位
- 子批次（早期批次/后续批次）可共用参数，只记差异（发动机/武器）
- `confidence` 三档沿用：`reported` / `estimate` / `placeholder`

## 文件

```
data/roster.json            从 docx 导出的大纲（502 节点）
data/units_*.json           单位参数（按军种/类别分文件）
data/weapons.json           武器库（跨单位共享）
data/sensors.json           传感器库
tools/validate.py           校验
```
