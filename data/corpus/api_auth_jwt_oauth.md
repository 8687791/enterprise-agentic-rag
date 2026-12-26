---
title: 统一身份认证规范（OAuth2.1 / JWT / mTLS）
tags: [auth, jwt, oauth, security, api]
---
## JWT 签发与校验
- 签名算法统一采用非对称 **`RS256`** 或 **`ES256`**，严禁使用对称 `HS256` 在多微服务间共享密钥或允许 `alg: none`。
- Access Token 有效期不超过 **30 分钟**，Refresh Token 有效期 7 天并采用**轮转（Rotation）+ Redis 黑名单撤销**机制。

## 微服务间调用（零信任）
内网东西向流量通过 Service Mesh 强制启用 **mTLS 双向认证**；禁止仅凭内网 IP 段跳过鉴权。敏感管理接口（如导出/删除）必须二次校验 RBAC 权限位与审计日志落库。
