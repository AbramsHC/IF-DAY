# 俄罗斯数据包公开来源

- 查阅日期：2026-12-29
- 适用数据包：`data/russia/`
- 数据性质：公开资料量级估计；不是实时情报，也不是逐团逐营的完整战斗序列。
- 接入状态：已由 `sim/catalog.py` 装配进 CN/US/RU 三国同场（2026-12-29 源码）。

## 主要来源

| 类型 | 来源 | 本包用途 |
|---|---|---|
| 年度平衡 | [IISS, The Military Balance](https://www.iiss.org/publications/the-military-balance/) | 俄军规模、装备存量和军种结构的交叉参考；本包没有复制其表格，只取公开量级 |
| 导弹专题 | [CSIS Missile Threat — Russia](https://missilethreat.csis.org/country/russia/) | 俄导弹/核力量的公开技术量级和型号名称 |
| 官方 | [Russian Ministry of Defence](https://eng.mil.ru/en/) | 军种结构、番号与公开装备信息 |
| 航空编制 | [Scramble — Russian Aerospace Forces ORBAT](https://scramble.nl/planning/orbats/russian-federation/russian-federation-aerospace-forces) | 航空兵基地与部队线索 |
| 开源汇编 | [Wikipedia — Russian Armed Forces](https://en.wikipedia.org/wiki/Russian_Armed_Forces) | 军种/军区和总体结构 |
| 开源汇编 | [Wikipedia — List of equipment of the Russian Ground Forces](https://en.wikipedia.org/wiki/List_of_equipment_of_the_Russian_Ground_Forces) | 陆军车辆、火炮、防空装备与数量量级 |
| 开源汇编 | [Wikipedia — List of active Russian military aircraft](https://en.wikipedia.org/wiki/List_of_active_Russian_military_aircraft) | 作战飞机、运输机、直升机和特种机 |
| 开源汇编 | [Wikipedia — List of active Russian Navy ships](https://en.wikipedia.org/wiki/List_of_active_Russian_Navy_ships) | 舰艇/潜艇类别和主要平台 |
| 开源汇编 | [Wikipedia — Strategic Rocket Forces](https://en.wikipedia.org/wiki/Strategic_Rocket_Forces) | 战略火箭军基地、导弹师和导弹型号 |
| 开源汇编 | [Wikipedia — Russian Airborne Forces](https://en.wikipedia.org/wiki/Russian_Airborne_Forces) | 空降兵编制与装备 |
| 开源汇编 | [Wikipedia — Russian Aerospace Forces](https://en.wikipedia.org/wiki/Russian_Aerospace_Forces) | 空天军分支和航空兵 |
| 开源汇编 | [Wikipedia — Russian Navy](https://en.wikipedia.org/wiki/Russian_Navy) | 舰队结构和舰艇类别 |
| 开源汇编 | [Wikipedia — Russian Ground Forces](https://en.wikipedia.org/wiki/Russian_Ground_Forces) | 陆军兵种与组织结构 |
| 基地 | [Wikipedia — List of Russian military bases](https://en.wikipedia.org/wiki/List_of_Russian_military_bases) | 俄罗斯境内/控制区基地、驻军线索 |
| 基地 | [Wikipedia — List of Russian military bases abroad](https://en.wikipedia.org/wiki/List_of_Russian_military_bases_abroad) | 叙利亚、中亚、高加索等海外基地 |
| 机场 | [Wikipedia — List of military airbases in Russia](https://en.wikipedia.org/wiki/List_of_military_airbases_in_Russia) | 机场名称与坐标（近似值） |
| 背景 | [GlobalSecurity — Russia](https://www.globalsecurity.org/military/world/russia/index.html) | 装备/基地背景交叉检查 |

IISS 和 CSIS 是较权威的二次来源，但完整数据库/报告需要订阅或只可读摘要。
维基百科是聚合入口，本包只把它作为“公开量级/名称线索”的来源之一，并用
IISS、CSIS、俄国防部和 Scramble 的公开信息做交叉核对。所有数值都仍标为
`estimate`（少数明确未知的为 `placeholder`），没有把维基表格逐行照搬为确定值。

## 数据形成方法

1. 先按军种建立结构：空天军、陆军、海军、战略火箭军、空降兵、联合指挥。
2. 再做“平台模板”而不是逐团逐营的完整 OOB：例如一个“苏-35S”模板可代表
   多个团的同型装备，基地层再通过 `stationing_ru.json` 记录代表性数量。
3. 武器/传感器只保留与现有游戏模型兼容的字段：射程、速度、战斗部、导引方式、
   探测距离、跟踪数量、扫描周期等；不复制公开资料中的政治性评价。
4. 基地坐标来自公开机场/基地列表和公开地图的近似点；基地的 `service` 是
   主军种标签，混合驻军（例如普斯科夫的空天军与空降兵）在装备和 `stationing`
   中分别表达。
5. 无法确认的基地/单位不写死：例如奥列尼亚、乌克兰卡、捷姆普、季克西、
   北德文斯克、塔尔图斯等仅保留设施节点，下一轮再补基地分遣队。

## 已知不确定性

- **数量**：IISS 2025 之后的装备数量、战损、产能和改装进度变化很快；本包
  只取公开量级的代表性数值，尤其陆军车辆和炮弹/导弹库存不适合当作现役实数。
- **海军**：库兹涅佐夫号、彼得大帝号等大修/改装状态，以及部分舰艇的
  现役/在建/封存状态，公开报道存在冲突；本包按“平台类型”保留模板。
- **战略力量**：萨尔马特、先锋、亚尔斯、白杨-M、布拉瓦、青斑等的部署数量、
  弹头配置和战备状态是估计值；核弹头/分导数量未展开建模。
- **基地**：叙利亚（赫梅米姆、塔尔图斯）、克里米亚、北极前沿的俄军存在
  随政治和军事形势变化；本包不把当前事实写成永久归属。
- **传感器/武器性能**：雷达探测距离、RCS、声呐、导引头抗干扰、导弹射程
  通常依目标 RCS、高度、电子战环境和发射条件而变；本包是单一数值的
  量级估计，不能当作武器性能手册。
- **防空编制**：S-400/S-300V4/Buk-M3 的导弹车、雷达车和发射车在真实营/连
  中的比例与数量另有细节；本包的“一个 SAM 单位”是体系模板。

## 后续核查顺序

1. 先补 10 个未配置固定单位的基地，并确认哪些是前沿/厂修/分散节点。
2. 用 IISS Military Balance 2026 或后续公开版核对陆军/海军/战略力量数量级。
3. 补俄罗斯空天军各航空兵团的真实基地和团级数量；目前一些模板的
   `roster_path` 尚未建立。
4. 再决定哪些字段应升级为 `reported`，以及是否需要增加“战备率/损失/产能”
   等动态字段（当前游戏模型没有这些字段）。
