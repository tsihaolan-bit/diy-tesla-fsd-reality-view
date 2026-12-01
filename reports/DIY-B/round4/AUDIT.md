# Agent B 第四轮范围审计

本轮以 `b256848ae462e9924ffaca8363f22aff8759d51a` 为基线，累计以原项目发布 `f85a15bfb09632c1699358f60fde584cc8795bbe` 为基线。验收对象为本分支增量。代码、脚本、标量哈希和文本证据随分支提交，公开 RGB-D 和道路媒体、重放帧和浏览器产物在私有工作目录。原项目、其他成果分支、上一轮报告和冻结底座按只读输入使用。所有同行代码按固定 SHA 解档到私有目录。

```bash
base=b256848ae462e9924ffaca8363f22aff8759d51a
release=f85a15bfb09632c1699358f60fde584cc8795bbe
git diff --check "$base"..HEAD
git log --reverse --format='%h %s' "$base"..HEAD
git diff --name-status "$base"..HEAD
git diff --name-status "$release"..HEAD
git rev-list --merges "$release"..HEAD
git diff --name-only --diff-filter=D "$base"..HEAD
git diff --exit-code "$base"..HEAD -- reports/DIY-B/RESULT.md reports/DIY-B/round2 reports/DIY-B/round3
```

本轮差异限 `cfsd/sensors/` 和 `reports/DIY-B/round4/`，累计差异限 `cfsd/sensors/` 和 `reports/DIY-B/`。本轮删除 0、累计新增合并 0，冻结检查 251 个文件、0 项问题。工作使用云 CPU 以及前轮私有 Python 和 JavaScript 依赖，浏览器为 SwiftShader 软件渲染。 [冻结原始输出](logs/frozen.txt)
