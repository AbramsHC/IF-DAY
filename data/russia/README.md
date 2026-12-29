# 俄罗斯基础数据包（RU）

**状态：数据收集/整理阶段，尚未接入游戏。**

- 整理日期：2026-12-29
- 数据范围：陆、空天、海军、战略火箭军、空降兵，以及主要基地
- 数据文件：`data/russia/`
- 来源清单：[sources_ru.md](sources_ru.md)
- 独立校验：`tools/validate_ru_data.py`
- 数据清单：[manifest_ru.json](manifest_ru.json)

## 为什么现在不会自动进入游戏

主游戏只扫描 `data/` 顶层的 `units_*.json`、`bases_*.json`、`sensors*.json`、
`weapons*.json` 和 `stationing.json`。本目录是子目录，因此现有 2.1.14 的
单位/基地数量和默认想定不会被改变。`tests/test_russia_data.py` 也检查了
这一点，以及 `ru_` ID 与现有 CN/US 数据没有冲突。

## 本轮数量

| 项目 | 数量 |
|---|---:|
| 数据链 | 6 |
| 武器 | 55 |
| 传感器 | 26 |
| 单位模板 | 64 |
| 基地 | 44 |
| 基地—单位编制记录 | 64 |

单位模板按军种归属（stationing service）分布：空天军 23、海军 17、陆军 16、
战略火箭军 4、空降兵 3、联合指挥 1。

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
中亚、高加索和叙利亚沿岸。

34 个基地已配置单位模板；以下 10 个在首轮中只作为设施/前沿/厂修节点保留，
暂未指定固定单位模板：

- 哈巴罗夫斯克、索科尔/多林斯克、克雷姆斯克、奥列尼亚、乌克兰卡、科泽利斯克、
  北德文斯克、塔尔图斯、捷姆普、季克西。

原因是这些节点的常驻单位在公开资料中不确定，或属于船厂/北极前沿/分散部署
节点，适合在下一轮用“基地分遣单位”逐步补齐，而不是把不确定的编制写死。

## 文件

| 文件 | 内容 |
|---|---|
| `datalinks_ru.json` | 陆军、空天军、海军、直升机、卫星和战略指挥数据链 |
| `weapons_ru.json` | 空空、地空、反舰、巡航/弹道、火炮、反坦克、炸弹、舰炮和鱼雷 |
| `sensors_ru.json` | 机载/舰载/地面雷达、光电、电子战与声呐 |
| `units_ru.json` | 64 个单位模板 |
| `bases_ru.json` | 44 个基地 |
| `stationing_ru.json` | 64 条基地—单位编制记录 |
| `manifest_ru.json` | 机器可读的清单与数量 |
| `sources_ru.md` | 公开来源、方法、可靠性说明 |

## 字段约定

本数据包沿用现有顶层数据的字段约定：

- 传感器：`id/name/kind/roles/reference_range_m/scan_period_s/track_capacity/confidence/source`
- 武器：`id/name/kind/guidance/range_min_m/range_max_m/speed_mps/warhead_kg/pk/confidence/source`
- 单位：`id/name/category/dimensions_m/performance/sensors/weapons/datalink/...`
- 基地：`id/name/category/nation/lat/lon/datalink/sensors/weapons/capacity/confidence/source`
- 编制：`unit/base/service/count/confidence/source/notes`

单位暂未填写 `roster_path`，因为 `roster.json` 还没有俄罗斯栏目。传感器/武器/
单位的引用都已经由 `tools/validate_ru_data.py` 校验。

## 生成与校验

```powershell
python tools\build_ru_data.py
python tools\validate_ru_data.py
python -m unittest tests.test_russia_data -v
```

## 接入游戏前还需要做

1. 在 `data/datalinks.json` 合并 6 条 RU 数据链，或让加载器读取本地数据链文件。
2. 把 `units_ru.json`、`bases_ru.json` 按顶层命名规则拆分/放置，并调整
   `tools/build_stationing.py`、`tools/validate.py`。
3. 在 `data/roster.json` 增加俄罗斯栏目，或让单位模板支持无 roster_path。
4. 增加 `RU` 国家名、颜色、基地/任务对话国家选项、玩家阵营切换、联机阵营映射；
   当前在线模式固定 CN/US 两方。
5. 处理基地 `service` 与单位兼容性的映射，并补充每个基地的容量/驻军细化。
6. 补基地分遣单位、真实团营级编制、装备数量和当前战备/损失口径。

## 重要限制

- 这是公开资料量级估计，不是实时情报，也不是完整的逐团逐营战斗序列。
- 装备数量、可用率、损失、改装和部署状态会随乌克兰战争及军改变化；本包不把
  这些动态值写成确定事实。
- 基地坐标为公开资料/公开地图近似值；部分基地（叙利亚、克里米亚、北极前沿）
  的政治/军事状态存在不确定性，已在 `notes` 中标注。
- 核弹头只作为投射平台/弹种字段保留，游戏目前没有核效应模型。
- 传感器/武器性能是量级占位，特别是 RCS、声呐、雷达探测距离、导弹导引头
  抗干扰能力，受保密和战场条件影响很大。
