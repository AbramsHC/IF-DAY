# 地图与基地

## 地图

`data/maps/global.json`（默认）；历史 `data/maps/first_island_chain.json` 保留。

```json
{
  "id": "global",
  "name": "全球",
  "bounds": {"west": -180.0, "east": 180.0, "south": -60.0, "north": 80.0},
  "ref": {"lat": 20.0, "lon": 0.0},
  "land": [[ring, ...], ...],
  "source": "Natural Earth 1:110m land（公有领域）"
}
```

- 来源：Natural Earth 1:110m land（公有领域），裁剪 + 取整到 4 位小数
- 118 个多边形 / 4380 个顶点；覆盖 -60°S–80°N，不含南极洲和极北区域
- 地图瓦片为 Web Mercator；离线海陆轮廓为等距圆柱近似（`sim/geo.py`）
- 东西方向按世界副本循环，经度在 `geo.to_xy` 中折到相对参考点最近的一侧；跨 180° 的单位/基地不会出现“绕地球一整圈”的长距离
- 精度：1:110m，适合战役级推演；小岛会被简化掉，需要更细地图时换 1:10m 重跑 `tools/build_global_map.py`
- 全球视图的初始缩放允许略微裁掉两侧经度，避免世界副本在屏幕内重复；拖动或全景图可查看其余区域

## 基地单位

`data/bases_cn.json`（77 个）+ `data/bases_us.json`（19 个）+
`data/bases_global_cn.json`（12 个）+ `data/bases_global_us.json`（60 个）+
`data/russia/bases_ru.json`（44 个，由 `sim/catalog.py` 装配），共 212 个。

全球扩展基地由 `tools/build_global_forces.py` 生成；每个新基地至少配一个代表性基地单位。
美国扩展到本土、阿拉斯加、夏威夷、欧洲、中东、迪戈加西亚、澳大利亚和加勒比；
中国补充西部战区、新疆/西藏/西南机场、西部雷达/防空和吉布提保障基地；俄罗斯
数据包覆盖西部/北极/远东/加里宁格勒/克里米亚/叙利亚/中亚，44 个基地都配有至少
一个代表单位，包含 10 个第二轮补的基地分遣模板。

| 类别 | 含义 | capacity 字段 |
|---|---|---|
| `airbase` | 机场 | `parking`, `runways`, `repair_level`, `fuel_kg`, `ammo_kg` |
| `naval_base` | 海军基地 | `berths`, `drydocks`, `repair_level`, `fuel_kg`, `ammo_kg` |
| `ground_base` | 地面部队基地 | `garrison`, `repair_level`, `fuel_kg`, `ammo_kg` |
| `radar_site` | 雷达站 | `height_m`, `mobility` |
| `sam_site` | 防空阵地 | `launchers`, `reload_s` |
| `command_post` | 指挥所 | `staff` |
| `missile_site` | 导弹阵地 | `launchers`, `reload_s`, `fuel_kg`, `ammo_kg` |
| `depot` | 仓库 | （预留）|

基地字段和单位一致：`state`, `silent`, `datalink`, `sensors`, `weapons`,
外加 `nation`、`lat`、`lon`、`capacity`，以及 `service`（使用方：
PLA Army / PLA Navy / PLA Air Force / PLA Rocket Force / 联合作战，
USA / USAF / USN / USMC，或 Russian Navy / Russian Aerospace Forces /
Russian Ground Forces / Strategic Rocket Forces / Russian Airborne Forces）。

驻扎关系由运行时单位的 `home_base` 字段表示：基地窗口按 `service`/容量统计驻军，
并可用「分配单位 / 增派单位」调整；单位菜单「驻扎基地...」可改变驻扎位置。
增派单位对话框按单位类别折叠显示；输入搜索词时只保留匹配单位/类别，并自动展开匹配的类别。
基地窗口的驻扎单位列表支持多选；底部 `起飞/出港单位` 按钮会打开勾选弹窗，
可一次勾选多架待命飞机和多艘待命舰艇（驻扎列表中已选中的单位会预勾选）。
飞机起飞后自动巡逻，舰艇出港前往最近海域。该弹窗适配触屏设备，不依赖
Ctrl/Shift 多选。
自定义基地（想定 → 新建基地...）只存在于当前运行会话。

## 工具

