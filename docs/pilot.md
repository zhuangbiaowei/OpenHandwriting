# OH-012 五语言测试集

本轮验证少样本工作流。真实采集目标为 19 人、79 页。现有合成包只用于软件测试，不能用于训练、判断手写效果或替代志愿者。每个语言分别使用一位虚拟作者，印刷字图像加 SYNTHETIC 标记，reviewed 仅表示文字由脚本确定。

|语言|席位|每人标准正文|参考页|独立评测页|
|---|---|---:|---:|---:|
|中文|zh01–05|313 字|3|1|
|英文|en01–05|152 词|3|1|
|日文|ja01–03|513 字|4|1|
|韩文|ko01–03|306 音节块|3|1|
|阿拉伯文|ar01–03|157 词|3|1|

## 采集流程

1. 每人分配一个席位，只发该编号的 standard 和 test 两个 HTML。用浏览器打开，A4 纵向、100% 缩放打印，关闭浏览器页眉页脚。标准页先写，独立评测页另写，评测句不得用于练习或学习。逐句在下方自然抄写，包括最后的数字标点行。避免姓名、签名或私人信息。
2. 先取得本次评测所需授权，另行保存凭据和撤回联系方式。每页独立扫描，保留原图，排除印刷提示的干扰。评测识别和生成质量前，须单独裁切手写区域，人工核对笔迹、文字和方向。
3. Studio 每人建立一个书写者，同语言建立两个不同名称的档案，分别存放参考页和测试页。每页转写只录手写内容，按原顺序包括标点和数字，校对所有层级。分别选择 reference 和 test 导出两个 ZIP，同一人填写同一个授权编号。不要把评测页放进训练档案。
4. 管理员在 roster.csv 对应行填写 ZIP 清单中的 writer_id 和 consent_ref，核查授权后将 approved 改为 yes。不要把姓名、名册、原图或 ZIP 提交到 Git。plan.json 固定本轮文本和分页，采集开始后保持不变。
5. 用下面的 audit 命令检查本轮全部 ZIP。退出码 0 表示齐全，1 表示有缺页，2 表示输入异常。报告按席位显示缺页数。校验使用 NFC 和空白归一化，仅按整页计数，拒绝错组、未确认、训练数据、未登记身份及相同原件字节。不同编码、裁切、重拍、冒用身份和实际授权内容仍需人工审核。工具不会核实真人身份。

## 从源码运行

在项目根目录安装 requirements.txt 依赖，使用 Node.js 22.12+。输出路径应在仓库外，创建新采集包时目录不能已存在。

```sh
node --experimental-strip-types tools/collection.mjs ~/oh12
.venv/bin/python -m tools.pilot ~/oh12 audit ~/private-input/*.zip
.venv/bin/python -m tools.pilot ~/oh12 fixture ~/synthetic.zip
```

合成命令需要 Pillow 支持 RAQM，默认使用 Linux 的 /usr/share/fonts 下 opentype/noto/NotoSansCJK-Regular.ttc 和 truetype/noto 下 NotoSans-Regular.ttf、NotoSansArabic-Regular.ttf。可用 --fonts 指定相同结构的字体目录。把 synthetic.zip 直接导入空白 Studio，应得到 5 个档案、16 张参考页和 5 张测试页，共 147 条页面及行记录。不要将它放入真人验收目录。
