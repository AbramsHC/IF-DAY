# 俄罗斯基础数据包（RU）

**状态：已接入游戏，当前为 CN/US/RU 三国同场（2026-12-29 源码）。**

- 整理日期：2026-12-29
- 数据范围：陆、空天、海军、战略火箭军、空降兵，以及主要基地
- 数据文件：`data/russia/`
- 接入方式：`sim/catalog.py` 把 `data/` 顶层数据与 `data/russia/` 合并
- 来源清单：[sources_ru.md](sources_ru.md)
- 团/旅/师级编制：[docs/俄罗斯编制.md](../../docs/俄罗斯编制.md)
- 独立校验：`tools/validate_ru_data.py`
- 数据清单：[manifest_ru.json](manifest_ru.json)

## 接入方式

主游戏和 `tools/validate.py` 都通过 `sim/catalog.py` 装配数据：顶层 CN/US
数据保持原样，俄罗斯文件仍在 `data/russia/`，不改变原有管理方式。当前：

- 完整编制：653 个单位、212 个基地、653 条编制记录（包括 CN/US 与 RU）。
- 初始部署：`data/scenarios/global.json` 包含 CN/US/RU 共 195 条部署。
- 国家选择：`CN`、`US`、`RU`；玩家阵营可循环切换。
- 不同国家默认互为敌方（三国同场混战），没有联盟机制。
- 快速战斗可以选择 RU 为己方或敌方；联机模式仍是固定的 CN/US 两端，RU
  作为 AI 第三方参与，由房主模拟后通过快照同步。
- `ru_` 开头的 ID 与现有 CN/US 数据没有重复；`tests/test_russia_data.py` 有检查。

## 数量

| 项目 | 数量 |
|---|---:|
| 数据链 | 6 |
| 武器 | 55 |
| 传感器 | 26 |
| 单位模板 | 74 |
| 基地 | 44 |
| 基地—单位编制记录 | 74 |
| 团/旅/师级 OOB 线索 | 24 |

单位模板按军种归属（stationing service）分布：空天军 30、海军 19、陆军 16、
战略火箭军 5、空降兵 3、联合指挥 1。

### 单位类别

- 空天军/航空：苏-57、苏-35S、苏-30SM2、苏-34、米格-31BM/K、苏-27SM3、
  米格-29SMT、苏-33、米格-29K、图-22M3、图-95MS、图-160、伊尔-76MD-90A、
  安-124、伊尔-78M、A-50U、伊尔-22PP、雅克-130、米-8AMTSh、卡-52、米-28NM。
- 陆军：T-90M、T-80BVM、T-72B3M、BMP-3、BMP-2M、BTR-82A、2S19M2、2S35、
  龙卷风-S、TOS-1A、伊斯坎德尔-M/K、S-400、S-300V4、S-350、山毛榉-M3、
  道尔-M2、铠甲-S1、克拉苏哈-4 和指挥所模板。
- 空降兵：BMD-4M、BTR-MDM、2S9 Nona-S。
- 海军：库兹涅佐夫号、彼得大帝号、乌斯季诺夫元帅号、乌沙科夫海军上将号、
  戈尔什科夫海军上将号、格里戈罗维奇海军上将号、守卫号、卡拉库尔特级、
  暴徒-M级、北风之神-A级、亚森-M级、基洛级、奥斯卡-II级、德尔塔-IV级、
  伊万·格伦号。
- 战略火箭军：亚尔斯、白杨-M、先锋、萨尔马特。
- 指挥：一个联合指挥所模板。

### 基地

44 个基地包括 22 个机场、10 个海军基地、6 个陆军基地、5 个战略导弹基地和
1 个指挥中枢。覆盖俄罗斯欧洲部分、北极、远东、加里宁格勒、克里米亚、叙利亚、
中亚和高加索。

所有 44 个基地现在都有至少一个代表单位。此前空着的 10 个节点（哈巴罗夫斯克、
索科尔/多林斯克、克雷姆斯克、奥列尼亚、乌克兰卡、科泽利斯克、北德文斯克、
塔尔图斯、捷姆普、季克西）已补基地分遣模板；其中北极前沿、船厂/海试和叙利亚
驻泊点仍明确标为不确定部署。

