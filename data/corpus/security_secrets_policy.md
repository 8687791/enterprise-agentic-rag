---
title: 数据安全、脱敏与密钥管理规范
tags: [security, pii, secrets, compliance]
---
## 敏感字段脱敏（PII）
日志打印、离线评测集与 LLM Prompt 中禁止明文出现手机号、身份证号、银行卡号或完整密码。手机号统一脱敏为 `138****1234`，电子邮箱保留首字符与域名。

## 密钥轮转与扫描
全仓接入 pre-commit 密钥扫描（如 `gitleaks`）；一旦发现密钥误提交 Git，**即使后续删除 commit 也必须在 15 分钟内吊销并轮转密钥**。
