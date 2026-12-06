# Supplementary feasibility/learning sheet

Score each example **on your own**, before seeing any model output
or the other scorer's file.
Use only the evidence shown. Write a score 0-5, or `abstain` if the evidence
says nothing about
what building it takes (feasibility) or which skills/outcomes it gives (learning).
Do not aim for
particular scores. Put answers in your own file under `answers/`.

## Student profile (same for every example)

- Skills: Python, machine learning, Docker; interests: AI agents, developer tools; goal: course_project
- 10 h/week x 4 weeks x team of 2 = **80 available hours** (computed from the profile); compute: free_gpu

## Rubric: feasibility

Whether THIS student can build a convincing first version: estimated build hours against hours_per_week x weeks_available x team_size, the skills it needs against the profile's skills, and the compute it needs against the profile's compute. Evidence shows what similar products took to build.

- **5**: Needs at most half of the available hours, uses skills the student already has, runs on their compute.
- **4**: Fits in about three quarters of the hours; at most one new skill that is easy to learn.
- **3**: Fits the hours with little margin, or needs one or two new skills.
- **2**: Needs most of the time plus several new skills, or compute the student does not have.
- **1**: Clearly more work than the hours allow, or depends on hard skills or paid compute the student lacks.
- **0**: Impossible for this student (for example a large regulated system or a model only big labs can train).
- **abstain**: Abstain when the evidence says nothing about what building something similar takes; then estimated_hours is unknown and the orchestrator may ask a clarifying question.

## Rubric: learning

Learning and portfolio value for THIS student: does it teach skills they want (their interests and goal), and does it show well on a CV or in a course? Scored by the feasibility scorer, goal-aware (portfolio and course projects weigh it more).

- **5**: Teaches several skills the student wants, matches their interests, and results in something visible and impressive (users, a demo, a public repo).
- **4**: Teaches at least two wanted skills and produces a solid portfolio piece.
- **3**: Teaches one wanted skill or shows well, but not both.
- **2**: Mostly repeats what the student already knows; a modest portfolio piece.
- **1**: Little to learn and little to show; mostly routine work.
- **0**: Nothing to learn or show for this student's goals (for example copying a tutorial project).
- **abstain**: Abstain when the evidence says nothing about the skills or outcomes of similar projects; do not guess from the idea's title alone.

## 1. `card_e46ffdf24363:feasibility` (feasibility)

**Idea:** Subscriber.dev. open-source alternative to Loops

**Evidence:**

