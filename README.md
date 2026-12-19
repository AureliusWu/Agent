# 司忆

<!-- project-badges:start -->
[![Version](https://img.shields.io/github/v/tag/AureliusWu/Agent?sort=semver&style=flat-square&label=version)](https://github.com/AureliusWu/Agent/tags) [![Build](https://github.com/AureliusWu/Agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/AureliusWu/Agent/actions/workflows/ci.yml) [![Last commit](https://img.shields.io/github/last-commit/AureliusWu/Agent?style=flat-square)](https://github.com/AureliusWu/Agent/commits/main)
<!-- project-badges:end -->

当前版本：`17.0.2`。Windows x64 安装包已按限定验收范围发布，见 [v17.0.2 Release](https://github.com/AureliusWu/Agent/releases/tag/v17.0.2)。已发布的构建与当前源码不是同一个概念；真实模型、实体语音设备和人工签收未纳入该次验收。

司忆是一个面向本地文件与工作区任务的桌面 Agent，重点是任务拆解、受控工具执行、持久任务、验证与可恢复文件操作。

## 核心能力

- Windows 桌面端：Tauri 2 + React + FastAPI sidecar。
- 首次进入聊天时按需加载其他页面，打开项目、文件或设置时再读取对应模块。
- 长对话输入时复用历史消息。向上滚动可暂停跟随回复，点击「回到最新消息」或滚回底部后继续跟随。
- 持久任务队列、跨会话恢复、任务 steering、取消与检查点。
- 等待本地核心确认停止朗读时，连续点击发送只提交一次。确认失败会保留草稿并提示重试。
- 无工作区聊天首次请求失败后可显式继续；切换项目与个人记忆时不会短暂显示上一范围的记录。
- 工作区记忆显示来源状态；已绑定的来源消息或内容变更后，保留条目供复核，不再直接注入新模型请求。
- 每轮模型只可请求该轮已提供的工具；右侧「人工待办」汇总需要用户处理的任务，保留原有确认边界。
- 文件读写、批量改名 / 移动 / 替换、撤销、快照与冲突保护。较深的 Windows 目录中，恢复记录会在必要时缩短内部文件名，尽量避免备份或撤销超出路径限制。
- 多模型 / OpenAI-compatible Provider、本地模型（预加载支持限时或持续驻留）、MCP 与能力插件。
- 更换模型 API Key 时先保存独立候选，再提交配置；失败不覆盖原密钥，响应中断时只读核对当前设置。
- ask / agent / full 权限模式，关键命令、外部调用和敏感操作继续确认。
- 独立 Verifier、验收要求、审计日志与安全边界，避免“执行成功”直接等同于“任务完成”。

键盘导航时，Tab 会跳过收起的左侧栏。在左侧栏内按 Esc 可将其收起并返回工具栏。如果已打开对话的更多操作，第一次按 Esc 只关闭该菜单。

排查桌面问题时，可在「关于」页复制构建信息。若剪贴板写入失败，界面会提示重试。

## 开发与验证

在 Windows 上使用 Python 3.12、Node.js 22 和 PowerShell。首次开发时先安装桌面前端锁定的依赖。打包或验证原生壳还需 Rust 和 Windows 构建工具。

```powershell
Push-Location desktop/frontend
npm ci
Pop-Location
.\scripts\dev.ps1
.\scripts\test.ps1
.\scripts\eval.ps1
.\scripts\smoke-sidecar.ps1
.\scripts\build-desktop.ps1
```

开发脚本从 `siyi/requirements.lock` 安装后端依赖，并用 [环境模板](siyi/.env.example) 创建缺失的本地配置。持续集成见 [Windows CI](.github/workflows/ci.yml)。

## AI / 维护者入口

修改前必须先读 [AGENTS.md](AGENTS.md)。运行时权限、Executor、任务队列、Verifier、上下文、记忆、MCP、扩展、安全和发布约束均以该文件为准。

- `当前版本：x.y.z` 是作品集同步会读取的机器入口，请保留该格式。
- 版本事实源：`VERSION`。
- 源码候选阶段记录：`docs/17.0.2/RELEASE_STATUS.json`；实际发行及其源码、安装包与验收证据，以对应的 GitHub Release 为准。
- 当前版本说明：`docs/17.0.2/RELEASE_NOTES.md`。
- [任务可信执行实施计划](docs/17.0.0/IMPLEMENTATION_PLAN.md)。
- 历史版本、实验、审计和验收继续留在 `docs/`，不要回填进 README。
- 不使用真实凭据做自动测试，不把 Mock / 单测 / 浏览器模拟冒充真实模型、实体设备或正式发行验收。

README 只维护产品定位、当前交付边界和最小开发入口。
