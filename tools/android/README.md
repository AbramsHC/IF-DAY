# Android 更新安装补充说明

2.1.4 的 Android 发布包基于 pyside6-android-deploy 静态底包重构，额外做了两项 Qt 更新安装所需处理：

1. `AndroidManifest.xml` 添加：
   - `android.permission.REQUEST_INSTALL_PACKAGES`
   - 一个 `androidx.core.content.FileProvider` provider，authority 为 `org.ifday.ifday.qtprovider`，并开启 `grantUriPermissions`。
2. 额外编译一个最小 `classesN.dex`，其中包含 `tools/android/FileProvider.java` 这个兼容 shim。它只提供 `files/app/updates/` 下的更新 APK；provider 清单可参考 `tools/android/provider_snippet.xml`。

这样 Qt 的 `QDesktopServices.openUrl(QUrl.fromLocalFile(apk))` 才能在 Android 7+ 通过 FileProvider 打开系统安装流程。系统可能先显示“打开方式”选择页，此时选“软件包安装程序”。

应用内更新还会在安装前删除 `files/app/private.version` 与 `files/app/libpybundle.version`。当前 Android 启动器只按标记判断是否解包 `assets/private.tar`；不删标记会导致安装新 APK 后仍运行旧 Python 代码。删除标记不会清空 `saves/`、`cache/` 或 `online.json`，下次冷启动会自动重新解包。

`versionCode` 每次发布必须递增；2.1.4 为 `102810405`，2.1.8 为 `102810406`。
