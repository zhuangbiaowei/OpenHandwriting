# OpenHandwriting Studio v0.2.0

- OH-011 从五种本地授权数据源转换为 Studio ZIP，按包试导入。日文 HANDS 需要已解码的轨迹。
- OH-012 生成五语采集表、合成测试包并检查授权名册和评测分组。19 人真人采集仍待完成。
- OH-013 支持本机 Tesseract 识别、空白分行和人工校对。手写识别效果仍需实测。
- OH-014 按目标文本推荐补写题，支持跳过与 A4 打印，排除已标记 test 的导入页。

升级前停服并备份数据目录。沿用数据库版本 7 和 OH-001 格式 0.1.0。原生部署请重新运行 ./start.sh，OCR 需另装 Tesseract 5 及语言包。容器部署请重新构建。尚未提供训练好的手写生成模型。

This release adds local dataset conversion, a five-language collection and audit kit, optional offline OCR, and targeted practice sheets. The database and manifest formats are unchanged. Back up your data before upgrading. Synthetic fixtures are for software checks only.

# OpenHandwriting Studio v0.1.0

首次整合 OH-001 至 OH-010，覆盖个人笔迹采集、校对和数据交换。尚未提供模型训练或全文手写生成。

- 按书写者、语言和风格建档，提供中、英、日、韩、阿拉伯语采样模板。
- 支持原件上传、人工切分、轨迹录制与回放、转写历史及字符覆盖率。
- 支持 OH-001 清单校验、数据集预检和 ZIP 导入导出。导出可能包含整页原图。
- 本地启动和 Docker Compose 部署。代码采用 Apache License 2.0。

## 升级和恢复

先停止服务并另行备份数据目录。OH-010 使用的数据库版本仍为 7，无需重新上传。旧版 1 至 6 在迁移前会在同目录生成 before-v数字-随机后缀.sqlite3，请预留足够磁盘空间。恢复时先停服，保留当前目录副本，使用匹配的旧版程序和独立目录，将快照复制为 studio.sqlite3 后指定 OH_DATA_DIR 启动。快照也含私人手稿，请妥善保存。
