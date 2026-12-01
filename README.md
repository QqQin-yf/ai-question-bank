# ai-question-bank
AI 智能题库管理系统 · 数据库原理实验课程设计

## Part 2 题目录入演示

```powershell
python -m pip install -r requirements.txt
python -m flask --app app:create_demo_app run
```

打开 [演示首页](http://127.0.0.1:5000/)，选择单选、多选、判断或填空。保存后页面会刷新列表并提示保存成功。删除前页面会弹窗确认，确认后数据库会同时删除题目的选项或参考答案。演示库保存在 `instance/questions-demo.sqlite3`，启动时会自动升级旧版单选题演示库。

## 分类、查询和批量操作

在题目列表中展开一个题型即可批量添加，或勾选该组题目后批量修改、删除。修改时可以编辑题干和答案，题型由所在分组决定。每批最多 100 题，任意一题失败时整批撤销。点击「查询」可以多选题型，或输入一个或多个题目 ID。两项都填时，结果须同时满足两项条件。

## 与 Part 1 对接

- `questions.sql` 包含两张题目表的 SQLite DDL。合入统一脚本时，先创建 `question_banks`，使其 `id` 与 `questions.bank_id` 的类型一致。示例题库由演示入口创建。
- `create_app(database, can_access_bank)` 要求传入统一权限检查。回调签名为 `can_access_bank(bank_id, action)`，读取传 `read`，保存和删除传 `write`。回调按当前登录用户判断访问权限。
- `save_question` 按题型验证数据，在同一事务写入题干和选项或参考答案。多选题传入正确选项下标列表，填空题传入包含参考答案的列表。手工录题和后续 AI 候选题入库可以共用此函数。
