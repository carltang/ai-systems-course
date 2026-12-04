# 更新记录 · Changelog

第一次发布是 1.0，之后每更新一次，小版本号加一。The first publication was 1.0; each update since raises the minor number by one.

## 1.29（2026-12-04）

1.5 的 6N 一条把“它忽略了什么”说清楚：6N 按“每个参数一次乘加”来数，只数得到“数据 × 权重”；注意力里 Q 乘 Kᵀ 和乘以 V 是“数据 × 数据”，两边都不是参数，运算量由序列长度决定，所以被漏掉。

The 6N card of 1.5 says plainly what it ignores: 6N counts one multiply-add per parameter and so only sees "data × weights"; in attention, Q times Kᵀ and "times V" are "data × data", with no parameter on either side and a cost set by the sequence length, so they are left out.

## 1.28（2026-12-04）

1.4 的选读里，“LayerNorm 放在哪里”一段重写：写出 pre-LN 和 post-LN 的两个式子，配一张新图；用 50 块的小网络量出每个模块改写主路的份量（pre-LN 0.50、0.08、0.02，post-LN 0.50、0.49、0.46）和权重扰动 1% 时输出移动多少（0.026 对 0.081），说明 post-LN 为什么要热身、层数多了难训练；也写了 pre-LN 的代价。

In the further reading of 1.4, the passage on where the LayerNorm goes is rewritten: the two formulas of pre-LN and post-LN with a new figure; a 50-block toy network measures how much of the main path each module rewrites (pre-LN 0.50, 0.08, 0.02; post-LN 0.50, 0.49, 0.46) and how far the output moves when the weights are perturbed by 1% (0.026 against 0.081), which shows why post-LN needs a warm-up and is hard to train when deep; the price of pre-LN is given too.

## 1.27（2026-12-03）

1.4 的残差连接一条补了一段：既然是相加，f(x) 的形状必须和 x 完全相同。所以 Transformer 主路上的张量从头到尾是同一个形状（每个位置一个 d 维向量），注意力和 MLP 的输出都回到 d 维，只有入口和出口改变形状；卷积网络形状不同的地方，是在直通的路上加一个投影。

The residual-connections card of 1.4 gains a paragraph: since the two are added, f(x) must have exactly the shape of x. So the tensor on a Transformer's main path keeps one shape throughout (one d-dimensional vector per position), attention and the MLP both return to d dimensions, and only the entrance and the exit change the shape; where shapes differ in convolutional networks, a projection is put on the straight path.

## 1.26（2026-12-03）

1.4 的残差连接一条加了一张图，把很多层叠起来看：没有残差连接时，信号要依次穿过每一层；有了以后，一条主路直通到底，每个模块只往主路上加一个修正量。原来的图只画了一个模块。另外，朗读可以从任何一条开始（每条标题旁有个小喇叭），可以选声音，离开页面会自动停。

The residual-connections card of 1.4 gains a drawing of many layers in a row: without residual connections the signal passes through every layer in turn; with them, one main path runs straight through and each module only adds a correction to it. The earlier drawing showed a single module. Also, reading aloud can begin at any card (a small speaker beside each title), the voice can be chosen, and it stops when the page is left.

## 1.25（2026-12-03）

可以听课文了：每个单元顶上多了一个“朗读”按钮，用浏览器自带的语音从屏幕上的第一段读起，读到哪一段哪一段就标出来。页面底部的小条可以暂停、前后跳一段、调语速、换声音；朗读时点任何一段就从那里接着读。代码、表格和图不读，收起来的选读不读。声音来自你的设备，手机和电脑上不一样；不支持语音的浏览器不显示这个按钮。

The lessons can be listened to: every unit has a "Read aloud" button that reads with the browser's own voice from the first paragraph on screen and marks the paragraph it is reading. A small bar at the foot of the page pauses, steps a paragraph back or forward, changes speed and voice; while it reads, a click on any paragraph continues from there. Code, tables and drawings are not read, nor are folds left closed. The voice is your device's, so it differs between phone and computer; a browser without speech does not show the button.

