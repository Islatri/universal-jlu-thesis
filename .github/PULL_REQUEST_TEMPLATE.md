## 摘要

<!-- 解决什么问题？关键实现选择是什么？ -->

## 关联 Issue

Fixes #

## 改动类型

- [ ] Bug 修复
- [ ] 新功能或格式支持
- [ ] 测试或 CI
- [ ] 文档与 Agent 适配
- [ ] 依赖、工具链或发布流程

## 验证

- [ ] `python scripts/check_repository.py`
- [ ] `python tests/test_revival.py`
- [ ] `python scripts/build_release.py --out dist --registry`
- [ ] 已在 Typst 0.14.0 和 0.14.2 下运行（或说明无法运行的版本）
- [ ] 涉及版式时已用合成输入检查渲染截图与页码

补充验证或无法运行的项目：

## 兼容性与文档

- [ ] 已说明公共入口、参数、默认版式、页码或生成文件格式的影响
- [ ] 已同步 README、使用说明、格式核对现状或 `CHANGELOG.md`
- [ ] 没有提交 `dist/`、`works/`、真实论文、签名、临时 PDF 或私人数据
- [ ] 没有把未在远端运行的 CI 写成已通过，也没有把未发布版本写成已发布
