---
title: Nginx 502 / 504 网关异常排障手册
tags: [nginx, gateway, sre, runbook]
---
## 现象与状态码区分
502 Bad Gateway 表示 Nginx 成功连通上游或尝试连接时，上游直接返回无效响应或主动重置连接（常见于上游进程 OOM、CrashLoop 或 keepalive 连接复用竞态）。504 Gateway Timeout 表示上游在 `proxy_read_timeout`（默认 60s）内未返回首字节，常见于慢 SQL、GC STW 或线程池耗尽。

## 核心配置调优
建议显式设置 `proxy_connect_timeout 3s`、`proxy_send_timeout 15s`、`proxy_read_timeout 30s`，并开启 `proxy_next_upstream error timeout http_502`（仅对幂等 GET/HEAD 启用重试）。对长连接上游需保证 Nginx 的 `keepalive_timeout` 小于后端服务（如 Gunicorn/Tomcat/Uvicorn）的 idle timeout，避免复用已关闭连接触发 502。

## 排查命令与日志指标
优先检索 Nginx error.log 中 `upstream prematurely closed connection`、`connect() failed (111: Connection refused)`、`upstream timed out (110)`；同时比对 `$upstream_response_time` 与 `$request_time`，若 `$request_time` 远大于 `$upstream_response_time` 说明瓶颈在客户端上传慢或 Nginx 自身队列阻塞。
