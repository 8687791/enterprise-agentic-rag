---
title: 生产环境 Docker 镜像构建与安全加固规范
tags: [docker, container, security, build]
---
## 体积与安全要求
1. 必须采用**多阶段构建（Multi-stage Build）**，运行阶段选用 `python:3.11-slim` 或 distroless 镜像，禁止直接将编译工具链打入生产镜像。
2. 严禁以 `root` 用户运行业务进程，Dockerfile 中须显式声明非特权用户（如 `USER 10001`）。
3. 严禁在 `ENV` / `COPY` 层中写入密码、SSH 私钥或 API Token；敏感信息一律通过 K8s Secret 运行时注入。

## 健康检查与优雅停机
容器必须配置 `HEALTHCHECK` 接口，并正确响应 `SIGTERM` 信号完成在途请求排水（graceful shutdown，超时 30 秒）。