## 1.24（2026-12-03）

1.4 的因果掩码一条加了一个选读，把掩码写成公式：把后面位置的分数换成 −∞，exp(−∞) = 0，它们在 softmax 的分子和分母里都消失，剩下的式子和“只有前 t 个词”时逐项相同。配了一个三个词的数值例子、矩阵写法和一行 PyTorch 代码，最后接到 N 个损失的公式上。

The causal-mask card of 1.4 gains a further reading that writes the mask as formulas: scores of later positions become −∞, exp(−∞) = 0, and they drop out of the numerator and the denominator of the softmax, leaving term by term the formulas of "only the first t words". With a three-word example in numbers, the matrix form and one line of PyTorch, ending at the formula of the N losses.

## 1.23（2026-12-03）

1.4 的因果掩码一条，读者又问：为什么有了掩码，训练就能一次算完所有位置？原文从“有了掩码”直接跳到了“同时算出来”。现在分两步讲：没有掩码时，N 道题只能分 N 次算，每次只送进前 t 个词；有了掩码，整段送一次，第 t 行只用到前 t 个词，结果和单独算的那一次一样，所以一次等于 N 次。并说明并行来自矩阵运算本身，掩码保证的是每一行都没有偷看。

The causal-mask card of 1.4 again, after a reader asked why the mask lets training compute every position at once: the text jumped from "with the mask" to "computed together". It now takes two steps: without the mask, the N exercises need N runs, each fed only the first t words; with it, the whole text goes in once and row t uses only the first t words, so its result is that of the separate run, and one run is the same as N. It also says that the parallelism comes from the matrix operation itself; what the mask guarantees is that no row has seen its answer.

## 1.22（2026-12-02）

1.4 的因果掩码一条：原来只说一次前向“得到 N 个预测、N 个损失”，没有说损失是怎么来的。现在讲清：每个位置要猜的词就写在文本里，所以每个位置都能对一次答案、各算一个损失，N 个损失取平均后做一次反向传播；配了一张三行的表。演示里对应的那一格也换了说法。

The causal-mask card of 1.4 said only that one forward pass "gives N predictions and N losses", without saying where the losses come from. It now spells this out: the word each position must guess is written in the text, so every position is checked against its answer and gives a loss, and the N losses are averaged for one backward pass; a three-row table shows it. The matching readout of the demo is reworded too.

## 1.21（2026-12-02）

第 0 部分按同一张清单核对了一遍：数字逐个复算（MFU 的例子、一层的时间账、B300 实测的换算、共享内存的页数都对得上），改了五处。0.1：一步训练的环节，摘要里数成七个、讲解和图里是六个，统一成六个。0.3：把 1 纳秒放大成 1 秒的比方里，一次网络往返（几十到几百微秒）写成了“一天到几天”，应为“几小时到几天”。0.2：bf16、Tensor Core、SM 第一次出现时各加半句说明和要讲它的单元；指向 1.5 的一处改成“会算”。0.3：源码导读末尾一句写课时留下的话，换成 2.4 实际做的事。

Part 0 has been checked against one list: every figure recomputed (the MFU example, the budget of one layer, the conversions of the B300 measurements and the page count for shared memory all hold), and five places changed. 0.1: the stages of a training step were counted as seven in the summary and six in the explanation and the drawing; they are six everywhere now. 0.3: in the picture that stretches 1 nanosecond to 1 second, a network round trip (tens to hundreds of microseconds) was given as "a day to several days"; it is a few hours to several days. 0.2: bf16, Tensor Core and SM each get half a sentence and the unit that covers them where they first appear; a reference to 1.5 now points forward. 0.3: the last sentence of the source-reading fold, a note left from writing the course, now says what 2.4 does.

## 1.20（2026-11-30）

