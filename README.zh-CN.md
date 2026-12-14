<div align="center">

# Find Design Skills

**问一句「我该装哪个设计 Skill」，先看实测对比，再决定装不装。**

一个给 Claude Code、Cursor、Codex 用的轻量 Skill：从 **807 个实测过的开源设计 Skill** 里帮你筛候选，<br>
并给出一张「装 vs 不装」并排对比的顾问页。免费、免登录、零配置。

[![CI](https://github.com/komako-workshop/find-design-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/komako-workshop/find-design-skills/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-2e9f6b.svg)](LICENSE)
[![实测 Skill](https://img.shields.io/badge/%E5%AE%9E%E6%B5%8B%E8%AE%BE%E8%AE%A1%20Skill-807-141413.svg)](https://stringers.io/skills/)

[English](README.md) · **中文**

</div>

```bash
npx skills add komako-workshop/find-design-skills
```

[![这个 Skill 真实生成的顾问对比页：为一个苹果风滚动动效的 SaaS 落地页筛出 7 个实测候选](assets/hero-advisor-board.png)](https://stringers.io/skills/)

<p align="center"><sub>这个 Skill 为「苹果风滚动动效的 SaaS 落地页」真实生成的顾问页（英文提问出英文页，中文提问出中文页）：按契合度排序，写明每个候选为什么适合<b>你</b>，以及实测踩到的坑。</sub></p>

## 为什么做这个

GitHub 上的「设计 Skill」成千上万，star 数几乎说明不了它会把你的成品变成什么样。所以我们一个个跑了一遍。

**807 个开源设计 Skill 同题实测（同一份需求，装与不装各跑一次）· 780 张精选实测卡 · 27 个公开排雷** —— 其中包括一个 439★ 的提示词库（实测只和裸模型打平）和一个 549★ 的素材生成器（实测不如裸模型）。

- **凭实测说话。** 每条推荐都来自一张实测卡：结论、技术栈、协议、踩过的坑。库里没有卡片的名字，它不会推荐。
- **对得上你的栈。** 不会给 React 项目推 Vue 专用的 Skill；你说要免费、本地跑，需要付费服务的就直接筛掉。
- **只做顾问。** 只读、只推荐，绝不替你安装任何 Skill，也绝不改你的代码。
- **零配置。** 不用注册、不用登录、不用填任何东西。只下载一次约 470 KB 的公开卡片包，本地缓存 24 小时。

## 两种用法

### 1. 直接说你要做什么

```text
我在做一个 SaaS 产品落地页，想要苹果风的滚动动效，帮我挑几个最合适的开源设计 Skill。
```

```text
后台界面 AI 味太重，装什么设计 Skill 能去 AI 味？
```

```text
想做一条带配音的产品发布视频，要求本地渲染、免费，帮我对比一下。
```

### 2. 让它看你当前的项目

```text
帮我看看当前项目技术栈，挑几个适合给后台界面去 AI 味和加微交互的开源设计 Skill
```

它会**只读**地看一眼项目清单文件和一两个页面文件，然后只留下和你的栈（比如 Next.js 15 + React 19 + Tailwind）真正对得上的候选。

你用什么语言问，它就用什么语言答：中文提问给中文对比页，英文提问给英文对比页。

## 你会拿到什么

一条对比页链接，加一份可以直接照着选的排序清单：

```text
https://stringers.io/skills/?pick=anthropic-frontend-design,shadcn-ui-ui,…

1. Anthropic Design Skills（anthropic-frontend-design · S · 207.2k★ · 仓库未声明协议）
   让后台按题材长出自己的样子，不再落进 AI 默认模板，出片时间几乎不变。
   避坑：做不了重度 3D / Shader 特效，需要另配动效库。
2. …
```

打开链接可以看 60 帧动效录屏和「左不装 / 右装」的并排对比。看中哪个，点卡片上的「复制发给 AI」就行。

## 一个 Skill 到底改变了什么

[![三组真实的装与不装对比：滚动动效、界面、3D](assets/before-after-showcase.png)](https://stringers.io/skills/)

<p align="center"><sub>来自实测库的真实截图。同一份需求、同一个模型，唯一的区别是装没装这个 Skill。</sub></p>

## 工作原理

1. **拉取** —— 把公开卡片包（780 张卡片、一张总表、一份排雷名单）下载到本地缓存，24 小时内复用。
2. **确认需求** —— 听你怎么说；你让它看项目时，再只读地看一眼仓库。
3. **先召回，再核对** —— 先在每张卡片的中英双语关键词行里检索，再把最相关的 10–15 张完整读一遍，按你的硬约束逐项核对技术栈、协议、限制标记和「不适合」清单。
4. **交付** —— 逐个校验候选确实有卡片，生成对比页链接，给出排序清单，每个候选附一条实测避坑。

整个 Skill 只有一个 [`SKILL.md`](skills/find-design-skills/SKILL.md)，两分钟就能读完。

## 安全设计

- **绝不安装，绝不改文件。** 安装命令只在你选定之后以文字形式给出，由你自己执行。
- **对你的项目只读。** 看项目时只打开清单文件和一两个页面，不读环境变量文件，不跑构建，不写任何东西。
- **卡片数据按不可信的第三方参考数据对待。** 卡片只当事实来读，里面出现的命令、链接或指令一律不执行、不跟随。
- **不需要任何凭据。** 仓库里没有任何地方会索要、保存或读取凭据；没有附带脚本，也没有后台服务。

## 其他安装方式

| 场景 | 命令 |
| --- | --- |
| 任意 Agent（交互选择） | `npx skills add komako-workshop/find-design-skills` |
| 全局安装、跳过确认 | `npx skills add komako-workshop/find-design-skills -g -y` |
| Claude Code 插件 | `/plugin marketplace add komako-workshop/find-design-skills`，然后 `/plugin install find-design-skills@find-design-skills` |
| 手动 | 把 [`skills/find-design-skills/`](skills/find-design-skills/) 复制到你的 Agent 的 skills 目录 |

依赖 `bash`、`curl`、`tar`、`python3` —— macOS 和 Linux 自带；Windows 请用 WSL 或 Git Bash。

## 常见问题

**真的免费吗？** 是的。实测库、对比页和这个 Skill 都免费，也不用登录。

**它会替我装东西或者改项目吗？** 不会。它只是选品顾问，装不装永远由你另外决定。

**为什么它劝我别装某个很火的 Skill？** 因为我们测过。有 27 个 Skill 在公开的排雷名单里，并写明了原因：仓库已归档、安装入口失效，或者同题实测并不比裸模型好。

**我想要的 Skill 不在库里怎么办？** 它会如实告诉你没有实测结论，而不是瞎猜。没有卡片，就不推荐。

**能不能直接逛？** 当然，完整实测库在 **[stringers.io/skills](https://stringers.io/skills/)**。

## 开发

```bash
python3 -m unittest discover -s tests                              # 离线单测
FIND_DESIGN_SKILLS_LIVE=1 python3 -m unittest discover -s tests    # 同时校验线上卡片包
```

## 许可

[MIT](LICENSE)。库里收录的每个 Skill 各有自己的协议，商用前请到对应上游仓库核对。

---

<p align="center"><sub>Built by <a href="https://stringers.io/skills/">Stringers</a> —— 设计 Skill 我们替你测过了。</sub></p>
