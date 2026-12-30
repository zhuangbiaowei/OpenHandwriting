# OH-011 公开数据集转换

从本地授权副本转换到 [OH-001](data-specification.md)，再用 [Studio 导入](dataset-exchange.md)。转换器不下载数据，不验证合同，也不把输入材料纳入代码许可证。以下为数据源调查与支持范围，尚未用受限原库验收。

|来源与规模|本版读取方式|书写者与获取条件|
|---|---|---|
|[CASIA HWDB1.1](https://www.nlpr.ia.ac.cn/databases/handwriting/Download.html)，3755 个一级汉字及 171 类其他字符|静态 GNT，按小端长度、双字节 GBK 标签、宽高、灰度像素读取。每字生成一个容器页和单字区域。不处理 DGRL 或 POT|按提供方书写者清单填写，保持原训练与测试文件隔离。使用前查验研究用途限制|
|[IAM 离线版](https://fki.tic.heia-fr.ch/databases/download-the-iam-handwriting-database)，657 人|完整表单图片与 XML，读取 handwritten-part 的行与词，合并 cmp 框。无轨迹，不含印刷提示|自动读取 form 的 writer-id。非商业研究，按站点要求注册及引用|
|[TUAT HANDS-nakayosi](https://web.tuat.ac.jp/~nakagawa/database/en/about_nakayosi.html)，163 人，每人 10403 个字符模式|在线单字。仅接收已解码、含真实时间的笔画，一条对应一个轨迹页。没有原生二进制解码器|按每人一组的编号映射，向实验室申请购买，查验转换权限|
|[AI Hub 605](https://aihub.or.kr/aihubdata/data/view.do?dataSetSn=605)，106519 张图|静态图片与 BBox 数组，按数组顺序拼接词，取 x、y 顶点外接框。无笔序|平台注明仅韩国本国人可申请。须单独提供可核实的作者映射，年龄、性别、图片编号均不能代替|
|[KHATT](https://tsapps.nist.gov/BDbC/Search/Details/565)，1000 人、4000 段|已切分行图与 UTF-8 文本，保留阿拉伯文逻辑顺序和附标。每行生成容器页和行区域，无轨迹|按原库作者映射。NIST 仅为目录，另核对提供方条款|

## 使用

在源码根目录安装 requirements.txt 的依赖后运行。以下以 IAM 为例，agreement-01 替换成本地真实授权记录编号，输出目录须不存在。建议输入输出都放在仓库外。

```sh
.venv/bin/python -m tools.convert iam ~/data/iam/index.jsonl ~/data/iam-out --consent agreement-01 --batch 100
```

每次只处理一个来源和一种授权。索引使用 UTF-8 JSONL，所有路径相对索引目录，不能越界。以下五行分别对应 casia、iam、hands、aihub、khatt，分开保存。示例内容均为构造数据。

```json
{"id":"train001","writer":"001","gnt":"001.gnt"}
{"id":"a01-000u","xml":"a01-000u.xml","image":"a01-000u.png"}
{"id":"j1","writer":"007","text":"あ","width":80,"height":80,"trajectory":[[{"x":12,"y":8,"t_ms":0},{"x":30,"y":24,"t_ms":18}]]}
{"id":"k1","writer":"024","image":"page.jpg","label":"page.json"}
{"id":"line1","writer":"011","image":"line.tif","txt":"line.txt"}
```

- id 在来源内唯一，避免使用保留串 __r。id、writer、授权编号用 1 至 60 位 ASCII 字母、数字、下划线或短横线，首位为字母或数字。保留前导零。输出作者编号添加来源前缀，避免不同库的同号作者混合。
- 只处理有权限且可信的本地文件。图像须为正向单帧。韩文标注示例为 `{"BBox":[{"data":"한글","x":[2,40,40,2],"y":[4,4,28,28]}]}`。最大坐标作为右、下开边界。检查词序与框。缺少时间戳的轨迹请勿编造时间。
- 默认每包最多 500 页，上限 1000 页。每包包含 manifest.jsonl 和所需 PNG，轨迹直接写入清单。全部标为未校对和 pending。请另外保留源索引、原始划分和授权凭据，不要混合训练与评测作者。
- 所有包按顺序试导入同一临时空库，成功后才交付输出目录。需要额外磁盘空间存放临时库和 ZIP。超限时减小 --batch。单个样本超限须先处理源数据。相同档案内重复图片会触发冲突。
- 打开 Studio 的「导入数据集」，逐包预检并确认。实际库中已有的数据可能产生额外冲突。独立行或单字的容器页不代表真实原页，统计时只选目标层级。
