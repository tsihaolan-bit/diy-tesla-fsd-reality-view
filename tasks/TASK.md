# DIY-P0-F-007 · Windows RTX 5070 Ti 原版实测

正式 v7.4，唯一执行者 Agent F，首测设备为用户 Windows 电脑上的 RTX 5070 Ti。任务分支 taskF，成果分支 exec/diy-f-neural-graphics，远端审核基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。先登记本机分支、HEAD 和已有工作，必要时用独立检出保留现场。本轮报告 reports/DIY-F/round7/RESULT.md；本人授权目录为 cfsd/neural-graphics/ 与 reports/DIY-F/round7/。

第一交付为真正可播放的官方成品操作录像。用 Windows 原生 Edge 或 Chrome 的 WebGL2 打开作者官方 Pittsburgh 场景。优先复用已缓存并验过哈希的官方静态包，或直接用 https://faceninja.net/lab/diy-tesla-fsd-reality-view/ 。录跟随、侧视、俯视和暂停；记录显卡的实际型号、专用显存、浏览器 WebGL/ANGLE renderer、真实画布尺寸与录屏分辨率。核实使用本机 NVIDIA 硬件；录屏注明 Way A 成品回放。尽快给用户 MP4 的可打开位置。可把原素材留在本机。

随后对照原作者 https://github.com/faceninjahq/diy-tesla-fsd-reality-view 的干净提交 f85a15bfb09632c1699358f60fde584cc8795bbe 和 REPRODUCE.md Way B，只取 AV2 Pittsburgh val 04994d08-156c-3018-9717-ba0e29be8153 所需输入和官方发布权重。先点清可复用缓存、增量下载、临时峰值、剩余空间和 CUDA 可用性。在现有可用 WSL2/Linux CUDA 或兼容的隔离环境运行官方流程。Windows 原生浏览器的 Way A 可独立完成。确认 WSL 发行版、GPU 映射、PyTorch/CUDA 与原项目扩展兼容性；驱动/系统级安装、提权或重启需另报给用户。官方脚本中的路径和并行多场景设置按本机单卡、同场景隔离运行，保留官方算法及画质参数。全配置确实失败时给出命令、日志、失败阶段和显存；若试官方支持的缩小配置，单列结果。不要切去服务器运行。

Way B 交同镜头原始观测重建录像、各阶段耗时、峰值显存和复跑命令。保持 Way A 与 Way B 身份独立。A 收 F 的视频，B/D 提供数据清单与官方命令，E 给原版镜头操作，C 核对结果。本轮只复现原版，先搁置旧版 Vulkan/DLSS、自研 Viewer、模型融合和 Isaac。遵守原项目保护和许可；上游代码只读。审核相对任务基线完整 Git diff、每次提交、删除、越权、合并、环境和冻结哈希，禁止并入 main 或改共享环境。
