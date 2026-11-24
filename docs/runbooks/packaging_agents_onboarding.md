# 打包机接入（一页纸）

> 操作入口不变：**版本与管线**四步轨「打包」按钮。  
> 本页只讲 Agent / Job / 证书怎么接上，不引入第二套发版流程。

## 对照表

| 平台 | Agent role / label | Jenkins Job | 管线脚本 | Portal 额外配置 |
|------|--------------------|-------------|----------|-----------------|
| Android | `build-android` | `Android` | `commercial_android_pipeline.sh` | 版本组管线模板 |
| iOS | `build-ios`（macOS） | `iOS` | `commercial_ios_pipeline.sh` | 版本组 → iOS 签名向导 |
| 微信小游戏 | `build-wxminigame` | `WxMinigame` | `commercial_wxminigame_pipeline.sh` | 版本组 → 安装包 → AppId |

Capability：三端均为 `can_build=true`。缺在线节点时，`request_build` 报「无在线构建节点（…）」——出现在准备/打包步，无需另开向导。

---

## Android（已有，对照）

1. `Install-ReleasePlatform.ps1 -Role build-android`
2. Agent 心跳进 `infra_nodes`，label=`build-android`
3. 版本与管线 → 打包

---

## iOS（macOS 打包机）

1. 在 Mac 上：`scripts/install_release_platform.sh --role build-ios`
2. Jenkins 节点 label：`build-ios`
3. 导入证书 / Profile /（可选）ASC API Key → 见 [`ios_provisioning_checklist.md`](./ios_provisioning_checklist.md)
4. Portal：版本组 **配置管线 → 安装包 → iOS 签名** 校验通过
5. 版本与管线选 iOS 交付线 → **打包** 试打 IPA

详细签名：[`ios_production_signing.md`](./ios_production_signing.md)

---

## 微信小游戏

1. Windows 机：`Install-ReleasePlatform.ps1 -Role build-wxminigame`
2. Jenkins 节点 label：`build-wxminigame`；Job 名 `WxMinigame`
3. Portal：版本组 **配置管线 → 安装包** 填写 `wx_app_id`（缺则构建门禁拦截）
4. 版本与管线选微信小游戏交付线 → **打包**
5. 热更：走 Bundle/CDN 资源链（非 HybridCLR）；见 [`wechat_minigame_hotupdate.md`](../design_specs/wechat_minigame_hotupdate.md)

---

## 验收口令

```text
准备步绿 = 管线模板 +（iOS 签名 / 微信 AppId）就绪 + 对应 label 的 Agent online
打包步绿 = Jenkins SUCCESS + 产物落盘/OSS
```

真 TestFlight / 微信后台发布证据补齐后，再把 MASTER 对应 GAP 标 DONE。
