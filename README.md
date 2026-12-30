# BagSim · 机场安检排队与多资源调度仿真

用自研离散事件引擎回答三个问题。需要开放几条通道？停用窗口如何安排？只知道队长和预知任务时长时，调度效果有何差别？

项目从[课程题目](题目4_机场行李安检排队仿真与通道配置.md)的行李安检模型出发，支持同速并行资源上的非抢占式任务调度。Python 标准库即可运行核心和 CSV 命令。桌面程序、离线报告、测试和基准可按需安装。每次计算保留逐件记录和每个事件时刻的状态。

![桌面回放，错峰停用期间 1 号通道正在继续处理 B012](docs/desktop.png)

## 快速运行

在项目根目录使用 Python 3.11 或更高版本。已有 Python 时可直接核对五件行李。

```powershell
python -m bagsim run examples/small.csv --lanes 2 --policy shared --out output/small
```

安装完整环境并启动桌面程序。Windows PowerShell 无需激活虚拟环境。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[gui,reports,dev,bench]"
.\.venv\Scripts\python.exe -m bagsim gui
```

macOS 和 Linux 使用 `.venv/bin/python`。下文的 `python` 均指安装了相应依赖的解释器。安装后也可使用 `bagsim` 和 `bagsim-gui`。界面依赖 PySide6 Essentials，报告依赖 Matplotlib，Windows 基准通过 psutil 读取峰值工作集。

### 现场演示

1. 在「文件」菜单打开小样例，设 2 条通道、共享队列、不停用，点击「运行」。拖动滑块或用 0.5 至 8 倍速播放，鼠标停在色块上可查看编号和起止时刻。改为固定分流后重新运行，观察 B3 在 1 号通道等待。
2. 在「文件」菜单打开规模样例，选择「实验」菜单的「比较 1 至 4 条通道」。最少通道数按未四舍五入的平均等待判断。若无可行配置，表中标明「均未达标」。
3. 设 3 条通道，选共享队列、错峰停用，输入起点 16、时长 6、间隔 6。查看 t ≈ 17 时 1 号通道续做 B012，再选择「实验」菜单的「比较同时停用与错峰停用」。
4. 在「文件」菜单随机生成或导入行李表。修改通道数后点「运行」或「播放」会重新计算。「实验」菜单的「比较各种策略」对同一输入运行四种策略，统一关闭停用。表格可以横向滚动。「保存行李表」写入输入 CSV，「导出结果」写入已计算的单次结果或对比表。

桌面支持 1–64 条通道，随机生成器支持 1–300,000 件。CLI 不设这两个界面上限。1 倍速约用 20 秒播放完整过程。图上方一行是全程统计，图下方两行和通道状态对应红线所在时刻。图中橙色为正在检查的行李，虚线框为计划停用窗口，斜线为实际空停。排队行李按到达顺序最多显示 10 件，独立队列标明所属通道。等待分位数和吞吐量见对比表与导出文件。重置回到 t=0 的派工后状态。

## 输入、输出与复现

CSV 使用 UTF-8，可带 BOM。行李编号去除首尾空白后必须非空且唯一，到达可为有限非负十进制数，时长为正整数。表头固定，只有表头时表示零件任务。允许乱序输入，时间相同则保持文件顺序。

```csv
id,arrival,service
B1,0,4
B2,0,2
B3,1,3
B4,2,1
B5,4,2
```

```powershell
python -m scripts.generate
python -m bagsim course
python -m scripts.figures
python -m bagsim run examples/bags.csv --lanes 3 --outage 16 6 0 --out output/together
python -m bagsim run examples/bags.csv --lanes 3 --outage 16 6 6 --out output/staggered
python -m scripts.generate --profile mixed --count 10000 --seed 42 --rate 1.6 --out output/jobs.csv
python -m bagsim run output/jobs.csv --policy shortest_queue --lanes 8 --out output/shortest
python -m scripts.compare
python -m scripts.benchmark
```

无参数的生成脚本从原题公式重建 [small.csv](examples/small.csv) 和 [bags.csv](examples/bags.csv)。`course` 在 `results/course` 下重建报告，可用 `--out` 指定其他目录。`scripts.figures` 读取这些结果，在 `results/figures` 下绘制实验报告中的图。重复运行会覆盖同名导出文件，建议用独立目录保留每组实验。

|文件|可复核内容|
|---|---|
|`services.csv`|按输入序号排列的原任务、通道号、开始、结束和等待|
|`queue.csv`|每个不同事件时刻的等待、在办、完成、累计等待和配置并发数|
|`summary.csv`|均值、最大值、分位数、完成时刻、单位仿真时间吞吐量与逐通道利用率|
|`outages.csv`|单次实验中各窗口的计划起止、续做编号、空停起止与累计等待变化|
|`comparison.csv`|桌面最近一次对照实验的各方案结果|

## 课程实测

以下结果由 `python -m bagsim course` 生成。时间单位均为仿真时间。通道利用率等于该通道实际服务总时长除以从 0 至最后完成的时长 T，吞吐量为任务数除以 T。空输入时两者均为零。

|五件行李，2 条通道|按输入顺序等待|平均等待|最长等待|最后完成|通道 1 / 2 利用率|
|---|---|---:|---:|---:|---|
|[共享队列](results/course/small/shared/services.csv)|0、0、1、2、1|0.8|2|7|100% / 71.43%|
|[固定分流](results/course/small/round_robin/services.csv)|0、0、3、0、3|1.2|3|9|100% / 33.33%|

[小样例阶梯图与甘特图](results/course/small.png)可以直接对照原题。72 件样例按 `14*(i//12)+(i%12)//3` 到达，服务时长为 `1+(7*i)%5`。

|通道数|共享平均等待|共享最长等待|共享结束|固定平均等待|固定最长等待|固定结束|
|---:|---:|---:|---:|---:|---:|---:|
|1|69.000|138|214|69.000|138|214|
|2|15.222|32|108|15.514|32|108|
|3|2.819|7|83|2.958|9|83|
|4|1.514|4|80|1.764|6|81|

**两种策略都至少需要 4 条通道**才能将该输入的平均等待控制在 2 以内。详见[完整统计与每条利用率](results/course/capacity.csv)、[配置选择](results/course/choices.csv)、[共享队列图](results/course/shared.png)和[固定分流图](results/course/round_robin.png)。

### 计划停用

`--outage` 的三个数依次为首个起点、每条通道的时长、相邻起点间隔。间隔为 0 表示同时停用。实验使用 3 条通道，窗口均长 6。窗口 [s,e) 内禁止开工，前一刻照常派工，在办服务一直做到结束，窗口不顺延。队长积分 W(t) 计入还在排队者已经历的等待。

|方案|计划窗口|平均等待|最长等待|最终累计等待|
|---|---|---:|---:|---:|
|不停用|无|2.819|7|203|
|[同时停用](results/course/outages/simultaneous/outages.csv)|全体 [16,22)|3.889|12|280|
|[错峰停用](results/course/outages/staggered/outages.csv)|[16,22)、[22,28)、[28,34)|3.597|10|259|

同时停用时，B013 恰在 t=16 完成。B012 和 B014 分别在 19 和 18 完成，所以 1、2、3 号通道实际空停分别为 [19,22)、[16,22)、[18,22)。这段时间 W 从 34 增至 85。错峰时三个窗口边界的 W 依次为 34、68、80、121。**本场景错峰少累积 21 个等待时间单位**。两组的实际空停总时长有差别，结论仅针对该输入和排班。

![三组方案同一观察区间的队长、累计等待和甘特图，红框为计划停用，斜线为空停](results/course/outages.png)

## 多资源调度实验

|策略名|选择规则|所需信息|
|---|---|---|
|`shared`|单一 FIFO，空闲通道按编号取队首|到达顺序和资源空闲状态|
|`round_robin`|按全局到达排名循环绑定独立 FIFO|到达排名|
|`shortest_queue`|选在办加等待件数最少的通道|各通道未完成数|
|`least_workload`|选剩余承诺服务时间最短的通道|已分配任务的精确时长，属于预知时长的参照组|

分流策略均在到达时绑定，不迁移。同刻批量到达时逐件更新负载，平局取最小编号。对于同速、无停用、确定时长的资源，预知服务需求可以提前算出共享 FIFO 下一件将使用的通道。因此当前实验中两者逐件等价。时长估计有误或资源异构时需要重新评估。

`scripts.compare` 每个负载使用种子 42、43、44，每次 10,000 件，8 条通道，到达率 1.6。每组四种策略复用同一份任务。泊松到达由指数间隔累加后向下取整到单位时间格，服务时长均匀取 1–5。突发流量采用复合泊松过程，每批 8–24 件，批次率为到达率除以 16，末批按总件数截断。混合负载沿用泊松到达，90% 短任务用时 1–3，10% 长任务用时 12–32。到达和服务使用独立的局部随机流。

下表给出三次平均等待的算术平均。逐次等待与端到端时延 P50/P95/P99、吞吐和利用率见 [36 组原始记录](results/strategies.csv)。分位数取升序第 `ceil(p*n)` 个样本，端到端时延从到达算至完成。

|负载|共享队列|固定分流|最短队列|最小剩余工作量（预知）|
|---|---:|---:|---:|---:|
|泊松|0.099|0.329|0.138|0.099|
|突发|6.960|7.658|7.366|6.960|
|长短混合|1.936|20.546|2.627|1.936|

长短混合时，固定分流可能让多个短任务排在长任务后面。对同样的三个种子，最短队列的等待 P99 平均值为 30.67，共享队列为 14.67。不同负载的服务需求有差别，比较策略时应读取同一行。

### 可选的动态资源池

```powershell
python -m bagsim run examples/bags.csv --lanes 4 --elastic 1 2 --out results/elastic
```

此例最多 4 条，至少保留 1 个并发名额，每个名额目标承载 2 件未完成任务。只在到达或完成时调整，缩容不打断在办任务。仅 CLI 和 Python 接口提供此实验，限定为无计划停用的共享队列，假设扩缩容即时生效。

[实际结果](results/elastic/summary.csv)中资源时间由固定 4 条的 320 降至 215 通道时间单位，平均等待从 1.514 增至 2.764，超过课程阈值。弹性池利用率以实际分配的资源时间作分母，逐通道利用率仍以 T 作分母。[事件轨迹](results/elastic/queue.csv)的 allocated 列可核对调整过程。

## 仿真器执行性能

[基准原始数据](results/benchmark.csv)记录 24 次运行。环境为 Windows 11 AMD64、Intel Core i9-13900H、20 个逻辑处理器、CPython 3.13.12。使用混合负载、种子 42、到达率 1.6、8 条通道。每个配置启动 3 个独立进程顺序测量，表内用耗时中位数和进程峰值最大值。

|策略|10 万件耗时（秒）|峰值 MiB|30 万件耗时（秒）|峰值 MiB|
|---|---:|---:|---:|---:|
|共享队列|0.2834|70.36|0.9323|162.80|
|固定分流|0.3123|70.48|0.9912|162.71|
|最短队列|0.4014|70.40|1.2753|160.60|
|最小剩余工作量|0.4490|70.39|1.4274|160.54|

`perf_counter` 只围绕 `simulate()`，含校验、排序、事件处理和完整轨迹构造，排除负载生成、指标汇总、导出和绘图。峰值含解释器、输入、仿真状态与轨迹。Windows 读取峰值工作集，Linux 与 macOS 读取进程最大驻留集。CSV 中 `engine_jobs_per_second` 的单位是件/真实秒，业务结果中的 `throughput` 是件/仿真时间单位。机器、解释器版本和后台负载会影响计时。可用下列命令单独复测。

```powershell
python -m scripts.benchmark --sizes 100000 300000 --policies shared least_workload --repeats 3 --out output/recheck.csv
```

## 架构与扩展

`bagsim/model.py` 定义不可变任务、服务和采样。`engine.py` 合并有序到达流、完成堆和停用边界，按同刻完成、处理停用边界、入队、派工的顺序推进。`policies.py` 提供路由，`metrics.py` 汇总指标，`data.py` 与 `workloads.py` 管理输入。`experiments.py` 组织对照实验，`report.py` 绘图，`replay.py` 为桌面建立只读索引。详细接口和复杂度见[架构文档](docs/ARCHITECTURE.md)，需求与验收映射见[开发计划](docs/PLAN.md)。

示例展示如何在无 GUI 环境注册一种自定义分流规则。接口使用从零开始的资源索引，输出面向用户的编号从 1 开始。

```python
from bagsim import Strategy, generate, measure, simulate

def reverse_round_robin(rank, now, loads):
    return len(loads) - 1 - rank % len(loads)

policy = Strategy("reverse_round_robin", reverse_round_robin)
result = simulate(generate("poisson", 1000, seed=42), 8, policy)
print(measure(result))
```

自定义分流函数只读访问 loads。若需精确任务时长，构造 Strategy 时声明 `knows_duration=True`。将策略加入 `POLICIES` 即可供 CLI 和 GUI 枚举。当前接口适用于同质资源上的到达时路由和非抢占 FIFO，暂不支持任务迁移、抢占及异构服务速率。

## 自动化验证

```powershell
python -m pytest -q
python -m ruff check bagsim scripts tests
python -m ruff format --check bagsim scripts tests
```

完整安装后验证，包括 Qt 离屏交互、CLI 独立运行、图表生成和十万级追溯。缺少 Qt 或 Matplotlib 时相应测试模块或用例会跳过。整数输入使用独立的逐时刻参考算法对照，另外按每个事件时刻核对任务守恒，并检查唯一性、区间互斥、非负等待、逐件总等待与队长面积一致，以及同配置的确定性。