每个单元开头加了“学这一单元之前”：这一单元直接用到前面哪几个单元的哪几条原理；再往前追，从零学到这里最少要读哪些（点开按顺序列出）。数据来自每条原理标注的“承接”，课程网站和应用里显示的一样。3.6 的选读补了一段：1 GiB 的复制录进 CUDA Graph 以后慢了一半，因为驱动换了一个 kernel 来做；用了 CUDA Graph，要测图里的那个版本。

Every unit now opens with "Before this unit": the principles from earlier units it builds on directly, unit by unit, and, following those back, the least a reader starting from scratch must read first (listed in order when opened). It comes from what each principle says it builds on, and the course site and the app show the same. The further reading of 3.6 gains a paragraph: a 1 GiB copy recorded into a CUDA Graph ran at half speed, because the driver used a different kernel for it; with CUDA Graphs, measure the graph itself.

## 1.19（2026-11-30）

改正 1.18 的一处说法：0.2 的选读曾说“调用一次再同步”比“连续调用”快，是因为单次调用之间频率能回升；再测一次，单次调用反而更慢，这句删掉，表里换成新测的数字。4.4 的选读加上 profiler 的结果：cudnn 的 kernel 是专为 Blackwell 编译的，flash（FlashAttention-2）正向、反向都慢 4 倍左右；math 的正向里，矩阵乘法只占不到十分之一，其余是 softmax 和一道安全检查对 N×N 矩阵的逐元素处理。3.3 加一个选读：实测 B300 上数据在 L2 里能快多少，以及测带宽时要注意什么。

A correction to 1.18: the further reading of 0.2 said that "one call, then synchronise" was faster than calls in a row because the clock recovers between single calls; measured again, single calls were slower, so the sentence is gone and the table has the new numbers. The further reading of 4.4 adds what the profiler showed: cuDNN's kernels are compiled for Blackwell, while flash (FlashAttention-2) is about 4 times slower both forward and backward; in math's forward pass the matrix multiplications are less than a tenth, the rest is softmax and a safety check working through the N×N matrix element by element. A further reading in 3.3 measures how much faster data in L2 is on a B300, and what that means for measuring bandwidth.

## 1.18（2026-11-30）

第一批 GPU 实验的结果写进课程，都是在一块 B300 上实测的，标明了硬件和软件版本：4.4 加一个选读，比较 SDPA 四个后端的时间、显存和误差，配一张图；0.2 加一个选读，讲怎样把一个矩阵乘法计时计对，以及满载时功耗上限把频率从约 1980 MHz 压到约 1200 MHz、官方峰值不是按最高频率算的；3.6 加一个选读，量发一次令要多久、CUDA Graph 省下多少。4.4 补上一句：输入是 BF16 时，math 后端默认先转成 FP32 再算。实验脚本和原始结果放在仓库的 labs/ 里。

The first GPU lab results are in the course, all measured on one B300, with the hardware and software versions given: a further reading in 4.4 compares the time, memory and error of SDPA's four backends, with a drawing; one in 0.2 shows how to time a matrix multiplication correctly, and how at full load the power limit pulls the clock from about 1980 MHz to about 1200 MHz, and that the published peak is not at the maximum clock; one in 3.6 measures how long giving an order takes and what a CUDA Graph saves. 4.4 now also says that with BF16 inputs the math backend converts to FP32 first by default. The lab scripts and their raw results are in the repository's labs/.

## 1.17（2026-11-30）

首页和“关于”页加上说明：这门课由 Zongyao Tang 在 Claude 协助下编写，用于自学和提升，难免有错误，责任在作者；欢迎发邮件或在 GitHub 上提 issue 指正。每个单元末尾加上“报告错误”的入口，自动带上单元编号。

The cover and the About page now say that the course was written by Zongyao Tang with the help of Claude for his own study, that errors are unavoidable and the responsibility is his, and that corrections are welcome by email or as GitHub issues. Every unit ends with a way to report an error, with the unit number filled in.

## 1.16（2026-11-30）