### 团/旅/师级 OOB

`oob_ru.json` 记录 24 条公开编制线索，覆盖：

- 陆军：近卫第18摩步师、近卫第9炮兵旅、第26导弹旅、第152导弹旅、
  近卫第25独立摩步旅。
- 空降兵：近卫第76空降突击师。
- 空天军：第23歼击航空团、第200/444/121/184/79/182轰炸航空团、
  第279/100舰载歼击航空团、第8特种航空师、第929国家试飞中心。
- 海军：第43导弹舰艇师、第31潜艇师。
- 战略火箭军：第28/60/62/13/14火箭师。
- 这些是 roster 线索，不直接改变战斗单位的武器/传感器；后续接入
  `roster.json` 时再使用。

## 文件

| 文件 | 内容 |
|---|---|
| `datalinks_ru.json` | 陆军、空天军、海军、直升机、卫星和战略指挥数据链 |
| `weapons_ru.json` | 空空、地空、反舰、巡航/弹道、火炮、反坦克、炸弹、舰炮和鱼雷 |
| `sensors_ru.json` | 机载/舰载/地面雷达、光电、电子战与声呐 |
| `units_ru.json` | 74 个单位模板 |
| `bases_ru.json` | 44 个基地 |
| `stationing_ru.json` | 74 条基地—单位编制记录 |
| `oob_ru.json` | 24 条团/旅/师级公开编制线索 |
| `manifest_ru.json` | 机器可读的清单与数量 |
| `sources_ru.md` | 公开来源、方法、可靠性说明 |

## 字段约定

本数据包沿用现有顶层数据的字段约定：

- 传感器：`id/name/kind/roles/reference_range_m/scan_period_s/track_capacity/confidence/source`
- 武器：`id/name/kind/guidance/range_min_m/range_max_m/speed_mps/warhead_kg/pk/confidence/source`
- 单位：`id/name/category/dimensions_m/performance/sensors/weapons/datalink/...`
- 基地：`id/name/category/nation/lat/lon/datalink/sensors/weapons/capacity/confidence/source`
- 编制：`unit/base/service/count/confidence/source/notes`
- OOB：`formation/name/echelon/service/base/subordinate_units/equipment_templates`

单位暂未填写 `roster_path`，因为 `roster.json` 还没有俄罗斯栏目；OOB 文件已记录
预备的团/旅/师级名称。传感器/武器/单位/OOB 引用由 `tools/validate_ru_data.py`
和主 `tools/validate.py` 校验。

## 生成与校验

```powershell
python tools\build_ru_data.py
python tools\validate_ru_data.py
python tools\validate.py
python -m unittest tests.test_russia_data -v
```

`build_ru_data.py` 重新生成 `data/russia/`；`build_global_forces.py` 会把 RU 编制
追加到全球初始部署。

## 仍待完善

1. 把 `oob_ru.json` 接入 `roster.json`，让编制表/单位树显示团营层级。
2. CN/US/RU 的基地 `service` 与单位兼容性仍以松耦合方式使用；混合驻军
   （例如普斯科夫空天军/空降兵）可以进一步细分。
3. 联机目前固定房主 CN、客机 US；RU 作为 AI 第三方参与，尚不能在联机中选 RU。
4. 真实战备、损失、产能和当前部署变化仍未建模；所有数值仍是公开量级估计。

## 重要限制

- 这是公开资料量级估计，不是实时情报，也不是完整的逐团逐营实时战斗序列。
- 装备数量、可用率、损失、改装和部署状态会随乌克兰战争及军改变化；本包不把
  这些动态值写成确定事实。
- 基地坐标为公开资料/公开地图近似值；部分基地（叙利亚、克里米亚、北极前沿）
  的政治/军事状态存在不确定性，已在 `notes` 中标注。
- 核弹头只作为投射平台/弹种字段保留，游戏目前没有核效应模型。
- 传感器/武器性能是量级占位，特别是 RCS、声呐、雷达探测距离、导弹导引头
  抗干扰能力，受保密和战场条件影响很大。
