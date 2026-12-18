# Claude Code CLI 在电视盒子上运行的要求

本文回答一个问题：在电视盒子类 Linux 设备上，能不能运行 Claude Code CLI（也就是 `claudecodeproxy` 依赖的 `claude` 命令）。结论来自 2026-12-18 的 Docker 模拟测试，没有在真机上测过。

## 一、必须满足

| 项目 | 最低要求 | 依据 |
|---|---|---|
| 芯片架构 | 64 位：aarch64 或 x86_64 | 官方要求，实测确认 |
| glibc（普通系统的 C 库） | 约 2.28 | 推算：官方支持最老的是 Debian 10 |
| musl（精简系统的 C 库） | 约 1.2.4 | 推算：官方支持最老的是 Alpine 3.19 |
| 内存 | 4 GB | 官方要求 |
| Shell | bash 或 zsh | 官方要求 |
| 网络 | 能访问 claude.ai 和 Anthropic API | 官方要求 |
| 地区 | Anthropic 支持的国家 | 官方要求 |

## 二、安装时要有的软件

| 软件 | 用途 |
|---|---|
| curl | 下载安装脚本 |
| bash | 运行安装脚本 |
| ca-certificates | 访问 HTTPS，精简系统常缺 |

## 三、精简系统（Alpine 类）额外要装

| 软件 | 说明 |
|---|---|
| libgcc | 实测必需 |
| libstdc++ | 实测必需 |
| ripgrep | 装系统自带版，并设 `USE_BUILTIN_RIPGREP=0` |

## 四、可选

| 软件 | 最低版本 | 用途 |
|---|---|---|
| git | 2.31 | 部分功能要用 |

## 五、实测结果（Docker 模拟）

安装方式：`curl -fsSL https://claude.ai/install.sh | bash`。测试时未登录、未配 key、未发提示词。ARM 镜像用 qemu 模拟运行。

| 系统 | 架构 | 结果 |
|---|---|---|
| Debian（类似 Armbian） | ARM64 | ✅ 能装能启动 |
| Alpine（精简系统） | ARM64 | ✅ 补装 3 个包后能用 |
| Debian | armv7（32 位） | ❌ 报 `Unsupported architecture: armv7l` |
| 1 GB / 2 GB 内存 | ARM64 | ✅ 能启动，真实对话没测 |

测试版本为 `2.1.352 (Claude Code)`。`claude --version` 和 `claude --help` 在四个 64 位镜像上都正常。

为什么用这两种镜像代表盒子系统：

- Armbian 是 Debian/Ubuntu 的 ARM 板级发行版，用户空间是 glibc，与 Debian ARM64 镜像一致。内核和驱动不同，容器测不到。
- 很多精简盒子系统用 BusyBox + musl，与 Alpine 一致。

## 六、在盒子上自查

```bash
uname -m                      # 要是 aarch64
ldd --version 2>&1 | head -1  # glibc ≥ 2.28 或 musl
free -m                       # 看内存
```

很多电视盒子的 CPU 是 64 位，系统却是 32 位。`uname -m` 显示 `armv7l` 就不能用。

## 七、没验证的

- glibc 2.28 和 musl 1.2.4 是推算的。实测只用了新系统（glibc 2.36）。
- 登录、真实对话、长时间运行占多少内存，都没测。
- 没在真盒子上测，也没测 "ecos linux" 本身。
- 容器里 `claude --version` 通过，不代表盒子的内核、权限、证书、时间、DNS 没问题。

## 八、和本项目的关系

`claudecodeproxy` 本身是单个 Go 二进制，但它每个请求都会启动一个 `claude` 进程。所以盒子要跑代理，必须先满足本文的要求。代理默认只监听 `127.0.0.1`，盒子上的其他程序通过本机访问。

## 九、复现测试

测试用的文件在 [`doc/tvbox/`](./tvbox/)：

- `Dockerfile.debian`、`Dockerfile.alpine`：安装 Claude Code CLI 的镜像。
- `run.sh`：构建 5 个镜像并分别测试，日志写到 `$KIROCREW_SCRATCH`。

宿主机没注册 qemu 时，ARM 镜像会报 `exec format error`。可以先运行 `docker run --privileged tonistiigi/binfmt --install arm64,arm`。这会改宿主机内核的 binfmt 设置，重启后消失。