- `[card_e46ffdf24363#c0]` (hackernews) Show HN: Subscriber.dev – open-source alternative to Loops Hey HN, I run an open-source alternative to Trello called Kan (https://kan.bn). I didn't want to pay Loops or Customer.io prices for onboarding emails and a monthly changelog so I built my own. It sends through your own account with Resend, Postmark, SES or Cloudflare so you're not locked into a single
- `[card_e46ffdf24363#c1]` (hackernews) provider. You can self host it, or use the cloud version if you don't want to manage your own infra (free up to 1000 subscribers). Repo -> https://github.com/kanbn/subscriber.dev Cloud -> https://subscriber.dev I’d love feedback, bug reports, or any feature suggestions!
- `[card_3e82488d4d21#c0]` (github) call.md - Turn meetings into live agent loops. Record, transcribe, and analyze meetings with real-time AI intelligence — before, during, and after calls. Turn meetings into live agent loops. Record, transcribe, and analyze meetings with real-time AI intelligence — before, during, and after calls. Topics: agentic-ai, agentic-workflow, ai, mcp, meeting, meeting-notes, note-taking, notes-app, skills
- `[card_45ce4d6ecac4#c0]` (yc) Kaelio - The open-source context layer for data agents Kaelio is the company behind ktx, the open-source context layer that makes data agents reliable. Data agents today fail because they lack structured context and determinism. Metrics are defined in five places, governed in none. Teams spend months on semantic layer projects that never finish. ktx fixes that. Connect your warehouse,
- `[card_5ab01039c1ac#c0]` (hackernews) Show HN: Device, a free open-source DAW for Mac, Windows and Linux Feedback: If you're releasing a vibecoded version of some established tool (like a DAW), don't sell it on features. You need to explain up front what makes it different, and if it's free as in beer what basis there is for believing it will be maintained. There are

## 2. `card_ca057785f9f7:learning` (learning)

**Idea:** server-survival. Tower defense game that teaches cloud architecture. Build infrastructure, survive traffic, learn scaling

**Evidence:**

- `[card_ca057785f9f7#c0]` (github) server-survival - Tower defense game that teaches cloud architecture. Build infrastructure, survive traffic, learn scaling. Tower defense game that teaches cloud architecture. Build infrastructure, survive traffic, learn scaling. Topics: aws, cloud, devops, education, game, javascript, learning, open-source, simulation, threejs, tower-defense
- `[card_6e0cd044e042#c0]` (yc) Metis - Infrastructure to build reliable agents We build infrastructure enabling AI agents to reliably perform complex tasks in production
- `[card_fb37e8325e03#c0]` (yc) Agency Tool Company - Reliable infrastructure to build, deploy and manage real-world robots. Agency Tool Company ships software to robots in the field 20x faster than a Docker pull with ATC Deploy, sending only the bytes that changed and resuming when the network drops. Deployment tooling is the connection between the lab & the field that continually bottlenecks robotics scaling
- `[card_0ada6a802282#c0]` (yc) Gradon - Legora for AEC (Architecture, Engineering, & Construction) firms Gradon is Legora for the firms that design the world's buildings and infrastructure. Every road, bridge, water system and building starts with engineers, and there aren't nearly enough of them for everything the world needs to build. Gradon works across every workflow and tool an engineering firm runs on, from

## 3. `card_8ffd6b6429d1:learning` (learning)

**Idea:** rtk. CLI proxy that reduces LLM token consumption by 60-90% on common dev commands. Single Rust binary, zero dependencies

**Evidence:**

- `[card_8ffd6b6429d1#c0]` (github) rtk - CLI proxy that reduces LLM token consumption by 60-90% on common dev commands. Single Rust binary, zero dependencies CLI proxy that reduces LLM token consumption by 60-90% on common dev commands. Single Rust binary, zero dependencies Topics: agentic-coding, ai-coding, anthropic, claude-code, cli, command-line-tool, cost-reduction, developer-tools, llm, open-source, productivity, rust, token-optimization
- `[card_724375816f14#c0]` (yc) Woz - Claude Code plugin that reduces token consumption and cost by 50% WOZCODE is the highest performing, lowest cost AI coding agent. Available via Claude Code Plugin. The WOZCODE plugin outperforms Claude Code alone on all key metrics: Cost: 25-55% cheaper Speed: 5-10x faster on database tasks, 30-40% faster on most others Performance: beats Claude code on Terminal Bench
- `[card_33e1fad6518b#c0]` (hackernews) Show HN: Gitto. A desktop Git client in Rust, with repos over SSH
- `[card_84199b5ad9fa#c0]` (yc) Attune - Faster builds, zero effort. Attune makes blazingly fast build tools that require zero migration effort. As AI enables developers to write code faster than ever, slow builds are increasingly becoming the bottleneck in development velocity. Developers regularly lose hours of productivity every day waiting for their builds. Imagine being able to write code in 1 minute, but needing

## 4. `card_38437fa8aec8:feasibility` (feasibility)

**Idea:** Magnetic. AI Tax Preparer for CPA firms

**Evidence:**

- `[card_38437fa8aec8#c0]` (yc) Magnetic - AI Tax Preparer for CPA firms Magnetic scans client documents - from handwritten charity notes to excel spreadsheet Schedule Cs to multi-state K-1s - and enters them into tax software automatically, saving hours of tedious data entry. The accounting profession is facing a massive talent shortage, as graduates choose different professions and the old guard begins to retire.
- `[card_38437fa8aec8#c1]` (yc) As a result, CPA and tax preparation firms are awash in clientele, but unable to keep up. At many firms, phones go unanswered, clients are "fired", and websites are taken down, as the existing workforce tries to handle the grueling 80 hour+ weeks necessary to push through tax season to the April 15th deadline. We built this because a former
- `[card_0ada6a802282#c0]` (yc) Gradon - Legora for AEC (Architecture, Engineering, & Construction) firms Gradon is Legora for the firms that design the world's buildings and infrastructure. Every road, bridge, water system and building starts with engineers, and there aren't nearly enough of them for everything the world needs to build. Gradon works across every workflow and tool an engineering firm runs on, from
- `[card_14a028c37405#c0]` (yc) Everest - AI for IT consulting firms We build AI agents for managed IT solution providers, discovering upsell opportunities from existing customer data and automating ticket resolution.
- `[card_25f92db48bee#c0]` (yc) Mimos - The growth OS for plaintiff-side law firms Plaintiff-side law firms compete in some of the most expensive search ad markets to acquire high-intent leads, but the path from click, call, or form fill to signed retainer is still fragmented. Disconnected intake workflows, slow response times, and disconnected spend-to-case data makes it hard to know what is actually working.

## 5. `card_71cb7085c618:feasibility` (feasibility)

**Idea:** Pomerado. Turn any website into an MCP for agents

**Evidence:**

- `[card_71cb7085c618#c0]` (hackernews) Launch HN: Pomerado (YC F26) – Turn any website into an MCP for agents Hi HN, we’re Alan and Akshay from Pomerado (https://pomerado.ai/). We connect your agents to any website by turning sites into deterministic, self-healing APIs in minutes, fully self-serve. Agents are no longer limited by their intelligence, but rather by their ability to interact with systems. Airlines, banks,
- `[card_71cb7085c618#c1]` (hackernews) e-commerce, insurance portals, government sites, and legacy portals all lack APIs or MCPs and are common parts of personal assistant or business workflows. Agents instead rely on browser automation or computer use, which can be slow, expensive, and unreliable. And even if computer use were perfect, most companies have banned it out of security and compliance concerns. We discovered this
- `[card_fe5ecad2c9bc#c0]` (yc) Pomerado - Turn any website into an MCP for your agents, in minutes Pomerado turns any website into an API / MCP in minutes. Connect your agents to legacy portals, consumer websites, and internal tools. Why Pomerado: • 7x faster than browser agents on customer workflows • 100x cheaper than browser agents • Self healing, deterministic APIs • Universal website
- `[card_0c2079e0aff6#c0]` (yc) Sennu AI - We turn traditional companies into AI companies Sennu AI builds AI systems that fundamentally transform how your business operates
- `[card_3e82488d4d21#c0]` (github) call.md - Turn meetings into live agent loops. Record, transcribe, and analyze meetings with real-time AI intelligence — before, during, and after calls. Turn meetings into live agent loops. Record, transcribe, and analyze meetings with real-time AI intelligence — before, during, and after calls. Topics: agentic-ai, agentic-workflow, ai, mcp, meeting, meeting-notes, note-taking, notes-app, skills

## 6. `card_992c647ab077:learning` (learning)

**Idea:** sql-mother. 程序员鱼皮编程导航原创开源项目，一款免费且纯前端实现的闯关交互式 SQL 自学教程网站（Interactive SQL Learning Platform），帮助零基础用户、程序员与数据分析师通过实战快速掌握 MySQL、SQLite、PostgreSQL 等常用 SQL 数据库语法。项目内置 30 个体系化主线关卡、15 个趣味实战自定义关卡和自由运行的 SQL 练习广场，基于 Vue 3 + TypeScript + Vite + Ant Design Vue + Pinia + Monaco Editor + sql.js（WebAssembly）+ ByteMD 构建，无需后端与本地安装数据库即可在浏览器中实时编写、格式化并自动判题，非常适合 SQL 入门自学与前端进阶实战。

**Evidence:**

- `[card_992c647ab077#c0]` (github) sql-mother - 程序员鱼皮编程导航原创开源项目，一款免费且纯前端实现的闯关交互式 SQL 自学教程网站（Interactive SQL Learning Platform），帮助零基础用户、程序员与数据分析师通过实战快速掌握 MySQL、SQLite、PostgreSQL 等常用 SQL 数据库语法。项目内置 30 个体系化主线关卡、15 个趣味实战自定义关卡和自由运行的 SQL 练习广场，基于 Vue 3 + TypeScript + Vite + Ant Design Vue + Pinia + Monaco Editor + sql.js（WebAssembly）+ ByteMD 构建，无需后端与本地安装数据库即可在浏览器中实时编写、格式化并自动判题，非常适合 SQL 入门自学与前端进阶实战。 程序员鱼皮编程导航原创开源项目，一款免费且纯前端实现的闯关交互式 SQL 自学教程网站（Interactive SQL Learning Platform），帮助零基础用户、程序员与数据分析师通过实战快速掌握 MySQL、SQLite、PostgreSQL 等常用 SQL 数据库语法。项目内置 30 个体系化主线关卡、15 个趣味实战自定义关卡和自由运行的 SQL 练习广场，基于 Vue 3 + TypeScript + Vite +
- `[card_992c647ab077#c1]` (github) Ant Design Vue + Pinia + Monaco Editor + sql.js（WebAssembly）+ ByteMD 构建，无需后端与本地安装数据库即可在浏览器中实时编写、格式化并自动判题，非常适合 SQL 入门自学与前端进阶实战。 Topics: database, education, frontend, interactive-learning, javascript, learn-sql, monaco-editor, mysql, pinia, postgresql, sql, sql-editor, sql-js, sql-tutorial, sqlite, typescript, vite, vue, vue3, webassembly
- `[card_214023e2ec0a#c0]` (yc) Osmosis - Reinforcement Learning (RL) for AI Agents Osmosis is a post-training platform that helps companies fine-tune language models using reinforcement learning. We work with fast-growing AI companies to train task/domain-specific models that beat foundation models on performance, cost, and latency. Our platform handles compute orchestration, reward modeling, and training run observability as a CLI-based product usable by developers and
- `[card_23392308ecf4#c0]` (yc) Rivet - Explore dozens of design directions with your agent Rivet helps designers explore dozens of directions from their agent. Learn more at rivet.design
- `[card_23b2f6d29329#c0]` (yc) Atrisa - AI Agents for Analog Circuit Design AI Agents to build, debug and automate analog circuit design

## 7. `card_0009b358330a:feasibility` (feasibility)

**Idea:** SalesPatriot. Supply chain superintelligence for distribution and procurement

**Evidence:**

- `[card_0009b358330a#c0]` (yc) SalesPatriot - Supply chain superintelligence for distribution and procurement SalesPatriot deploys supply chain superintelligence into distribution, original equipment manufacturing, and procurement. By embedding AI in the teams that run quote to cash workflows, we turn email chains, ERPs, websites, spreadsheets, and portals into a unified transactional layer, so critical parts reach the production line faster. The West’s advantage depends on
- `[card_0009b358330a#c1]` (yc) supply chains that work. We build and deploy the software that makes them work.
- `[card_90ad26ede0b0#c0]` (yc) Lumari - AI Digital Workers for Supply Chain Lumari is the world's first AI-powered procurement automation platform purpose-built for direct materials and supply chain execution. Backed by Y Combinator, Lumari is a well-funded startup that deploys 100s of always-on AI agents that run sourcing workflows, manage RFQs, expedite purchase orders, and coordinate supplier communication end-to-end -- compressing cycle times and
- `[card_bb3240513967#c0]` (yc) Shielded - We help Fortune 500 companies hedge their supply chain risk Shielded connects companies’ internal and external data to map market shifts, tariffs, and disruptions directly to suppliers, products, and margins. We turn those impacts into real-time decisions that grow and protect the business.
- `[card_4d2423805a21#c0]` (yc) Alara - Procurement Platform for Dental Offices Alara aggregates product listings from numerous suppliers, shows real-time price comparisons, and lets dentists order from different vendors in a single cart. With Alara, dental offices are saving time and money when ordering supplies.

## 8. `card_c7c3ac86f985:learning` (learning)

**Idea:** dash. Data Apps & Dashboards for Python. No JavaScript Required

**Evidence:**

- `[card_c7c3ac86f985#c0]` (github) dash - Data Apps & Dashboards for Python. No JavaScript Required. Data Apps & Dashboards for Python. No JavaScript Required. Topics: ai, bioinformatics, charting, dash, dashboards, data-science, data-visualization, finance, flask, gui-framework, jupyter, plotly, plotly-dash, productivity, python, react, technical-computing, web-app
- `[card_64e74bd5dc4e#c0]` (yc) a0.dev - We make mobile apps using AI. a0.dev is a platform that helps mobile developers build high quality apps in days instead of weeks by generating custom react native projects. We've launched top ranking apps that have been used by hundreds of thousands, and now we're creating the tools we wish we had to build faster.
- `[card_75bf6375ea58#c0]` (github) awesome-python-applications - 💿 Free software that works great, and also happens to be open-source Python. 💿 Free software that works great, and also happens to be open-source Python. Topics: application, audio, education, game, graphics, gui, productivity, python, science, video
- `[card_76f815b89544#c0]` (yc) Bitrig - Build and ship native Swift apps with AI Made by co-creators of SwiftUI, Bitrig is an AI development environment for Apple platforms. It works with real Xcode projects, features built-in simulators, and automates the App Store Connect busy work. You can add in-app purchase and publish to the App Store with just a prompt. Bring your own Claude

## 9. `card_2e51e01105b2:feasibility` (feasibility)

**Idea:** Tachlon, fast gantt chart component. Tachlon, fast gantt chart component

**Evidence:**

- `[card_2e51e01105b2#c0]` (hackernews) Show HN: Tachlon, fast gantt chart component Feedback: Tachlon is a "blazingly fast" MIT licensed gantt chart component written in Rust/WASM leveraging GPU, picture Microsoft Project in an embeddable component in your web application (browser). Fully featured (44 of the 48 features in the README's comparison), highly customizable. It is meant to be an alternative to other gantt components like
- `[card_2e51e01105b2#c1]` (hackernews) Bryntum and Syncfusion. It should be particularly effective in large schedules, we have tested it pretty extensively with generated 50K task schedules. I was getting a ride back from a 10 day Vipassana retreat with a friend in the car who was writing a comprehensive construction software platform. He mentioned the challenges he was seeing with modern scheduling software in
- `[card_5a4cc4df3a2f#c0]` (yc) Stillwind - PCB component librarian Stillwind is a fractional librarian for startups. Customers give us the parts they want to put into designs and we give them footprints, symbols and 3d models made from the manufacturers datasheet.
- `[card_65218e88661a#c0]` (yc) Gale - Fast and Data-Driven Immigration Platform Gale is an immigration tech platform that makes immigration simple for US companies. We've simplified the visa application process, streamlined compliance, and can integrate with HR systems - saving teams time, money and headaches. Through automation, we enable the independent attorneys we coordinate with to maintain quality whilst being more efficient.
- `[card_6ff4630cba79#c0]` (yc) Wafer - AI that makes AI fast Wafer builds AI agents that work as autonomous performance engineers, optimizing GPU kernels for AI inference. Our product is serverless and dedicated inference for the world’s fastest open source LLMs, achieved by Wafer's autonomous performance engineers.

## 10. `card_0181be34fd6b:learning` (learning)

**Idea:** Remedy. AI Agents for Pharmacies

**Evidence:**

- `[card_0181be34fd6b#c0]` (yc) Remedy - AI Agents for Pharmacies Streamline prescription refills, reduce workload, and enhance patient care with intelligent automation.