审校改正五处说得太绝对或不准确的地方：0.1 的四种等待只是从 GPU 时间线出发的第一层诊断，补上它管不到的几类问题；3.3 的 block 大小“最好”取 32 的倍数，具体取多大要看占用率和实测；4.4 说明“标准实现”指朴素写法，补上 PyTorch 的 SDPA 实际用哪几种后端，并改正 Flash Attention 两个版本循环顺序的说法；6.2 一个通道对应一个 block，但不一定“各占一个 SM”；7.1 补上数据并行等价于大 batch 的前提。

Five statements that were too absolute or inaccurate, corrected after review: in 0.1, the four kinds of waiting are a first diagnosis from the GPU's timeline, with the problems they do not cover added; in 3.3, block sizes are best made multiples of 32, and the exact size depends on occupancy and measurement; in 4.4, "standard implementation" is said to mean the plain approach, what PyTorch's SDPA actually runs is added, and the loop order of the two versions of Flash Attention is set right; in 6.2, a channel is one block, but not necessarily "one SM each"; in 7.1, the conditions under which data parallelism equals a large batch are added.

## 1.15（2026-11-28）

1.2“损失函数来自最大似然”那张卡：要点重写，先分清模型的权重和模型输出的分布，再说损失怎么来；正文补上从高斯分布推出均方误差的四步推导，配一张图；加上选读，用数字把交叉熵和均方误差各核对一遍。1.2 改正一句：今天的大语言模型并不处在双下降峰的右边。梯度消失和爆炸：正文说清每层的倍数由什么决定，加选读用 50 层的网络实测；1.4 加选读：残差连接和归一化各自挡住了什么。另外改正了二十来处引用：后面才讲的内容写成了“讲过”，前面讲过的写成了“会讲”。

In 1.2, the card "the loss function comes from maximum likelihood": its key point is rewritten to tell the model's weights apart from the distribution it outputs before saying where the loss comes from; the lesson now derives mean squared error from the Gaussian in four steps, with a drawing; and a further reading checks cross-entropy and mean squared error with numbers. In 1.2, one sentence corrected: today's large language models are not to the right of the double-descent peak. Vanishing and exploding gradients: the lesson now says what sets each layer's factor, and a further reading measures it on a 50-layer network; in 1.4, a further reading on what residual connections and normalisation each hold back. About twenty cross-references corrected that spoke of later units as if already read, or of earlier ones as if still to come.

## 1.14（2026-11-28）

1.1 加上选读“权重共享：一组权重用在很多位置，梯度怎么算”，带一个算出来的例子；正文里那句先说清权重共享是什么。

Unit 1.1 gains a further reading, "weight sharing: one set of weights in many places, and its gradient", with a worked example; the sentence in the lesson now says first what weight sharing is.

## 1.13（2026-11-28）

选读：讲解里一笔带过、读了会追问的地方，卡片下面加上可以展开的选读，带推导、小例子和能自己跑的代码。先是五处：0.2 的“MFU 为什么到不了 100%”和“MFU 和吞吐什么时候反着走”，0.3 的“共享内存还剩哪些开销”，1.5 的“反向为什么约是前向的两倍”和“6N 在哪里不准”，配两张新图。改正两处不准确的说法（词嵌入让 6N 高估的条件；MFU 的盲区）；列表里的强调不再显示成星号；版本记录补上 1.0 之前的 alpha、beta 两个阶段。

