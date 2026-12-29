DOC_MODULES = [
    ('projects', '项目中心'), ('build', '构建管理'), ('versions', '版本与发布'),
    ('download', '下载中心'), ('analytics', '数据分析'), ('jenkins', 'Jenkins 管理'),
    ('system', '系统设置'), ('general', '通用'),
]
DOC_CATEGORIES = [
    ('product', '产品说明'), ('guide', '使用指南'), ('ops', '运维手册'),
    ('api', 'API 文档'), ('faq', 'FAQ'), ('spec', '规范标准'), ('other', '其他'),
]
# 角色适用（用于文档头展示）
DOC_ROLES = [
    ('dev', '研发'), ('qa', '测试'), ('pm', '产品/项目经理'),
    ('ops', '运维'), ('admin', '管理员'),
]

DOC_TEMPLATES = {
    'product_module': {
        'title': '【产品模块说明】模板',
        'content': '''# 模块名称
（简要描述该模块的价值与目标）

## 核心功能
- 功能 1
- 功能 2
- 功能 3

## 适用角色
研发 / 测试 / 产品 / 运维

## 关键操作
1. 步骤一
2. 步骤二
3. 步骤三

## 常见问题
**Q:** 问题示例？
**A:** 回答示例

## 相关链接
- 相关功能入口
''',
        'module': 'general',
        'category': 'product',
    },
    'sop_release': {
        'title': '【发布流程 SOP】模板',
        'content': '''# 版本发布流程

## 前置检查
- [ ] 构建成功
- [ ] 测试通过
- [ ] Changelog 已更新

## 发布步骤
1. 进入项目中心 → 版本与发布
2. 确认 APK 已落盘
3. 标记推荐版本
4. 通知相关人员

## 回滚说明
（紧急回滚时的操作）

## 负责人
（角色/人员）
''',
        'module': 'versions',
        'category': 'spec',
    },
    'runbook': {
        'title': '【故障排查 Runbook】模板',
        'content': '''# 故障标题

## 现象
（用户/系统表现）

## 可能原因
1. 原因 1
2. 原因 2

## 排查步骤
1. 步骤一
2. 步骤二

## 解决方案
（具体操作命令或配置）

## 预防建议
（如何避免再次发生）

## 相关日志/配置
''',
        'module': 'system',
        'category': 'ops',
    },
    'faq': {
        'title': '【FAQ 知识库条目】模板',
        'content': '''# Q: 问题一句话描述

## 适用角色
研发 / 测试 / 运维

## 现象
（用户看到什么）

## 原因
（简要说明）

## 解决
（分步操作）

## 预防
（可选）
''',
        'module': 'general',
        'category': 'faq',
    },
}
