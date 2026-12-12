# Quietime Studio · Android 水印工具

[下载最新版](https://github.com/Quietime/quietime-studio-releases/releases/latest) · [全部版本](https://github.com/Quietime/quietime-studio-releases/releases)

Quietime Studio 在手机上为照片添加图形或文字水印，支持批量导出并保留原图。Android 14 及以上可安装。此仓库仅提供签名安装包、校验文件和发布流程。

## 安装与核验

1. 从同一个版本下载 `QuietimeStudio-vX.Y.Z.apk` 和对应的 `.apk.sha256` 文件。
2. 在下载目录运行 `sha256sum -c QuietimeStudio-vX.Y.Z.apk.sha256`，将版本号替换为实际值。
3. 打开 APK，按系统提示确认安装。若签名不一致，请停止安装并检查文件来源。

正式包名为 `com.quietime.studio`。Android SDK 的 `apksigner verify --print-certs` 应显示发布证书 SHA-256 指纹：

```text
c29443d3c8eb9b43f51d0aae45fb992a5e2b341fa7f7c6d414f773871c1ce59b
```

## 维护

`incoming/vX.Y.Z` 暂存分支触发发布。工作流校验 APK 数量、文件名、SHA-256、包名、版本和证书。重复标签不会覆盖历史版本。仅在发布成功后删除一次性暂存分支。密钥和私人照片不应出现在此仓库。
