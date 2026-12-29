# 来源清单

所有数字都来自公开资料，**并标注了置信度**：

| 档位 | 含义 |
|---|---|
| `reported` | 公开报道 / 手册里直接写出的数 |
| `estimate` | 由公开量推算，或各来源取量级 |
| `placeholder` | 暂填，必须复核 |

## 平台

| 条目 | 主要参考 |
|---|---|
| ddg_51_f2a | [Arleigh Burke-class destroyer](https://en.wikipedia.org/wiki/Arleigh_Burke-class_destroyer) |
| ddg_052d | [Type 052D destroyer](https://en.wikipedia.org/wiki/Type_052D_destroyer) |

## 传感器

| 条目 | 主要参考 |
|---|---|
| an_spy_1d | [AN/SPY-1](https://en.wikipedia.org/wiki/AN/SPY-1) |
| type_346a | [Type 346 radar](https://en.wikipedia.org/wiki/Type_346_radar) |

## 武器

| 条目 | 主要参考 |
|---|---|
| sm_2mr | [RIM-66 Standard](https://en.wikipedia.org/wiki/RIM-66_Standard)，[GlobalSecurity SM-2](https://www.globalsecurity.org/military/library/budget/fy1998/dot-e/navy/98sm2.html) |
| rgm_84_harpoon | [AGM-84 Harpoon](https://en.wikipedia.org/wiki/AGM-84_Harpoon) |
| hhq_9a | [HQ-9](https://en.wikipedia.org/wiki/HQ-9) |
| yj_18 | [YJ-18](https://en.wikipedia.org/wiki/YJ-18) |

## 全球基地与地图

| 条目 | 主要参考 |
|---|---|
| 全球陆海轮廓 | Natural Earth 1:110m land（公有领域） |
| 美军全球基地 | [List of United States military bases](https://en.wikipedia.org/wiki/List_of_United_States_military_bases)、美国国防部 Base Structure Report |
| 中国西部/海外基地 | [PLA Support Base in Djibouti](https://en.wikipedia.org/wiki/People%27s_Liberation_Army_Support_Base_in_Djibouti)、公开基地/机场资料 |

全球扩展基地的坐标、驻军归属和单位数量均为 **estimate**；每个新基地先配置一个
代表性公开估算单位，不代表完整的基地编制，后续可按基地继续补充。

## 俄罗斯数据包（CN/US/RU 三国同场，2026-12-29）

- 完整来源：[data/russia/sources_ru.md](russia/sources_ru.md)
- 军种/装备：[Russian Armed Forces](https://en.wikipedia.org/wiki/Russian_Armed_Forces)、[List of active Russian military aircraft](https://en.wikipedia.org/wiki/List_of_active_Russian_military_aircraft)、[List of active Russian Navy ships](https://en.wikipedia.org/wiki/List_of_active_Russian_Navy_ships)、[List of equipment of the Russian Ground Forces](https://en.wikipedia.org/wiki/List_of_equipment_of_the_Russian_Ground_Forces)、[Strategic Rocket Forces](https://en.wikipedia.org/wiki/Strategic_Rocket_Forces)、[Russian Airborne Forces](https://en.wikipedia.org/wiki/Russian_Airborne_Forces)
- 基地：[List of Russian military bases](https://en.wikipedia.org/wiki/List_of_Russian_military_bases)、[List of Russian military bases abroad](https://en.wikipedia.org/wiki/List_of_Russian_military_bases_abroad)、[List of military airbases in Russia](https://en.wikipedia.org/wiki/List_of_military_airbases_in_Russia)
- 导弹与装备量级：[CSIS Missile Threat — Russia](https://missilethreat.csis.org/country/russia/)、[IISS Military Balance](https://www.iiss.org/publications/the-military-balance/)、[Scramble Russian Aerospace Forces ORBAT](https://scramble.nl/planning/orbats/russian-federation/russian-federation-aerospace-forces)

俄罗斯数据包共 6 条数据链、55 种武器、26 个传感器、74 个单位模板、44 个基地、
74 条编制记录和 24 条团/旅/师级 OOB 线索；均为公开资料量级估计。数据由
`sim/catalog.py` 装配，完整编制为 653 个单位、212 个基地，玩家阵营可切换
CN/US/RU。当前仍在 `data/russia/` 保存；联机模式固定 CN/US，RU 作为 AI 第三方。

## 复核清单

- [ ] 每一条 `estimate` 至少要找到第二个独立来源
- [ ] 射程数字要注明是**对空/对海**、**高空/掠海**、**迎头/尾追**中的哪一种
- [ ] RCS 和声学值目前都是量级估计，需要找到公开的实测/仿真数据
- [ ] 武备数量是典型装载，不是唯一配置
