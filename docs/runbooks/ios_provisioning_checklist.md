# iOS 打包机接入清单

> 关联：GAP-P2-02-E2E-01、C-P1-4、OPEN-2026-11-10-28  
> **本仓状态**：Capability 已解阻（`can_build=true`）。缺 macOS Agent / 证书时，版本与管线「准备/打包」步会红字提示「无在线构建节点」或签名未就绪——**不是产品排除**。  
> 总览一页纸：[`packaging_agents_onboarding.md`](./packaging_agents_onboarding.md)

## 1. 硬件与 Jenkins

- [ ] macOS 构建机（Apple Silicon 或 Intel，Xcode 最新稳定版）
- [ ] 按 `scripts/install_release_platform.sh --role build-ios` 安装 Agent
- [ ] Jenkins macOS agent 在线，label 含 `build-ios`（兼容文档亦写 `macos` / `ios`）
- [ ] Jenkins Job `iOS` 可调用 `commercial_ios_pipeline.sh`

## 2. Apple Developer

- [ ] Apple Developer Program 账号有效
- [ ] App ID / Bundle ID 与 Portal `ios_signing.bundle_id` 一致
- [ ] Distribution 证书 + `.p12` 导入 Jenkins Credentials
- [ ] Provisioning Profile（App Store / Ad Hoc）导入 Jenkins
- [ ] App Store Connect API Key（TestFlight upload，可选但生产建议）

## 3. Portal 配置（沿用现有四步轨，无新入口）

- [ ] 版本组 → **配置管线 → 安装包 → iOS 签名** 向导校验通过
- [ ] `IOS_SIGNING_JSON` 可注入 Jenkins 参数（系统在 `request_build` 写入）
- [ ] [`ios_production_signing.md`](./ios_production_signing.md) 步骤可在 staging 复现

## 4. 试打（接入后）

1. 打开 `/admin/projects/{id}/versions?env_key=development`
2. 交付线选 iOS 格子 → 四步轨点 **打包**
3. 构建成功产出 `.ipa`；需要时再开 TestFlight 上传开关

## 5. E2E 升 MASTER DONE

- [ ] macOS Jenkins build 产出 `.ipa`
- [ ] TestFlight upload 成功（ASC 日志，若启用）
- [ ] 证据：`docs/evidence/YYYY-MM-DD/GAP-P2-02-E2E-01.json`

未接打包机前：MASTER 该项保持 **PARTIAL（代码就绪，等机位 E2E）**，不得标 DONE。
