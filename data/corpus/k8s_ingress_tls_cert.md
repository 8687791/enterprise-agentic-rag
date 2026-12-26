---
title: Kubernetes Ingress 与 TLS 证书轮换规范
tags: [k8s, ingress, tls, security]
---
## 证书管理架构
生产环境统一通过 `cert-manager` 结合 ACME DNS-01 / 内部 Vault CA 自动签发和续期 TLS 证书，禁止人工将 `.key` 明文提交到 Git 仓库。证书 Secret 统一启用 `rotationPolicy: Always`，在到期前 30 天触发自动续期。

## TLS 安全基线
仅允许 TLSv1.2 与 TLSv1.3，禁用 SSLv3/TLS1.0/TLS1.1 及弱加密套件（RC4、3DES、CBC）。开启 HSTS 响应头（`max-age=31536000; includeSubDomains`）和 OCSP Stapling，降低握手延迟。

## 常见故障定位
若出现 `x509: certificate signed by unknown authority`，检查 fullchain 是否缺失中间证书；若出现 `SSL_ERROR_BAD_CERT_DOMAIN`，核对 SAN 扩展字段与 Ingress `spec.rules.host`。紧急巡检命令：`openssl s_client -connect host:443 -servername host </dev/null 2>/dev/null | openssl x509 -noout -dates`。
