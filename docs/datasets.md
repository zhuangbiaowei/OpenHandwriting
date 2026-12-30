# 数据集与采样方案

[首页](../README.md) · [采样预算](languages.md) · [评测划分](benchmark.md)

## 候选数据来源

公共资源用于探索基础模型和评测方法。个人档案只使用该书写者授权的对应语言样本。下表是检索入口，未下载数据或取得训练、分发许可。

| 语言 | 候选入口 | 接入前检查 |
| --- | --- | --- |
| 中文 | [CASIA-HWDB 与 OLHWDB](https://nlpr.ia.ac.cn/databases/handwriting/home.html) | 区分静态图像与在线轨迹，核对单字、文本页和书写者编号 |
| 英文 | [IAM On-Line](https://fki.tic.heia-fr.ch/databases/iam-on-line-handwriting-database) | 确认行级转写与轨迹对齐，另采扫描页测试真实拍照输入 |
| 日文 | [东京农工大学 HANDS](https://web.tuat.ac.jp/~nakagawa/database/index.html) | 按版本检查假名、汉字、连续文本和获取条件 |
| 韩文 | [AI Hub 韩文手写数据](https://aihub.or.kr/aihubdata/data/view.do?dataSetSn=605) | 核实书写者标识、音节覆盖和境外访问条件 |
| 阿拉伯文 | [KHATT 的 NIST 目录记录](https://tsapps.nist.gov/BDbC/Search/Details/565) | 追溯提供方条款，确认段落、行转写和标注方向 |

逐项登记版本、来源、访问日期、用途限制、衍生权重发布条件、再分发规则和到期时间。若无法按书写者划分，不能用该数据证明对新用户的泛化能力。

## 采集与补写

1. 保留原始页面和方向，另存纠偏副本。纸张弯曲、反光和压字导致笔画不清时提示重拍。
2. 按页、段、行关联转写。连写文字先保留整行。用户圈出旁注、签名和其他人的笔记，排除出训练范围。
3. 计算结构覆盖。中文按部件位置，英文按相邻字母，日文按假名与汉字组合，韩文按音节结构，阿拉伯文按连接位置统计。
4. 为每个候选句计算新增覆盖项数量，优先呈现能填补多个缺口的短句。保留自然重复，用于估计同字变化。
5. 单独采集一页不进入学习的自由书写。用户可以拒绝额外采集，此时标注无法独立评测。

## 单条记录示例

以下为虚构的日文原页记录。完整父子关系见[五语示例](../examples/samples.jsonl)，字段约束见[数据规范](data-specification.md)。实际授权凭据单独保存。

```json
{
  "version": "0.1.0",
  "sample_id": "page-ja",
  "writer_id": "demo-ja",
  "language": "ja",
  "scripts": [
    "Hani",
    "Hira",
    "Kana"
  ],
  "style": "daily",
  "page_id": "page-ja",
  "granularity": "page",
  "region_px": [
    0,
    0,
    600,
    200
  ],
  "text": "今日はハレ",
  "source": "scan",
  "image": "page-ja.png",
  "reviewed": true,
  "consent_ref": "mock-ja",
  "split": "reference"
}
```

## 隔离与撤回

先按书写者划分基础训练集和评测集。评测者的参考页与测试页分开，同一原页的裁切、增强和重拍件归入同组。生成图不得混回真实样本库。个人学习、公开展示与公共训练分别授权。撤回时定位样本、缓存和依赖版本，停用受影响的模型并记录清理结果。

[OH-012 五语采集与验收](pilot.md)