- `tools/build_global_map.py`：从 Natural Earth 生成全球底图
- `tools/build_global_forces.py`：生成全球扩展基地、基地单位和初始部署
- `tools/build_stationing.py`：合并新单位并重建 CN/US 编制表
- `tools/build_ru_data.py`：生成俄罗斯数据包（单位、基地、编制与 OOB）
- `sim/catalog.py`：把顶层 CN/US 数据与 `data/russia/` 装配给游戏和校验器
- `tools/validate.py`：校验坐标在全球地图内、引用有效
- `sim/geo.py`：haversine / 方位角 / 经纬度↔平面 / 经度环绕 / 点在陆地


## 编制表

- `data/stationing.json`：CN/US 579 个单位的驻扎分配（`unit` / `base` / `service` / `count`）。
- `data/stationing_global.json`：新增 72 个全球基地单位→基地的映射和估算数量，构建时并入 `stationing.json`。
- `data/russia/stationing_ru.json`：74 个俄罗斯单位→基地的编制记录；由 `sim/catalog.py` 与顶层编制合并。
- 生成：`python tools/build_stationing.py` 输出 CN/US 编制表；`python tools/build_ru_data.py` 输出俄罗斯数据包。`data/russia/oob_ru.json` 保存 24 条团/旅/师级 OOB 线索。
- 游戏内：**窗口 → 编制表...** 查看编制；**模式 → 完整编制** 清空当前部署并按表生成 653 个单位（CN/US 579 + RU 74），同时清空选择/攻击上下文/地图选中、保存关联、战损与拦截统计、接触标记/过滤和日志，避免沿用上一个想定的状态。启动时也默认载入完整编制。
- `count` 取自大纲条目名称括号里的 辆/艘/架 数量（如“约 1 320 辆”），没有的记为 null（表格显示 —）；个别基地按公开资料估算覆盖数量（`BASE_COUNT_OVERRIDES`）。
- 同一机型在多个基地轮换时使用基地专用单位模板（如 `f15e_kadena` / `f16cd_kadena`），避免重复分配同一个 unit id。
- 基地级编制说明见 `docs/基地配置/`。


## 火箭军阵地武器（2026-12-15 更新）

- 5 个 `missile_site` 基地（火箭军 61/63/65/66/67 基地）已有 `weapons` 列表：
  按编制内导弹单位/发射单元汇总，型号去重、数量为占位汇总。
- `units_cn_rf_support.json` 中的井基/公路/铁路发射单元和 TEL 各挂 1 枚代表导弹
  （DF-4 / DF-26 / DF-31 / DF-16A，均标注占位）。
- 基地可手动开火：选中基地后用 `单位 → 手动攻击目标...`，或在基地窗口点
  `火力打击...`；目标按基地武器最大射程过滤，选中的武器射程不足会提示。
- 基地武器改为按编制表汇总（2026-12-16 更新）：
  - 只统计地面/岸防/防空编制单位（`sam` / `coastal_battery` / `ground_vehicle`）；
    飞机、直升机、无人机、舰艇和潜艇仍作为独立单位，不折算为基地武器；
  - 单位模板的武器数量按编制记录逐条累加，型号去重；编制表的 `count` 视为人员/
    编制数量，不作为武器倍数；
  - 基地窗口新增“下属火力（按编制）”列表，显示火力单位和武器；
  - 重新新建想定/载入完整编制时重算；存档保存当前剩余基地武器；
  - 旧存档缺少 `firepower_oob` 标记时按编制补齐基地武器。
- 火箭军/普通基地不自动开火；SAM 基地由“防空系统常开”自动接战。


## 基础设施显示与海岸线判定（2026-12-15 更新）

- 新增 `sim/infra.py`：
  - `runway_rows(base)`：读取 `capacity.runways`，生成 `跑道 1` 长度/航向行。
  - `facility_rows(base, usage)`：把 `parking / repair_level / fuel_kg / ammo_kg /
    height_m / mobility / launchers / reload_s / staff / garrison` 转成
    “停机位 / 修理厂 / 油库 / 弹药库 / 天线高度 / 机动性 / 发射架 / 再装填 /
    人员 / 编制”配套设施行。
  - `port_rows(base, usage, coastal)`：从 `berths / drydocks` 派生一个
    `<基地名>港区` 港口，带泊位占用和干船坞数量；非沿海非海军基地不生成。
