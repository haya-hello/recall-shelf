# Recall Shelf

**让新对话找得到上次的决定，也看得出哪些决定已经过期。**

一个可独立安装的本地第二大脑 Skill。用 Markdown 存知识，用 Python 标准库检索和校验。无需数据库、API 密钥或常驻服务。

[安装](#安装) · [两分钟试用](#两分钟试用) · [卡片规范](skills/recall-shelf/references/cards.md) · [English](#english)

## 一段对话，三种结果

以虚构的月球温室展览为例。

| 你对助手说 | Recall Shelf 的处理 |
| --- | --- |
| “要不把模拟夜间的灯换成琥珀色？” | 继续讨论，暂不落盘。 |
| “定了。只给 lunar-garden 项目记住，夜间用琥珀灯，方便和停电区分。” | 将决定、适用范围和依据写成一张项目卡，返回卡片 ID。 |
| “上次为什么选这种夜灯？” | 在这个项目和全局卡片中查标题与标签，核对命中的正文和来源，回答时引用 ID。 |

检索默认返回 3 条候选，最多 5 条。草稿、已退役和超过有效期的卡片不参与日常检索。可复用的原则放全局，单个项目的选择留在项目范围内。新的决定使用新 ID，旧记录可以退役，仍可在磁盘上追溯。

## 安装

需要能执行本地脚本的智能体和 Python 3.10 或更新版本。仓库中的 [skills/recall-shelf](skills/recall-shelf) 是完整的 Skill 目录。

**用 Codex 安装**　打开上面的目录，复制浏览器地址。把地址附在下面这句话后面发给 Codex。

> 请用 $skill-installer 从这个 GitHub 目录安装 recall-shelf。只安装技能，先不要创建记忆库。

**手动安装**　从本仓库 Releases 下载并解压 `recall-shelf.zip`，把其中的 `recall-shelf` 文件夹放进智能体的技能目录。Codex 可使用 `~/.agents/skills/recall-shelf/SKILL.md`。如果已有同名目录，先核对版本。打开新会话后试试下面的请求。

> 用 $recall-shelf 在默认位置创建一个空的本地第二大脑。不要导入聊天记录。先告诉我记忆存在哪里。

## 两分钟试用

在仓库根目录运行以下命令，或切换到安装目录并把脚本路径缩短为 `scripts/shelf.py`。示例使用独立的演示目录，第二次初始化会拒绝覆盖。

```sh
S=skills/recall-shelf/scripts/shelf.py
R="$HOME/.recall-shelf-demo"
python3 "$S" --root "$R" init
echo "Amber distinguishes simulated night from a power outage." | python3 "$S" --root "$R" add --id dome-light --project lunar-garden --kind decision --title "Night lighting" --tag lamps --source confirmed --confirmed
python3 "$S" --root "$R" find lamps
python3 "$S" --root "$R" find lamps --project lunar-garden
python3 "$S" --root "$R" read dome-light --project lunar-garden
python3 "$S" --root "$R" verify
```

<details>
<summary>Windows PowerShell 7 命令</summary>

```powershell
$S = "skills/recall-shelf/scripts/shelf.py"
$R = Join-Path $HOME ".recall-shelf-demo"
python $S --root $R init
"琥珀色用来区分模拟夜间和停电。" | python $S --root $R add --id dome-light --project lunar-garden --kind decision --title "温室夜灯" --tag 夜灯 --source confirmed --confirmed
python $S --root $R find 夜灯
python $S --root $R find 夜灯 --project lunar-garden
python $S --root $R read dome-light --project lunar-garden
python $S --root $R verify
```

</details>

第一次检索只查全局，返回 `[]`。第二次带上项目名，返回 `dome-light` 的元数据。执行 `read` 才会拿到正文。最后 `verify` 应返回 `{"ok": true}`。

## 本地数据与隐私

默认存储位置为 `~/.recall-shelf`。你也可以指定其他独立的本地目录。

```text
cards/          每张卡一个 Markdown 文件，文件头为单行 JSON
manifest.json   供检索使用的元数据与正文文件哈希
index.md        自动生成的卡片目录
audit.jsonl     成功操作的 UTC 日期、动作和数量
```

- 脚本本身没有网络请求。宿主智能体可能将检索结果发给模型服务，终端也可能保留命令历史。目录内文件均为明文，需自行控制访问和备份。
- 项目筛选帮助同一用户隔离上下文。不同用户或保密等级应使用不同目录和系统权限。命令会拒绝在常规 Git 工作区中创建库。
- 不要存储密钥、身份信息、私有原文或完整对话。内置规则只能拦截部分常见凭据格式。分享技能时只分发技能文件夹。
- `find` 按关键词匹配标题、标签、类型和 ID。`verify` 和写入会检查全库文件，适合个人规模的知识库。手动改过卡片时先核实差异，再用 `reindex` 重建索引。

## English

Recall Shelf is a local Markdown memory skill for agents. It helps you recover the reason behind a decision across sessions. Each note has a source, scope, status and optional expiry. Only relevant cards are opened during recall.

Install the [skill directory](skills/recall-shelf) with your agent's installer or extract the release ZIP into your skills folder. Python 3.10+ is the only runtime dependency. Try “Use $recall-shelf to initialize a private store. Save the amber lamp decision for lunar-garden only.” See the [card guide](skills/recall-shelf/references/cards.md) for review, migration and recovery.

Stores are plaintext. The CLI runs locally and logs action counts. Your host agent may send retrieved data to a model. Keep private data outside source control and never publish a populated store.

## 开发与许可

在仓库根目录执行 `python -B -m unittest discover -s tests -v`。测试使用临时目录和虚构卡片。参见 [MIT License](LICENSE)。
