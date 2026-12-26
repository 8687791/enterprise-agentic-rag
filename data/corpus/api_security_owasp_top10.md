---
title: API 安全防护基线与 OWASP API Top 10
tags: [security, api, owasp, backend]
---
## 高危风险清单
1. **BOLA（对象级越权，API1）**：仅校验是否登录而未校验当前用户是否有权访问 `/orders/{id}`。修复：所有查询强制绑定 `tenant_id` / `owner_id` 权限断言。
2. **Broken Authentication（API2）**：弱 JWT 密钥、未限制 `alg: none`、密码明文/MD5 存储。必须使用 RS256/ES256 非对称签名及 Argon2id/bcrypt。
3. **SSRF（服务端请求伪造，API7）**：用户传入 URL（如文档抓取、Webhook）探测云厂商元数据 `169.254.169.254` 或内网端口。必须使用域名白名单并禁止解析后落入 RFC1918 私有网段。

## 防护纵深
网关统一启用 WAF、请求体大小上限（如 10MB）、速率限制与 CORS 严格白名单；敏感操作强制二次验证与审计日志落库，严禁在报错堆栈中向前端回传 SQL 语句或内部 IP。
