# ai-question-bank
AI 智能题库管理系统 · 数据库原理实验课程设计

## 完整系统演示

```powershell
python -m pip install -r requirements.txt
python -m flask --app app:create_course_demo_app run
```

打开 [演示首页](http://127.0.0.1:5000/) 后登录。教师账号为 `teacher1`、`teacher2`，学生账号为 `student1`、`student2`，演示密码均为 `course-demo`。完整演示数据保存于 `instance/question-bank-demo.sqlite3`，重复启动会保留操作后的数据。

- `teacher1` 维护「数据库原理」，`teacher2` 维护「操作系统」。
- `student1` 初始选修「数据库原理」。学生可选择或退选课程，已选课程题库只读，退选后无法再访问。学生可维护自己的个人题库。
- 原有的 Part 2 单题库演示仍可用 `python -m flask --app app:create_demo_app run` 启动，使用原来的 `instance/questions-demo.sqlite3`。

## 创建普通账号与课程

普通入口使用独立的 `instance/question-bank.sqlite3`。首次使用可在终端建立课程账号和课程，密码由命令交互输入。添加学生时创建其个人题库，添加课程时创建其课程题库。

```powershell
python -m flask --app app:create_system_app add-user teacher_a teacher
python -m flask --app app:create_system_app add-user student_a student
python -m flask --app app:create_system_app add-course DB101 "数据库原理" teacher_a
python -m flask --app app:create_system_app run
```

如需重启后继续使用现有登录会话，在启动终端设置 `QUESTION_BANK_SECRET` 为本机的随机密钥。

## 分类、查询和批量操作

题目支持单选、多选、判断和填空。录题时可输入多个知识点，用中文或英文逗号分隔。同名知识点会复用，留空也可以保存。删除题目会同时删除选项或参考答案以及知识点关联。

在题目列表中展开一个题型即可批量添加，或勾选该组题目后批量修改、删除。修改时可以编辑题干、答案和知识点，清空知识点会解除该题的全部关联。题型由所在分组决定。每批最多 100 题，任意一题失败时整批撤销。点击「查询」可以多选题型、输入一个或多个题目 ID，或输入要精确匹配的知识点名称。填写多个条件时，题目须同时满足这些条件。

## AI 出题

展开「AI 出题（单选题）」，填写知识点并选择难度。候选题会显示四个选项、正确答案和供核对的解析。点击「填入录题表单」后可以修改题干、选项和答案，再点「保存题目」入库。解析仅在候选题预览中显示。

题目难度可选基础、进阶、高阶或未标注，支持单题录入、批量维护及与其他查询条件组合筛选。采用 AI 候选题时会预填难度，可以在保存前调整。教师在自己负责的课程题库中出题，学生在自己的个人题库中出题，选课只读权限不能用于出题或保存。

在项目根目录的 `.env` 配置 `QUESTION_AI_URL`（完整 Chat Completions 地址）、`QUESTION_AI_MODEL`（模型 ID）和 `QUESTION_AI_API_KEY`（服务密钥），然后重启 Flask。也可以在启动 Flask 的终端设置同名环境变量。演示入口提供「载入固定示例题」，即使没有配置模型，也可以验证预览、修改和入库流程。

有读权限的用户可以点击「讲解这道题」，选择提示或完整思路。配置模型后可继续追问。未配置模型时，系统显示本地提示和题库参考答案。

## SQLite 表与接口

- `portal.sql` 定义用户、课程、选课及题库归属。完整系统首次运行会先执行该脚本，再创建题目相关表。课程和学生各有自己的题库，课程题库及个人题库的归属字段互斥。

- `questions.sql` 包含 `questions`、`question_options`、`knowledge_points` 和 `question_knowledge_points` 的 SQLite DDL。知识点按名称复用，关联表以题目 ID 和知识点 ID 为组合主键。合入统一脚本时，先创建 `question_banks`，使其 `id` 与 `questions.bank_id` 的类型一致。已有的统一库也需执行新增表和索引的 DDL。示例题库由演示入口创建。
- 视图 `question_bank_names` 由归属派生题库名称（「课程名课程题库」「显示名的个人题库」），题库表不单独存名称。权限检查从该视图读取题库。
- 触发器 `questions_bank_fixed` 禁止修改题目的 `bank_id`，题目入库后不能移到其他题库。建表脚本由 `run_sql_script` 逐条执行，触发器体内的分号不会被拆开。
- 登录名最长 20 字符，课程名称最长 50 字。早于该约束建立的数据库保留原表定义，长度由应用校验。
- `create_app(database, can_access_bank)` 要求传入统一权限检查。回调签名为 `can_access_bank(bank_id, action)`，读取传 `read`，保存和删除传 `write`。回调按当前登录用户判断访问权限。
- 已有统一库缺少 `questions.difficulty` 时，一次性执行 `ALTER TABLE questions ADD COLUMN difficulty TEXT CHECK (difficulty IN ('基础', '进阶', '高阶'));`。原有题目保留为未标注，演示库会在启动时自动补列。批量修改省略 `difficulty` 时保留原难度，传空字符串或 `null` 可清除标注。
- `save_question` 按题型验证数据，在同一事务写入题干、选项或参考答案，以及可选的 `knowledge_points` 名称列表。多选题传入正确选项下标列表，填空题传入包含参考答案的列表。手工录题和后续 AI 候选题入库可以共用此函数。批量修改请求中省略 `knowledge_points` 会保留原关联，传空列表会清空关联。
