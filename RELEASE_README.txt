IF DAY 2.1.11 — Windows 便携版
================================

如果有一天。现代联合作战 2D 兵棋推演。

制作：M1A1 SA
AI 协助：M1A1 AIM
Bilibili：澳布兰

启动
----
双击 IFDAY.exe 即可运行；不需要安装 Python。

系统要求
--------
- Windows 10/11 64 位。
- 卫星底图按需联网下载（Esri / EOX）。断网时会自动使用随包附带的
  Natural Earth 海陆轮廓与已缓存瓦片。

局域网联机
----------
- 在任意一台电脑上双击 server\start_server.bat，或运行
  python server\ifday_server.py --host 0.0.0.0 --port 8765。
- 首次运行请允许 Windows 防火墙访问，平板/另一台电脑需在同一 Wi-Fi。
- 游戏内：模式 → 账号设置... 注册/登录、搜索并添加好友；
  模式 → 房间... 创建房间并在好友页邀请，房间最多 2 人。
- 房主固定红方 CN，客机固定蓝方 US，两人到齐后 10× 自动开局。
- 详细说明见 联机对战.md。服务器使用明文 TCP，仅建议在可信局域网使用。

用户数据
--------
- 存档：%LOCALAPPDATA%\IFDAY\saves
- 瓦片缓存：%LOCALAPPDATA%\IFDAY\cache
- 在 IFDAY.exe 同目录放一个 portable.txt 文件，可改为便携模式：
  存档和缓存写到 exe 同目录，适合 U 盘或免安装目录。
- 从旧版 CMO-Lite 升级时，首次启动会把旧目录数据复制到 IFDAY 目录。

版本更新
--------
启动约 4 秒后会自动检查 GitHub Release；发现新版本后可在对话框中选择
“立即更新”。程序下载并校验新版本，退出后自动替换 IFDAY.exe 并重启。
也可通过“帮助 → 检查更新...”手动检查；完整包与更新日志见
https://github.com/AbramsHC/IF-DAY/releases 。
用户数据在独立目录中，不会因为替换 exe 而丢失。
无法直接访问 GitHub 的网络环境需要开启系统代理/VPN。
