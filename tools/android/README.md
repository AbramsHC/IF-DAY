# Android 更新安装补充说明

2.1.4 的 Android 发布包基于 pyside6-android-deploy 静态底包重构，额外做了两项 Qt 更新安装所需处理：

1. `AndroidManifest.xml` 添加：
   - `android.permission.REQUEST_INSTALL_PACKAGES`
   - 一个 `androidx.core.content.FileProvider` provider，authority 为 `org.ifday.ifday.qtprovider`，并开启 `grantUriPermissions`。
2. 额外编译一个最小 `classesN.dex`，其中包含 `tools/android/FileProvider.java` 这个兼容 shim。它只提供 `files/app/updates/` 下的更新 APK；provider 清单可参考 `tools/android/provider_snippet.xml`。

这样 Qt 的 `QDesktopServices.openUrl(QUrl.fromLocalFile(apk))` 才能在 Android 7+ 通过 FileProvider 打开系统安装流程。系统可能先显示“打开方式”选择页，此时选“软件包安装程序”。

应用内更新还会在安装前删除 `files/app/private.version` 与 `files/app/libpybundle.version`。当前 Android 启动器只按标记判断是否解包 `assets/private.tar`；不删标记会导致安装新 APK 后仍运行旧 Python 代码。删除标记不会清空 `saves/`、`cache/` 或 `online.json`，下次冷启动会自动重新解包。

`versionCode` 每次发布必须递增；2.1.4 为 `102810405`，2.1.8 为 `102810406`，2.1.11 为 `102810407`，2.1.14 为 `102810409`。

## 全屏与挖孔白边（2026-12-28）

iQOO Z10 Turbo Pro（V2453A，Android 15）上的截图显示：顶部白色状态栏、左侧约 72px
的挖孔安全区、右侧约 90px 的导航栏。根因是 p4a 的 `display_cutout` 默认值是
`never`：生成的 `KivySupportCutout` 只有 `windowNoTitle`，没有
`windowFullscreen`、透明系统栏、`windowLayoutInDisplayCutoutMode` 等属性。
Qt 的 `showFullScreen()` 在这台设备上不足以盖住系统栏。

修复方法：

- 完整重建时，p4a 传入 `--display-cutout shortEdges`（`pyside6-android-deploy` 当前
  没有直接暴露该参数时，可以在 p4a 的构建参数/生成的 manifest 中处理）；
- 或者在签名前给 `res/values/styles.xml` 的 `KivySupportCutout` 合并
  `tools/android/fullscreen_style.xml` 中的属性，再重新打包。

测试包 `IFDAY-2.1.11-fullscreen-test.apk` 使用 2.1.11 底包、仅替换 manifest 与
`resources.arsc`、`versionCode=102810408`（`versionName` 仍为 2.1.11）。2026-12-29
在 iQOO Z10 Turbo Pro 上确认顶部/左侧/右侧白边消失；正式 2.1.14 包沿用同一套样式，
`versionCode=102810409`。若未来某机型仍出现系统导航栏，才需要增加自定义
`Activity` 并用 `WindowInsetsController` 隐藏系统栏；不要仅依赖主题属性。