Further reading: where a lesson passes over a point a reader would ask about, a fold under the card now works it through, with a small example and code to run. The first five: in 0.2, why MFU never reaches 100% and when MFU and throughput move apart; in 0.3, what shared memory still costs; in 1.5, why the backward pass costs about twice the forward and where 6N is off; with two new drawings. Two inaccurate statements corrected (when the embedding table makes 6N overestimate; MFU's blind spot); emphasis in lists no longer shows as asterisks; the version history gains the alpha and beta stages before 1.0.

## 1.12（2026-11-28）

英文版：45 个单元、83 张图和 36 个交互演示都有了英文，每页顶部可以在中英文之间切换，停在同一处并记住选择；演示的控件都显示自己的状态（初始化的几种情况改成切换按钮，检查点间隔已是最优时直接写明）；页脚和这一页加上版本号。

The English edition: all 45 units, 83 drawings and 36 interactive demos in English, with a switch at the top of every page that keeps your place and remembers your choice; every demo control shows its state (the initialisation cases as a toggle, the checkpoint interval says when it is already the best); version numbers in the footer and on this page.

## 1.11（2026-11-28）

反向传播演示的播放按钮显示它是在播放还是暂停，并加了“重来”。

The backpropagation demo's play button shows whether it is playing, and a Restart button.

## 1.10（2026-11-28）

又 10 个交互演示，配在讲解用一长段文字描述机制的地方：反向传播、初始化、注意力、张量的视图、异步执行、归约、在线 softmax、按哈希选路、集合通信、成组调度。

Ten more interactive demos where a lesson describes a mechanism in a long paragraph: backpropagation, initialisation, attention, tensor views, asynchronous execution, reduction, online softmax, routing by hash, collectives and gang scheduling.

## 1.9（2026-11-28）

第 1.1 单元加上“深度就是折叠”的交互演示，UDL 写出全名并链接作者免费提供的全书；全屏阅读翻页后仍是阅读版式；署名改为“编著”。

Unit 1.1 gains a live demo of depth as folding, and UDL is named in full with a link to the author's free edition; full-screen reading stays in reading layout after a page turn; the Chinese byline now says the course was compiled from published sources.

## 1.8（2026-11-27）

夜间模式；翻页按方向滑动；折叠的内容展开、收起更平滑。

Night mode; page turns slide the way you go; folds open and close smoothly.

## 1.7（2026-11-27）

又 7 个交互演示；全部 25 个在手机、iPad、笔记本和大屏上逐一检查。

Seven more interactive demos; all 25 checked on phones, iPads, laptops and large screens.

## 1.6（2026-11-27）

又 12 个交互演示；代码块上色；一步训练的管道按讲解的六步编号；手机上不再横向滚动；演示的高度不随选项变化。

Twelve more interactive demos; coloured code; the training pipeline numbered as the lesson's six steps; no sideways scrolling on phones; demos keep one height whatever you choose.

## 1.5（2026-11-27）

样式表和脚本的地址带上版本，浏览器会取到新的。

The stylesheet and scripts carry a version in their addresses, so browsers fetch the new ones.

## 1.4（2026-11-27）

六张图换成可以动手的交互演示；阅读页换成更冷静的无衬线排版和配色。

Six drawings become hands-on interactive demos; a cooler, sans-serif reading page.

## 1.3（2026-11-27）

修正图上署名里 & 的转义。

Fixed the escaping of the ampersand in the drawings' credit.

## 1.2（2026-11-27）

署名改为“Zongyao Tang 与 Claude 合著”。

The Chinese byline reworded as a joint work.

## 1.1（2026-11-27）

凡是写作者的地方都写上 Claude。

Claude named wherever the author is named.

## 1.0（2026-11-27）

第一次发布：45 个单元、81 张图；作者与 CC BY-NC-SA 4.0 许可，每张图带署名。

First publication: 45 units and 81 drawings; the author, the CC BY-NC-SA 4.0 licence and a credit on every drawing.

## beta（2026-10-28 – 2026-11-27）

Claude 加入以后，在本地应用里把这门课搭起来：从学习路径开始，重排成 12 个部分、45 个单元，每个单元写成讲解、精华卡和图。没有对外发布。

After Claude joined, the course was built inside the local app: from learning paths to 12 parts and 45 units, each written as a lesson with cards and drawings. Not published.

## alpha（2026-07-09 – 2026-09-09）

Claude 加入之前的知识助手：一个在本地查词、整理学习资料的工具，还没有这门课。

The knowledge assistant before Claude joined: a local tool for looking words up and organising study material, before this course existed.