- 新增 `sim/coastline.py`：
  - 基于当前地图（全球扩展为 `global.json`）的 1:110m land 多边形，计算基地到最近
    海岸线段的近似距离（`distance_to_coast_km`）。
  - `<= 50 km` 判为“沿海”，`50–150 km` 为“近岸”，更远且位于陆地为“内陆”；
    海军基地至少判为沿海。
  - 1:110m 底图未收录的小岛基地（Kadena、Futenma、White Beach、Camp Butler、
    Andersen、Apra Harbor、Camp Blaz、永兴岛、美济礁、永暑礁）在
    `ISLAND_BASE_IDS` 中显式判为“岛屿沿海”，并在界面标注底图限制。
- 显示：
  - 基地窗口增加“基础设施（跑道 / 配套设施 / 港口）”树，按跑道、配套设施、
    港口分组；基地窗口标题区显示海岸线判定。
  - 右侧基地状态增加海岸线、跑道、配套、港口行；港口显示泊位占用/总数和
    干船坞数。
- 数据仍由 `capacity` 派生，不修改基地 JSON；港口当前为每个基地一个派生
  “港区”，不支持多个独立港口/港区坐标。
- 说明：1:110m 底图是近似海岸线，距离不是海图精度；配套设施中的塔台、
  机库等没有独立数据，当前只显示容量字段能派生的设施。


## 基地设施标志与敌方基地（2026-12-15 初版）

- 初版只在基地图标下方绘制种类总结图标（跑道/港口/配套设施）。
- 2026-12-16 更新：已改为**逐个独立目标**（见下节），旧总结图标不再使用；
  敌方基地使用同一套独立目标。
- 双击任意基地（含敌方）可直接打开基地窗口；也可用“单位 → 基地”菜单。


## 作战区域图层

- 运行时 `op_areas`（MainWindow / TileMapView）保存用户绘制的多边形：
  `{"id": "oparea_1", "name": "南海巡逻区", "points": [[lat, lon], ...]}`。
- 以绿色虚线多边形、淡绿色填充和 `作战区域：名称` 标签绘制在海图上。
- 绘制完成后可调派单位：单位先飞往/驶向区域中心（区域顶点平均值），到达后
  直接进入 `auto_engage` 自动交战；隐藏的空中/舰艇单位会自动起飞/出港。
- 区域与计数器随存档保存，新建想定/快速战斗会清空。


## 基地下属独立目标（2026-12-16 更新）

- 每个基地运行时生成 `subtargets` 列表，来自 `infra.target_specs(base)`：
  - 每条跑道 → `runway` 目标；
  - 港口 → `port` 目标；
  - 停机位、修理厂、油库、弹药库、天线高度、发射架、人员、编制 →
    `facility` 目标；
  - 每个基地雷达传感器 → `radar` 目标（2026-12-16 新增）。
- 每个目标字段：`id / base_id / name / short_name / kind / facility_key /
  index / lat / lon / damage / dp / max_dp / systems / state / heading_deg`；
  雷达目标另有 `sensor_id / sensor_index`。
- 目标在基地周围按环形偏移独立显示；旧版“基地图标下方总结图标”改为逐个目标
  图标，图标色为阵营色；受损显示橙色血条和百分比；已毁显示灰图标 + 红色 X；
  雷达目标使用雷达图标。地图图例包含雷达图标，并标注 `绿=拦截弹`。
- 目标可在武器分配、任务打击/SEAD 目标列表中单独选择；基地子目标使用 DP
  伤害模型（2026-12-16 更新），`dp <= 0` 时 `state = dead`，不再出现在目标
  列表，但地图保留已毁标记。
- 基地窗口的基础设施行追加目标状态（完好 / 损伤 X% / 已摧毁；受损时附带
  DP a/b），并新增“雷达”分组；旧存档自动补齐雷达目标与 DP 字段。
- `subtargets` 随基地对象写入存档。
- 设施被毁后的功能影响：
  - 跑道全毁 → 不能起飞/自动出击；
  - 港口被毁 → 不能出港；
  - 油库/弹药库被毁 → 不能加油/装填（连“无限基地弹药”也不会绕过）；
  - 雷达被毁 → 不参与基地 SAM 探测，不再绘制该雷达圈；
  - 发射架被毁 → 基地不能自动防空或执行火力打击。
