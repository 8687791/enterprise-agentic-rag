---
title: 研发团队 Git 分支模型与 Code Review SOP
tags: [git, codereview, engineering, sop]
---
## 分支与提交规范
主干 `main` 受保护，禁止直接 push；开发分支命名 `feat/<ticket>-<desc>` 或 `fix/<ticket>-<desc>`。Commit 信息遵循 **Conventional Commits**（`feat:` / `fix:` / `perf:` / `docs:` / `refactor:`）。

## PR 合并门禁
每个 PR 至少需要 1 名模块 Owner Approve，且 CI 自动化流水线全绿（含单元测试 `pytest`、Lint 检查、类型检查）。超过 600 行代码变更建议拆分为小 PR 以便评审。
